from datetime import date

from app.repositories.inventory import MemoryInventory
from app.services.dashboard import Workflow
from app.services.optimization import Optimizer
from app.services.simulation import SimulationInput, Simulator
from scripts.generate_demo import generate


def test_one_baseline_and_fit(monkeypatch):
    repo = MemoryInventory(generate(2026, date(2027, 1, 5)))
    inputs = SimulationInput(exit_date="2027-01-12", horizon=14,
                             changes={"recovery_rate": "0.7"})
    simulator = Simulator(repo, inputs)
    original = simulator.engine.plan
    calls = []

    def count(*args):
        calls.append(args)
        return original(*args)

    monkeypatch.setattr(simulator.engine, "plan", count)
    workflow = Workflow(simulator)
    portfolio = workflow.portfolio()
    assert len(calls) == 100  # Baseline and modified plan per listing.
    assert portfolio.estimate_label == "synthetic estimate"
    assert portfolio.forecast.horizon == inputs.horizon
    assert portfolio.optimization.totals == Optimizer(repo, 14).portfolio().totals
    assert portfolio.simulation.totals == Simulator(repo, inputs).portfolio().totals
    assert portfolio.simulation.excluded == {"SYN-006": "closed"}


def test_missing_data_stays_unknown(data):
    from app.models.inventory import Dataset

    data.update(cohorts=[], returns=[], snapshots=[], costs=[])
    result = Workflow(Optimizer(MemoryInventory(Dataset(**data)))).product("A")
    assert result.inventory.units_sold is None
    assert result.forecast.status == "insufficient"
    assert result.optimization.status == "unavailable"
    assert result.simulation is None
