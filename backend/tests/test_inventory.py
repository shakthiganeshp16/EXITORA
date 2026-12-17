from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.models.inventory import Dataset


@pytest.fixture
def data():
    return dict(
        metadata=dict(dataset_id="demo", synthetic=True, seed=0,
                      reference_date="2026-12-30", schema_version="1.0"),
        products=[dict(sku="A", name="Scarf", category="winter_apparel", season="winter",
                       currency="USD", acquisition_cost="4.20", volume_m3="0.001",
                       listing_status="active", proposed_end="2027-01-01")],
        cohorts=[dict(sku="A", cohort_id="C", sale_date="2026-12-01", units_sold=2,
                      deadline="2026-12-20", policy_id="demo")],
        returns=[dict(sku="A", cohort_id="C", return_id="R", requested="2026-12-20",
                      quantity=1, status="received", received="2026-12-29")],
        snapshots=[dict(sku="A", snapshot_date="2026-12-30", sellable=1,
                        unsellable=0, stranded=2, total=3)],
        costs=[dict(sku="A", currency="USD", storage="0.03", storage_period="day",
                    removal=1, processing=2, resale_new=6, resale_used=3,
                    resale_damaged=0, liquidation=1)],
    )


def test_late_receipt_and_roundtrip(data):
    dataset = Dataset(**data)
    assert dataset.products[0].acquisition_cost == Decimal("4.20")
    assert dataset.model_dump(mode="json")["products"][0]["acquisition_cost"] == "4.20"
    assert dataset.model_validate_json(dataset.model_dump_json()) == dataset


@pytest.mark.parametrize("entity,changes", [
    ("products", {"category": "unknown"}), ("products", {"sku": " "}),
    ("products", {"volume_m3": 0}), ("products", {"listing_status": "invalid"}),
    ("products", {"proposed_end": "2026-02-30"}), ("costs", {"currency": "INR"}),
    ("cohorts", {"units_sold": -1}), ("cohorts", {"deadline": "2026-11-30"}),
    ("cohorts", {"sku": "missing"}), ("returns", {"cohort_id": "missing"}),
    ("returns", {"requested": "2026-12-21"}), ("returns", {"requested": "2026-11-30"}),
    ("returns", {"received": "2026-12-19"}), ("returns", {"received": "2026-12-31"}),
    ("returns", {"status": "requested"}), ("returns", {"status": "resolved"}),
    ("returns", {"quantity": 0}), ("returns", {"status": "lost"}),
    ("snapshots", {"total": 2}), ("snapshots", {"reserved": -1}),
    ("snapshots", {"sellable": True}), ("snapshots", {"snapshot_date": "2027-01-01"}),
    *[("costs", {"storage": x}) for x in ("-1", "NaN", "Infinity", 0.1, "0.0000001")],
])
def test_invalid(data, entity, changes):
    data[entity][0].update(changes)
    with pytest.raises(ValidationError):
        Dataset(**data)


@pytest.mark.parametrize("entity", ["products", "cohorts", "returns", "snapshots", "costs"])
def test_duplicate(data, entity):
    data[entity] *= 2
    with pytest.raises(ValidationError, match="duplicate"):
        Dataset(**data)


def test_pending_counts_once(data):
    data["returns"].append(dict(data["returns"][0], return_id="P", status="requested",
                                received=None))
    assert len(Dataset(**data).returns) == 2
    data["returns"][1]["quantity"] = 2
    with pytest.raises(ValidationError, match="exceed"):
        Dataset(**data)


def test_missing_and_mismatched(data):
    data["products"].append(dict(data["products"][0], sku="B"))
    data["returns"][0]["sku"] = "B"
    with pytest.raises(ValidationError, match="mismatch"):
        Dataset(**data)
    del data["returns"][0]["requested"]
    with pytest.raises(ValidationError, match="required"):
        Dataset(**data)
