import json
from datetime import date

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app, handler
from scripts.generate_demo import export, generate
from scripts.verify_backend import BASE, DEMO, load, verify


def test_gateway_v2_workflow(tmp_path):
    export(generate(2026, date(2027, 1, 5)), tmp_path)

    def invoke(path, payload=None):
        method = "POST" if payload is not None else "GET"
        event = {
            "version": "2.0", "rawPath": path, "rawQueryString": "",
            "headers": {"host": "localhost", "content-type": "application/json"},
            "requestContext": {"stage": "$default", "http": {
                "method": method, "path": path, "sourceIp": "127.0.0.1"}},
            "body": json.dumps(payload) if payload is not None else None,
            "isBase64Encoded": False,
        }
        response = handler(event, {})
        assert response["statusCode"] in (200, 201)
        return json.loads(response["body"])

    assert invoke("/health") == {"status": "ok"}
    result = verify(load(tmp_path), invoke)
    assert result["simulation"]["excluded"] == {"SYN-006": "closed"}
    assert result["optimization"]["optimized"] == 49


def test_dashboard_validation_and_protection(files):
    root = BASE + "/demo"
    with TestClient(create_app(Settings(_env_file=None, app_env="test"))) as client:
        client.post(BASE + "/import", json=files).raise_for_status()
        assert client.get(root + "/dashboard?horizon=0").status_code == 422
        assert client.get(root + "/products/missing/dashboard").status_code == 404
        assert client.get(BASE + "/unknown/dashboard").status_code == 404
        assert client.post(root + "/dashboard", json={"exit_date": "2020-01-01"}).status_code == 422
        result = client.get(root + "/products/A/dashboard?horizon=3").json()
        assert result["simulation"] is None and result["forecast"]["horizon"] == 3
        assert result["optimization"]["status"] == "unavailable"
        assert client.get("/openapi.json").status_code == 200
    with TestClient(create_app(Settings(_env_file=None, app_env="production"))) as client:
        assert client.get(root + "/dashboard").status_code == 404
        assert client.post(root + "/dashboard", json={}).status_code == 404
