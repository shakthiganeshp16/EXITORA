from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.models.inventory import Dataset
from app.repositories.dynamo import DynamoStore
from app.repositories.registry import Registry
from app.scheduled import daily, handler
from app.services.demo import generate
from app.services.monitor import history, refresh
from app.services.optimization import Optimizer
from tests.test_dynamo import Table


def test_manual_history_is_idempotent(files):
    with TestClient(create_app(Settings(_env_file=None))) as client:
        root = "/api/v1/datasets"
        assert client.post(root + "/import", json=files).status_code == 201
        path = root + "/demo/monitor"
        assert client.get(path).json()["reports"] == []
        result = client.post(path).json()
        assert result["refreshed"] and not result["scheduled"]
        assert result["reports"][0]["alerts"][0]["current"]["risk"] == "Stranded"
        assert client.post(path).json()["reports"] == result["reports"]
        assert client.get(root + "/unknown/monitor").status_code == 404


def test_changed_snapshot_uses_engine_and_preserves_inputs():
    store = Registry()
    prior = generate(2026, date(2027, 1, 5))
    store.publish(prior)
    next_data = prior.model_dump()
    next_data["metadata"].update(dataset_id="next", reference_date=date(2027, 1, 6))
    next_data["costs"][0]["storage"] = Decimal("200")
    stock = next_data["snapshots"][0]
    stock["stranded"] += 1
    stock["total"] += 1
    current = Dataset(**next_data)
    repo = store.publish(current)[0].repository
    report = refresh(store, repo, False).reports[0]
    assert report.baseline == prior.metadata.dataset_id
    alert = next(a for a in report.alerts if a.sku == "SYN-001")
    assert {"risk", "arrivals", "holding", "storage", "exit"} <= set(alert.changes)
    assert alert.current.exit == Optimizer(repo).decide(alert.sku).recommended_date
    assert alert.current.holding == 0 and alert.before.holding > 0
    assert repo.cost(alert.sku).storage == Decimal("200")
    assert not store.reports(prior.metadata.dataset_id)


def test_scheduled_isolation_retry_and_cold_start(data, monkeypatch):
    table = Table()
    a, b = DynamoStore(table, "a"), DynamoStore(table, "b")
    a.publish(Dataset(**data))
    data["snapshots"][0].update(stranded=0, total=1)
    b.publish(Dataset(**data))
    table.fail_after = len(table.rows) + 1
    with pytest.raises(RuntimeError):
        daily(table)
    assert not a.reports("demo") and not b.reports("demo")
    table.fail_after = None
    monkeypatch.setenv("RULE_ARN", "rule")
    monkeypatch.setenv("TABLE_NAME", "test")
    monkeypatch.setattr("app.scheduled.boto3.resource", lambda *a, **k: type(
        "Resource", (), {"Table": staticmethod(lambda name: table)}))
    with pytest.raises(ValueError):
        handler({"source": "aws.events"}, None)
    event = {"source": "aws.events", "detail-type": "Scheduled Event", "resources": ["rule"]}
    assert handler(event, None) == {"completed": 2}
    size = len(table.rows)
    assert handler(event, None) == {"completed": 2}
    assert len(table.rows) == size
    fresh = DynamoStore(table, "a")
    assert history(fresh, "demo", True).reports[0].signals[0].stranded == 2
    assert history(b, "demo", True).reports[0].signals[0].stranded == 0
    assert not DynamoStore(table, "third").reports("demo")


def test_unrelated_seed_does_not_set_baseline(data):
    store = Registry()
    store.publish(Dataset(**data))
    data["metadata"].update(dataset_id="later", seed=1, reference_date=date(2027, 1, 1))
    repo = store.publish(Dataset(**data))[0].repository
    assert refresh(store, repo, False).reports[0].baseline is None


def test_equal_observations_do_not_repeat_stranded_alerts(data):
    store = Registry()
    store.publish(Dataset(**data))
    data["metadata"].update(dataset_id="later", reference_date=date(2027, 1, 1))
    repo = store.publish(Dataset(**data))[0].repository
    report = refresh(store, repo, False).reports[0]
    assert report.baseline == "demo" and report.alerts == []
    assert report.signals[0].risk == "Stranded"
    assert report.signals[0].arrivals == 0


def test_forecast_reused_for_every_decision():
    from app.services.forecast import forecast
    from app.repositories.inventory import MemoryInventory
    engine = Optimizer(MemoryInventory(generate(2026, date(2027, 1, 5))))
    for sku in ("SYN-001", "SYN-006", "SYN-007"):
        expected = forecast(engine.fit, 90, sku).scenarios["base"].total_receipts
        assert engine.plan(sku).expected_arrivals == (expected.expected if expected else None)
