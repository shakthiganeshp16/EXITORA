from datetime import date

import pytest

from app.repositories.inventory import MemoryInventory
from app.services.simulation import SimulationInput, Simulator
from scripts.generate_demo import generate

DAY = date(2027, 1, 5)


@pytest.fixture
def repo():
    return MemoryInventory(generate(2026, DAY))


def test_identity_and_selected_boundaries(repo):
    simulator = Simulator(repo, SimulationInput(exit_date=DAY))
    result = simulator.run("SYN-001")
    assert result.recommended_date == result.baseline_date and not result.impacts
    for case in result.scenarios.values():
        assert case.recommended.net_change == 0
        assert case.selected == case.immediate
    with pytest.raises(ValueError):
        Simulator(repo, SimulationInput(exit_date="2027-01-04"))
    with pytest.raises(ValueError):
        Simulator(repo, SimulationInput(exit_date="2027-01-13", horizon=7))


def test_isolated_effects_and_reconciliation(repo):
    inputs = SimulationInput(exit_date="2027-01-12", horizon=7, changes=dict(
        extra_holding="10", recovery_rate="0.8", exposure_multiplier=1.25, liquidation="2"))
    result = Simulator(repo, inputs).run("SYN-001")
    assert len(result.impacts) == 4 and result.recommended_date == DAY
    assert next(i for i in result.impacts if i.input == "extra_holding").date_in_isolation == DAY
    for case in result.scenarios.values():
        assert case.selected.breakdown.exit_date == inputs.exit_date
        assert case.selected.net_change == pytest.approx(
            case.selected.breakdown.net_recovery - case.baseline.net_recovery)
        assert case.recommended == case.immediate
    assert result.scenarios["base"].baseline == Simulator(repo, SimulationInput(
        exit_date=DAY, horizon=7)).run("SYN-001").scenarios["base"].recommended.breakdown


def test_exclusions_and_totals(repo):
    out = Simulator(repo, SimulationInput(exit_date="2027-01-12", horizon=7)).portfolio()
    assert out.synthetic and out.excluded == {"SYN-006": "closed"}
    assert out.included == 49 and out.decisions[5].closed_exposure["base"].existing_stranded == 26
    assert out.totals["base"]["recommended"].net_change == 0
    for level, strategies in out.totals.items():
        for name, row in strategies.items():
            assert row.net_recovery == pytest.approx(sum(
                getattr(d.scenarios[level], name).breakdown.net_recovery
                for d in out.decisions if d.scenarios))
