from decimal import Decimal

from app.models.inventory import Dataset
from app.repositories.inventory import MemoryInventory
from app.services.analytics import describe


def test_quantities_cutoff_and_latest(data):
    data["cohorts"][0].update(units_sold=8, deadline="2026-12-30")
    data["cohorts"].append(dict(data["cohorts"][0], cohort_id="old", deadline="2026-12-29"))
    row = data["returns"][0]
    row.update(quantity=2)
    data["returns"].extend([
        dict(row, return_id="P", quantity=3, status="requested", received=None),
        dict(row, return_id="D", cohort_id="old", status="resolved", disposition="remove"),
    ])
    data["snapshots"][0].update(reserved=1, total=4)
    data["snapshots"].append(dict(data["snapshots"][0], snapshot_date="2026-12-01",
                                  stranded=99, total=101))
    repo = MemoryInventory(Dataset(**data))
    m = describe(repo)
    assert m == describe(repo, "A")
    assert (m.units_sold, m.requested_units, m.eligible_units) == (16, 7, 3)
    assert (m.awaiting_receipt, m.awaiting_resolution, m.resolved) == (3, 2, 2)
    assert m.observed_request_rate == Decimal("0.4375")
    assert m.stranded == 2 and m.stranded_acquisition_value == Decimal("8.40")
    assert m.storage_by_period == {"day": Decimal("0.12")}


def test_missing_is_unknown(data):
    data.update(costs=[], snapshots=[], cohorts=[], returns=[])
    m = describe(MemoryInventory(Dataset(**data)))
    assert m.units_sold is m.eligible_units is m.observed_request_rate is None
    assert m.storage_by_period is m.stranded is m.stranded_acquisition_value is None
    assert set(m.indicators) == {"missing_cost", "missing_stock", "missing_sales"}


def test_independent_periods_and_coverage(data):
    data["products"].append(dict(data["products"][0], sku="B", listing_status="paused"))
    data["snapshots"][0]["reserved"] = 0
    data["snapshots"].append(dict(data["snapshots"][0], sku="B"))
    data["costs"].append(dict(data["costs"][0], sku="B", storage_period="month"))
    repo = MemoryInventory(Dataset(**data))
    m = describe(repo)
    assert m.storage_by_period == {"month": Decimal(".09"), "day": Decimal(".09")}
    assert m.paused == 1 and m.units_sold is None
    assert describe(repo, "A").units_sold == 2
    data["snapshots"][1]["reserved"] = None
    m = describe(MemoryInventory(Dataset(**data)))
    assert m.storage_by_period is m.reserved is None and m.stranded == 4
