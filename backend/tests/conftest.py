import sys
from pathlib import Path

import pytest

from app.models.inventory import Dataset

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.generate_demo import export


@pytest.fixture
def files(data, tmp_path):
    export(Dataset(**data), tmp_path)
    return {p.name: p.read_text(encoding="utf-8") for p in tmp_path.glob("*.csv")}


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
