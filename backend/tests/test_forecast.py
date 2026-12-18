from datetime import date

import numpy as np
import pytest

from app.models.inventory import Dataset
from app.repositories.inventory import MemoryInventory
from app.services.forecast import forecast
from app.services.hazards import Fit
from scripts.generate_demo import generate


def test_expiry_and_unknown(data):
    day = date(2026, 12, 30)
    expired = forecast(Fit(MemoryInventory(Dataset(**data)), day))
    assert expired.eligible == expired.scenarios["high"].total_receipts.expected == 0
    data["cohorts"][0]["deadline"] = "2027-01-01"
    incomplete = forecast(Fit(MemoryInventory(Dataset(**data)), day))
    assert incomplete.status == "insufficient"
    assert incomplete.scenarios["base"].requests is None
    data.update(returns=[], cohorts=[])
    empty = forecast(Fit(MemoryInventory(Dataset(**data)), day))
    assert empty.eligible is None and empty.missing_sales == ("A",)


def test_conditioned_wait_and_expired_receipts(data):
    data.update(cohorts=[], returns=[])
    for n in range(4):
        data["cohorts"].append(dict(sku="A", cohort_id=str(n), units_sold=40,
                                    sale_date="2026-12-01", deadline="2026-12-29", policy_id="x"))
        data["returns"].append(dict(return_id=str(n), sku="A", cohort_id=str(n), quantity=5,
                                    requested="2026-12-01", received="2026-12-06", status="received"))
    data["returns"].append(dict(return_id="wait", sku="A", cohort_id="1", quantity=3,
                                requested="2026-12-26", status="requested"))
    fit = Fit(MemoryInventory(Dataset(**data)), date(2026, 12, 30))
    out = forecast(fit, 2, "A")
    assert out.pending == 3 and out.eligible == 0
    assert out.pending_receipts.daily[0] == pytest.approx(3 * out.evidence["A"].receipts.daily_hazards[2])
    assert out.scenarios["base"].total_receipts.expected == 3
    assert 0 < out.pending_receipts.tail < 3


def test_new_sales_partial_deadlines_and_scenarios():
    day = date(2027, 1, 5)
    demo = generate(2026, day)
    values = demo.model_dump()
    fresh = dict(values["cohorts"][0], sale_date=day, deadline=date(2027, 1, 7), cohort_id="fresh")
    values["cohorts"] += (fresh,)
    fit = Fit(MemoryInventory(Dataset(**values)), day)
    out = forecast(fit, 90, "SYN-001")
    assert out == forecast(fit, 90, "SYN-001")
    short = forecast(fit, 2, "SYN-001")
    assert short.scenarios["base"].total_receipts.tail > 0
    for c in out.cohorts:
        low, base, high = c.requests.values()
        assert 0 <= low.expected <= base.expected <= high.expected <= c.eligible
        assert all(0 <= a <= b <= d for a, b, d in zip(low.daily, base.daily, high.daily))
        assert all(x == 0 for x, day in zip(base.daily, out.dates) if day > c.deadline)
        if c.cohort_id == "fresh":
            assert base.daily[0] > 0 and base.daily[1] > 0
    for name, scenario in out.scenarios.items():
        line = scenario.total_receipts
        assert line.expected <= out.pending + out.eligible
        assert line.expected == pytest.approx(scenario.requests.expected + out.pending)
        assert min(line.remaining) >= 0
        brief = short.scenarios[name].total_receipts
        assert brief.daily == pytest.approx(line.daily[:2])
        assert brief.tail + sum(brief.daily) == pytest.approx(line.expected)


def test_portfolio_reconciliation():
    day = date(2027, 1, 5)
    fit = Fit(MemoryInventory(generate(2026, day)), day)
    all_skus = forecast(fit, 10)
    parts = [forecast(fit, 10, sku) for sku in fit.history]
    assert all_skus.pending == sum(p.pending for p in parts)
    for level, scenario in all_skus.scenarios.items():
        actual = np.sum([p.scenarios[level].total_receipts.daily for p in parts], axis=0)
        np.testing.assert_allclose(scenario.total_receipts.daily, actual)


def test_cost_independence_and_remaining_order():
    day = date(2027, 1, 5)
    demo = generate(2026, day)
    fit = Fit(MemoryInventory(demo), day)
    no_prices = Fit(MemoryInventory(Dataset(**(demo.model_dump() | {"costs": []}))), day)
    for sku in ("SYN-003", "SYN-004", "SYN-005"):
        result = forecast(fit, 90, sku)
        assert result == forecast(no_prices, 90, sku)
        for field in ("requests", "new_receipts", "total_receipts"):
            curves = [getattr(s, field) for s in result.scenarios.values()]
            for values in zip(*(c.remaining for c in curves)):
                assert 0 <= values[0] <= values[1] <= values[2]
            for line in curves:
                np.testing.assert_allclose(np.add(line.remaining, line.cumulative), line.expected)
