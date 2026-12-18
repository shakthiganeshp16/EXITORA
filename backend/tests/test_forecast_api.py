from datetime import date

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from scripts.generate_demo import generate, export
from scripts.verify_forecast import BASE, DEMO, check, load


def test_demo_forecasts(tmp_path):
    export(generate(2026, date(2027, 1, 5)), tmp_path)
    with TestClient(create_app(Settings(_env_file=None, app_env="test"))) as client:
        def request(path, files=None):
            response = client.get(path) if files is None else client.post(path, json=files)
            response.raise_for_status()
            return response.json()

        results = check(load(tmp_path), request)
        assert len(results) == 8
        for row in results:
            assert row["status"] == "estimated" and len(row["dates"]) == 90
            low, base, high = [s["total_receipts"] for s in row["scenarios"].values()]
            assert low["expected"] <= base["expected"] <= high["expected"]
            assert all(a <= b <= c for a, b, c in zip(low["daily"], base["daily"], high["daily"]))
        assert results[3]["pending"] > 0
        assert results[7]["evidence"]["SYN-007"]["requests"]["source"] == "category"
        path = f"{BASE}/{DEMO}"
        assert client.get(BASE + "/unknown/forecast").status_code == 404
        assert client.get(path + "/products/unknown/forecast").status_code == 404
        for h in (0, -1, 181, "x"):
            assert client.get(path + f"/forecast?horizon={h}").status_code == 422
        assert len(request(path + "/products/SYN-001/forecast?horizon=7")["dates"]) == 7


def test_production_and_existing_registry(files):
    with TestClient(create_app(Settings(_env_file=None, app_env="production"))) as client:
        assert client.get(BASE + "/demo/forecast").status_code == 404
    with TestClient(create_app(Settings(_env_file=None, app_env="test"))) as client:
        assert client.post(BASE + "/import", json=files).status_code == 201
        assert client.get(BASE + "/demo/forecast").json()["pending"] == 0
