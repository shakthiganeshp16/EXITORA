from datetime import date

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from scripts.generate_demo import export, generate
from scripts.verify_demo import BASE, DEMO, load


def test_simulation_routes(tmp_path):
    export(generate(2026, date(2027, 1, 5)), tmp_path)
    root = f"{BASE}/{DEMO}"
    body = {"exit_date": "2027-01-19", "changes": {
        "exposure_multiplier": 1.25, "extra_holding": "0.05",
        "recovery_rate": "0.80", "liquidation": "2.00"}}
    with TestClient(create_app(Settings(_env_file=None, app_env="test"))) as client:
        assert client.post(BASE + "/import", json=load(tmp_path)).status_code == 201
        original = client.get(root + "/optimization").json()
        report = client.post(root + "/simulate", json=body).json()
        assert report["synthetic"] and report["included"] == 49
        for i in range(7):
            path = root + f"/products/SYN-{i + 1:03}/simulate"
            result = client.post(path, json=body).json()
            assert result == report["decisions"][i]
            assert result["baseline_date"] == original["decisions"][i]["recommended_date"]
        assert client.get(root + "/optimization").json() == original
        for override in ({"exit_date": "2027-01-04"}, {"horizon": 1}, {"changes": {"sku": "x"}},
                         {"changes": {"recovery_rate": "2"}}, {"changes": {"storage": "-1"}}):
            assert client.post(path, json=body | override).status_code == 422
        assert client.post(root + "/products/unknown/simulate", json=body).status_code == 404
        assert client.post(BASE + "/unknown/simulate", json=body).status_code == 404
    with TestClient(create_app(Settings(_env_file=None, app_env="production"))) as client:
        assert client.post(root + "/simulate", json=body).status_code == 404
        assert client.post(path, json=body).status_code == 404
