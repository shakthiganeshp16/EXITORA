from datetime import date

import pytest

from app.models.inventory import Dataset
from app.repositories.inventory import MemoryInventory
from app.services.backtest import Sample, evaluate, scores
from app.services.forecast import forecast
from app.services.hazards import Fit
from scripts.generate_demo import generate


def test_reconstruction_matches_redacted_history():
    cutoff = date(2026, 12, 22)
    demo = generate(2026, date(2027, 1, 5))
    redacted = demo.model_dump()
    redacted["metadata"]["reference_date"] = cutoff
    redacted["cohorts"] = [c for c in redacted["cohorts"] if c["sale_date"] <= cutoff]
    redacted["returns"] = [r for r in redacted["returns"] if r["requested"] <= cutoff]
    for r in redacted["returns"]:
        if r["received"] and r["received"] > cutoff:
            r["received"] = None
        r.update(status="received" if r["received"] else "requested", condition=None, disposition=None)
    redacted.update(snapshots=[], costs=[])
    a = Fit(MemoryInventory(demo), cutoff)
    b = Fit(MemoryInventory(Dataset(**redacted)), cutoff)
    assert forecast(a, 7) == forecast(b, 7)


def test_target_dates_and_later_sales():
    repo = MemoryInventory(generate(2026, date(2027, 1, 5)))
    day = date(2026, 12, 29)
    rows = evaluate(repo, day)
    assert len(rows) == 98
    assert all(row.sku != "SYN-007" for row in rows)
    for row in rows:
        events = [r for r in repo.returns(row.sku) if repo.cohort(r.cohort_id).sale_date <= day]
        field = "requested" if row.target == "requests" else "received"
        assert row.observed == sum(r.quantity for r in events if (d := getattr(r, field)) and d > day)
    with pytest.raises(ValueError):
        evaluate(repo, day, 8)


def test_signed_metrics():
    rows = [Sample(cutoff=date(2026, 12, 1), sku=str(y), target="requests",
                   observed=y, predicted=2, baseline=0) for y in [1, 5]]
    result = scores(rows)
    assert result["requests"]["predicted"] == dict(mae=2, rmse=pytest.approx(5**0.5), bias=-1)
    assert result["requests"]["baseline"]["mae"] == 3
    assert result["receipts"] == {"n": 0}
