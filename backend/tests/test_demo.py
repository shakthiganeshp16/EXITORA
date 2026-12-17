import csv
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from app.models.inventory import Category, Dataset

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.generate_demo import export, generate


def test_reproducible_csv(tmp_path):
    day = date(2027, 1, 5)
    a, b = tmp_path / "a", tmp_path / "b"
    demo = generate(2026, day)
    export(demo, a)
    export(generate(2026, day), b)
    assert generate(7, day).products != demo.products
    assert generate(2026, date(2027, 1, 6)).cohorts != demo.cohorts
    assert len(list(a.glob("*.csv"))) == 6
    for file in a.glob("*.csv"):
        assert file.read_bytes() == (b / file.name).read_bytes()
        with file.open(encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        records = [demo.metadata] if file.stem == "metadata" else getattr(demo, file.stem)
        assert len(rows) == len(records)
        for row, record in zip(rows, records, strict=True):
            assert row["synthetic"] == "true"
            assert row["dataset_id"] == demo.metadata.dataset_id
            for field, value in record.model_dump(mode="json").items():
                if field != "synthetic":
                    assert row[field] == ("" if value is None else str(value))


def test_scenarios_and_balances():
    demo = generate(2026, date(2027, 1, 5))
    assert Dataset.model_validate_json(demo.model_dump_json()) == demo
    assert len(demo.products) == len(demo.snapshots) == len(demo.costs) == 50
    assert {p.category for p in demo.products} == set(Category)
    assert len(demo.cohorts) >= 500
    assert sum(c.units_sold for c in demo.cohorts) >= 5000
    counts = Counter(r.cohort_id for r in demo.returns)
    assert all(counts[c.cohort_id] <= c.units_sold for c in demo.cohorts)
    assert {r.status for r in demo.returns} == {"requested", "received", "resolved"}
    totals = Counter(r.sku for r in demo.returns)
    assert totals["SYN-001"] > 80 and totals["SYN-002"] == 0
    assert any(r.status == "requested" and r.sku == "SYN-003" for r in demo.returns)
    assert demo.costs[3].storage > demo.costs[0].storage
    assert demo.costs[4].resale_new > demo.products[4].acquisition_cost
    assert demo.snapshots[5].stranded > 0
    assert sum(c.units_sold for c in demo.cohorts if c.sku == "SYN-007") == 2
