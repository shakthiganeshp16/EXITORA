from datetime import date

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from scripts.generate_demo import export, generate
from scripts.verify_demo import load, verify


def test_generated_inventory_api(tmp_path):
    export(generate(2026, date(2027, 1, 5)), tmp_path)
    with TestClient(create_app(Settings(_env_file=None, app_env="test"))) as client:
        def request(path, files=None):
            response = client.get(path) if files is None else client.post(path, json=files)
            response.raise_for_status()
            return response.json()

        files = load(tmp_path)
        report = verify(files, request)
        assert report["result"]["status"] == "created"
        assert report["scenarios"] == 7
        assert request("/api/v1/datasets/import", files)["status"] == "unchanged"
