import pytest
from fastapi.testclient import TestClient

from app.api.datasets import MAX_BYTES
from app.core.config import Settings
from app.main import create_app

BASE = "/api/v1/datasets"
IMPORT = BASE + "/import"
PRODUCTS = BASE + "/demo/products"


@pytest.fixture
def client():
    with TestClient(create_app(Settings(_env_file=None, app_env="test"))) as session:
        yield session


def test_publish_and_read(client, files):
    assert client.get(BASE).json() == []
    result = client.post(IMPORT, json=files)
    assert result.status_code == 201 and result.json()["counts"]["returns"] == 1
    assert client.get(BASE).json() == [result.json()["metadata"]]
    assert client.post(IMPORT, json=files).json()["status"] == "unchanged"
    summary = client.get(BASE + "/demo/summary").json()
    detail = client.get(PRODUCTS + "/A").json()
    assert detail["metrics"] == summary["metrics"]
    assert detail["latest_snapshot"]["stranded"] == 2
    assert detail["costs"]["storage"] == "0.03"
    assert client.get(PRODUCTS + "/bad").status_code == 404
    assert client.get(BASE + "/unknown/summary").status_code == 404
    files["products.csv"] = files["products.csv"].replace("Scarf", "Other")
    assert client.post(IMPORT, json=files).status_code == 409
    files["costs.csv"] = "private sentinel"
    failed = client.post(IMPORT, json=files)
    assert failed.status_code == 422 and "sentinel" not in failed.text
    assert failed.json()["detail"]["file"] == "costs.csv"
    assert client.get(PRODUCTS + "/A").json() == detail


def test_page(client, files):
    files["products.csv"] += files["products.csv"].splitlines(True)[1].replace(
        ",A,", ",B,").replace("Scarf", "Hat").replace("active", "paused")
    assert client.post(IMPORT, json=files).status_code == 201
    page = client.get(PRODUCTS + "?page_size=1&page=2").json()
    assert page["total"] == 2 and page["items"][0]["sku"] == "B"
    query = "?search=SCAR&listing_status=active&category=winter_apparel"
    assert client.get(PRODUCTS + query).json()["total"] == 1
    assert client.get(PRODUCTS + "?search=b&listing_status=active").json()["total"] == 0
    assert client.get(PRODUCTS + "?search=b").json()["total"] == 1
    assert client.get(PRODUCTS + "?category=gift_sets").json()["total"] == 0
    for invalid in ["page=0", "page_size=101", "listing_status=x", "category=x"]:
        assert client.get(PRODUCTS + "?" + invalid).status_code == 422


def test_rejections(client, files):
    headers = {"content-type": "application/json"}
    for body in [b"{", b'{"a":1,"a":2}', b'{"a":NaN}', b'{"a":"\xff"}']:
        assert client.post(IMPORT, content=body, headers=headers).status_code == 400
    assert client.post(IMPORT, content=b"{}").status_code == 415
    assert client.post(IMPORT, content=b"x" * (MAX_BYTES + 1), headers=headers).status_code == 413
    for bad in [{}, [], files | {"../x": ""}, files | {"metadata.csv": 3}]:
        assert client.post(IMPORT, json=bad).status_code == 422
    assert client.get(BASE).json() == []


def test_production_disabled():
    with TestClient(create_app(Settings(_env_file=None, app_env="production"))) as client:
        assert client.post(IMPORT, json={}).status_code == 404
        assert client.get("/health").status_code == 200
