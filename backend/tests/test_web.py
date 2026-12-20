from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

BASE = "/api/v1/datasets"


def test_preview_and_import_match_stored_analysis():
    with TestClient(create_app(Settings(_env_file=None))) as client:
        preview = client.get(BASE + "/demo/preview").json()
        files = client.get(BASE + "/demo/files").json()
        assert len(files) == 6 and client.get(BASE).json() == []
        result = client.post(BASE + "/import", json=files)
        assert result.status_code == 201 and result.json()["metadata"]["synthetic"]
        base = BASE + "/" + result.json()["metadata"]["dataset_id"]
        rows = client.get(base + "/inventory").json()
        assert len(rows) == 50
        product = base + "/products/SYN-001"
        assert rows[0]["metrics"] == client.get(product).json()["metrics"]
        assert preview["decision"] == client.get(product + "/optimization").json()
        curve = client.get(product + "/curve").json()
        assert preview["curve"] == curve and len(curve) == 91
        assert curve[-1]["net"] == preview["decision"]["comparisons"]["base"]["delayed"]["net_recovery"]
        assert client.get(base + "/products/missing/curve").status_code == 404


def test_preview_does_not_bypass_production_restrictions():
    with TestClient(create_app(Settings(_env_file=None, app_env="production"))) as client:
        assert client.get(BASE + "/demo/files").status_code == 404
