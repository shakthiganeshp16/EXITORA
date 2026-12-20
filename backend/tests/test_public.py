from fastapi.testclient import TestClient

from app.main import create_app
from tests.test_cloud import settings


def test_public_isolation_and_reports():
    def forbidden(*args):
        raise AssertionError("seller storage reached from demo")

    with TestClient(create_app(settings(), factory=forbidden)) as client:
        base = "/demo/datasets"
        sample, = client.get(base).json()
        assert sample["synthetic"]
        root = base + "/" + sample["dataset_id"]
        assert len(client.get(root + "/inventory").json()) == 50
        assert client.get(base + "/private/inventory").status_code == 404
        for path in [base + "/import", root + "/monitor", root + "/simulate"]:
            assert client.post(path, json={}).status_code in (404, 405)
        assert client.get("/api/v1/datasets").status_code == 401
        assert client.get(base + "/demo/files").status_code == 404
        report = client.get(root + "/monitor").json()
        assert not report["scheduled"] and report["reports"][0]["alerts"]
        sku = root + "/products/SYN-001"
        decision = client.get(sku + "/optimization").json()
        assert decision["recommended_date"]
        assert client.get(sku + "/forecast").status_code == 200
        assert client.post(sku + "/simulate", json={"exit_date": "2027-01-19"}).status_code == 200
        assert client.get(sku + "/optimization").json() == decision
        assert client.get(root + "/monitor").json() == report
        assert client.get(root + "/dashboard").json()["metadata"] == sample
