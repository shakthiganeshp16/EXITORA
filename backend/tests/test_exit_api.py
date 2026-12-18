from datetime import date

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from scripts.generate_demo import export, generate
from scripts.verify_demo import BASE, DEMO, load


def test_live_contract(tmp_path):
    export(generate(2026, date(2027, 1, 5)), tmp_path)
    root = f"{BASE}/{DEMO}"
    with TestClient(create_app(Settings(_env_file=None, app_env="test"))) as client:
        assert client.post(BASE + "/import", json=load(tmp_path)).status_code == 201
        report = client.get(root + "/optimization").json()
        assert report["optimized"] == 49
        for n in range(1, 8):
            path = root + f"/products/SYN-{n:03}/optimization"
            assert client.get(path).json() == report["decisions"][n - 1]
        assert client.get(root + "/products/unknown/optimization").status_code == 404
        assert client.get(BASE + "/unknown/optimization").status_code == 404
        path = root + "/products/SYN-001/optimization"
        for bad in ("horizon=0", "horizon=181", "disposal=-1", "extra_holding=NaN"):
            assert client.get(path + "?" + bad).status_code == 422
        result = client.get(path + "?horizon=7&extra_holding=100&disposal=2").json()
        assert result["recommended_date"] == result["reference_date"]
        assert result["comparisons"]["base"]["delayed"]["exit_date"] == "2027-01-12"
    with TestClient(create_app(Settings(_env_file=None, app_env="production"))) as client:
        assert client.get(root + "/optimization").status_code == 404
        assert not any("optimization" in p for p in client.get("/openapi.json").json()["paths"])
