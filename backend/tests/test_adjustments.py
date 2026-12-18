from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.repositories.inventory import MemoryInventory
from app.services.forecast import forecast
from app.services.optimization import Adjustments, Optimizer
from scripts.generate_demo import generate


def test_overrides_are_local_and_bounded():
    repo = MemoryInventory(generate(2026, date(2027, 1, 5)))
    engine = Optimizer(repo)
    sku = "SYN-001"
    original = engine.decide(sku)
    profile = repo.cost(sku)
    changed = engine.plan(sku, Adjustments(storage="10", liquidation="0",
                          exposure_multiplier=0, recovery_rate="0.5", extra_holding="1"))
    assert changed.decision.recommended_date == engine.day
    assert changed.decision.resale_per_unit == pytest.approx(original.resale_per_unit * Decimal(".5"))
    for level, path in changed.paths.items():
        assert path[0].pending_after == original.comparisons[level].immediate.pending_after
        assert path[0].new_after == path[0].liquidation_recovery == 0
        assert path[1].extra_holding_cost > 0
    stressed = forecast(engine.fit, 90, sku, exposure_multiplier=10)
    assert all(c.requests["high"].expected <= c.eligible for c in stressed.cohorts)
    assert repo.cost(sku) == profile and engine.decide(sku) == original


@pytest.mark.parametrize("changes", [{"storage": "-1"}, {"exposure_multiplier": 11},
                                    {"liquidation": "NaN"}, {"recovery_rate": "1.1"}])
def test_invalid_adjustments(changes):
    with pytest.raises(ValidationError):
        Adjustments(**changes)
