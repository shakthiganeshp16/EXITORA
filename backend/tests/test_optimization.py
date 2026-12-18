from datetime import date
from decimal import localcontext

import pytest

from app.models.inventory import Dataset
from app.repositories.inventory import MemoryInventory
from app.services.optimization import Optimizer
from scripts.generate_demo import generate


@pytest.mark.parametrize("missing", ["costs", "snapshots", "evidence", "reserved", "paused"])
def test_unavailable(data, missing):
    if missing in ("costs", "snapshots"):
        data[missing] = []
    elif missing == "paused":
        data["products"][0]["listing_status"] = "paused"
    elif missing == "evidence":
        data["snapshots"][0]["reserved"] = 0
        data["cohorts"][0]["deadline"] = "2027-01-01"
    portfolio = Optimizer(MemoryInventory(Dataset(**data))).portfolio()
    assert portfolio.totals is None and portfolio.excluded == {"A": "unavailable"}
    assert portfolio.decisions[0].recommended_date is None


def test_demo_scenario_reconciliation():
    demo = generate(2026, date(2027, 1, 5))
    repo = MemoryInventory(demo)
    portfolio = Optimizer(repo).portfolio()
    assert portfolio.optimized == 49
    assert "USD" in portfolio.decisions[0].explanation and portfolio.decisions[0].policy
    assert portfolio.excluded == {"SYN-006": "closed"}
    closed = portfolio.decisions[5]
    assert closed.closed_exposure["base"].existing_stranded == 26
    assert closed.closed_exposure["base"].closure_cost == 0
    assert portfolio.decisions[6].resale_source == "category"
    with localcontext() as ctx:
        ctx.prec = 60
        for level, totals in portfolio.totals.items():
            rows = [d.comparisons[level] for d in portfolio.decisions if d.comparisons]
            assert totals.net_gain == sum(r.gain_vs_immediate for r in rows)
            for r in rows:
                a, b = r.immediate, r.recommended
                assert a.pending_after == b.pending_after + b.pending_by_exit
                assert a.new_after == b.new_after + b.new_by_exit
                assert b.net_recovery == b.gross_recovery - b.cash_cost
                if level == "base":
                    assert r.gain_vs_immediate >= 0 and r.gain_vs_delayed >= 0
    assert portfolio.decisions[3].recommended_date == demo.metadata.reference_date
    for d in portfolio.decisions:
        if d.comparisons:
            assert all(c.recommended.exit_date == d.recommended_date for c in d.comparisons.values())


def test_no_condition_evidence_or_invalid_horizon():
    data = generate(2026, date(2027, 1, 5)).model_dump()
    for row in data["returns"]:
        row["condition"] = None
    repo = MemoryInventory(Dataset(**data))
    assert Optimizer(repo).decide("SYN-001").status == "unavailable"
    with pytest.raises(ValueError):
        Optimizer(repo, 0)
