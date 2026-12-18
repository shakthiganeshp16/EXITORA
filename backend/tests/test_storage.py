from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.models.inventory import Dataset
from app.repositories.registry import Registry, StorageUnavailable, fingerprint
from scripts.verify_demo import BASE


class Archive:
    def __init__(self):
        self.objects = {}
        self.fail = True

    def put_if_absent(self, dataset_id, digest, payload):
        if self.fail:
            raise StorageUnavailable("private provider detail")
        assert (dataset_id, digest) not in self.objects
        self.objects[dataset_id, digest] = payload

    def read(self, dataset_id, digest):
        return self.objects[dataset_id, digest]


def test_publication_and_error_contract(files):
    archive = Archive()
    store = Registry(archive)
    settings = Settings(app_env="test", _env_file=None)
    with TestClient(create_app(settings, store)) as client:
        failed = client.post(BASE + "/import", json=files)
        assert failed.status_code == 503 and "private" not in failed.text
        assert client.get(BASE).json() == []
        archive.fail = False
        assert client.post(BASE + "/import", json=files).status_code == 201
        assert client.post(BASE + "/import", json=files).status_code == 200
        digest = store.entries()[0].digest
        restored = Dataset.model_validate_json(archive.read("demo", digest))
        assert fingerprint(restored) == digest
        assert client.get(BASE + "/bad/summary").json()["code"] == "not_found"
        error = client.get(BASE + "/demo/products?page=private")
        assert error.json()["code"] == "validation_error" and "private" not in error.text
    with TestClient(create_app(settings, store)) as client:
        assert client.get(BASE + "/demo/summary").status_code == 200
    with TestClient(create_app(settings)) as client:
        assert client.get(BASE).json() == []
