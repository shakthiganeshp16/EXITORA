from datetime import date
from decimal import Decimal as D

import numpy as np
import pytest
from pydantic import ValidationError

from app.models.inventory import Dataset
from app.services.exit_costs import Charges, best, evaluate, storage_schedule
from app.services.forecast import curve


def run(data, **kwargs):
    dataset = Dataset(**data)
    return evaluate(dataset.metadata.reference_date, dataset.snapshots[0], dataset.costs[0],
                    D("4.20"), D(6), curve(np.array([1., 0., 0.]), 1),
                    curve(np.array([0., 2., 0.]), 2.5), Charges(**kwargs))


def test_costs_reconcile_and_tail_survives(data):
    now, tomorrow, optimal, end = run(data)
    assert best([now, tomorrow, optimal, end]) == optimal
    assert optimal.exit_date == date(2027, 1, 1)
    assert optimal.pending_by_exit == 1 and optimal.new_by_exit == 2
    assert optimal.late_units == optimal.new_after == D("0.5")
    assert optimal.existing_stranded == 2 and optimal.existing_acquisition_exposure == D("8.4")
    assert optimal.late_acquisition_exposure == D("2.1")
    assert optimal.removal_cost == optimal.liquidation_recovery == D("2.5")
    assert optimal.processing_cost == 7 and optimal.storage_cost == D("0.06")
    assert optimal.net_recovery == D("10.94")
    assert optimal.disposal_cost is optimal.extra_holding_cost is None
    assert now.net_recovery == -7
    assert end.net_recovery < optimal.net_recovery


def test_expensive_holding_and_tie(data):
    assert best(run(data, extra_holding=20)) == run(data)[0].model_copy(
        update={"extra_holding_cost": D(0)})
    data["costs"][0]["storage"] = 50
    assert best(run(data)).exit_date == date(2026, 12, 30)
    data["costs"][0]["storage"] = 0
    assert best(run(data)).exit_date == date(2027, 1, 1)


def test_disposal_excludes_removal_and_liquidation(data):
    data["costs"][0]["removal"] = 4
    row = run(data, disposal="0.50")[0]
    assert row.disposal_cost == D("2.75")
    assert row.removal_cost == row.liquidation_recovery == 0
    with pytest.raises(ValidationError):
        Charges(disposal="-1")


def test_month_proration(data):
    data["costs"][0].update(storage_period="month", storage=31)
    cost = Dataset(**data).costs[0]
    assert storage_schedule(date(2027, 1, 30), 2, cost) == [0, 1, 1 + D(31) / 28]
