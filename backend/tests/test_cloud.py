import json

import pytest
from fastapi.testclient import TestClient
from mangum import Mangum

from app.core.config import Settings
from app.main import create_app
from app.repositories.dynamo import DynamoStore
from app.repositories.sources import S3Sources
from scripts.verify_demo import BASE
from tests.test_dynamo import Table
from tests.test_sources import Bucket


def settings(**changes):
    config = dict(app_env="production", storage_backend="aws", table_name="data",
                  bucket_name="private", jwt_issuer="https://issuer.example",
                  jwt_client="demo", cors_origins=["https://app.example"])
    return Settings(_env_file=None, **(config | changes))


def test_configuration_and_headers():
    for invalid in (dict(app_env="development"), dict(jwt_issuer=None), dict(cors_origins=["*"])):
        with pytest.raises(ValueError):
            create_app(settings(**invalid))
    with TestClient(create_app(settings())) as client:
        assert client.get("/health").status_code == 200
        assert client.get(BASE, headers={"x-seller": "one", "Authorization": "Bearer fake"}).status_code == 401
        assert client.post(BASE + "/import", json={}).status_code == 401
        response = client.get(BASE, headers={"Origin": "https://elsewhere.example"})
        assert "access-control-allow-origin" not in response.headers
        preflight = client.options(BASE, headers={"Origin": "https://app.example",
                                  "Access-Control-Request-Method": "POST",
                                  "Access-Control-Request-Headers": "authorization,content-type"})
        assert preflight.status_code == 200
        assert preflight.headers["access-control-allow-origin"] == "https://app.example"


def test_gateway_auth_and_persistence(files):
    table, bucket = Table(), Bucket()

    def factory(settings, seller):
        return DynamoStore(table, seller, S3Sources(bucket, settings.bucket_name))

    def invoke(path, claims, body=None):
        # Fresh app per invocation proves independence from Lambda process state.
        handler = Mangum(create_app(settings(), factory=factory))
        event = {"version": "2.0", "rawPath": path, "rawQueryString": "",
                 "headers": {"host": "localhost", "content-type": "application/json"},
                 "requestContext": {"http": {"method": "POST" if body else "GET",
                                             "path": path, "sourceIp": "127.0.0.1"},
                                    "authorizer": None if claims is None else {"jwt": {"claims": claims}}},
                 "body": json.dumps(body) if body else None, "isBase64Encoded": False}
        response = handler(event, {})
        return response["statusCode"], json.loads(response["body"])

    first = dict(iss="https://issuer.example", client_id="demo", sub="A", token_use="access")
    second = first | {"sub": "B"}
    assert invoke("/health", None)[0] == 200
    assert invoke(BASE, None)[0] == 401
    assert invoke(BASE, [])[0] == 401
    for change in ({"iss": "bad"}, {"client_id": "bad"}, {"token_use": "id"}, {"sub": ""}):
        assert invoke(BASE, first | change)[0] == 403
    assert invoke(BASE + "/import", first, files)[0] == 201
    assert invoke(BASE + "/import", first, files)[0] == 200
    assert invoke(BASE + "/demo/dashboard", first)[1]["metadata"]["synthetic"]
    assert invoke(BASE + "/demo/monitor", first, {"refresh": True})[0] == 200
    assert invoke(BASE + "/demo/monitor", first)[1]["reports"]
    assert invoke(BASE + "/demo/monitor", second)[0] == 404
    assert invoke(BASE + "/demo/monitor", None)[0] == 401
    assert invoke(BASE, second) == (200, [])
    assert invoke(BASE + "/demo/dashboard", second)[0] == 404
    assert invoke(BASE + "/import", second, files)[0] == 201
    assert invoke(BASE + "/demo/monitor", second)[1]["reports"] == []
    assert len(bucket.saved) == 12
