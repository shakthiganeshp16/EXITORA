"""Generate fictional seasonal inventory CSVs. No marketplace data or policy inputs."""
import argparse
import csv
import random
import sys
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.models.inventory import (  # noqa: E402
    Category, CostProfile, Dataset, DatasetMetadata, InventorySnapshot,
    Product, ReturnRecord, SalesCohort,
)

NAMES = ("Tree lights", "Wool scarf", "Tea sampler", "Party lanterns", "Throw blanket")


def generate(seed: int, reference: date) -> Dataset:
    rng = random.Random(seed)
    metadata = DatasetMetadata(dataset_id=f"synthetic-v1-{seed}-{reference}", synthetic=True,
                               seed=seed, reference_date=reference, schema_version="1.0")
    products, costs, cohorts, returns, snapshots = [], [], [], [], []
    for i in range(1, 51):
        sku = f"SYN-{i:03}"
        group = (i - 1) % len(NAMES)
        price = Decimal(rng.randint(800, 3000)) / 100
        products.append(Product(
            sku=sku, name=f"{NAMES[group]} {i:02}", category=list(Category)[group],
            season="Winter holidays", currency="USD", acquisition_cost=price,
            volume_m3="0.18" if i == 4 else "0.008",
            listing_status="closed" if i == 6 else "active",
            proposed_end=reference + timedelta(days=-2 if i == 6 else 7),
        ))
        costs.append(CostProfile(
            sku=sku, currency="USD", storage="0.65" if i == 4 else "0.025",
            storage_period="day", removal="1.20", processing="0.80",
            resale_new=price * (Decimal("1.80") if i == 5 else Decimal("1.10")),
            resale_used=price * Decimal("0.65"), resale_damaged="0",
            liquidation=price * Decimal("0.20"), closure=2, reactivation=5,
        ))
        stranded = 26 if i == 6 else 0
        sellable = 0 if stranded else rng.randint(2, 65)
        unsellable = rng.randint(0, 4)
        reserved = 0 if stranded else rng.randint(0, 3)
        snapshots.append(InventorySnapshot(
            sku=sku, snapshot_date=reference, sellable=sellable, unsellable=unsellable,
            reserved=reserved, stranded=stranded,
            total=sellable + unsellable + reserved + stranded,
        ))

        for j in range(1 if i == 7 else 12):
            age = (18 if i == 6 else 4) + 4 * j
            sale = reference - timedelta(days=age)
            window = 60 if i == 1 or j % 3 == 0 else 21
            units = {1: 45, 7: 2}.get(i, rng.randint(9, 24))
            cohort_id = f"{sku}-C{j:02}"
            cohorts.append(SalesCohort(
                sku=sku, cohort_id=cohort_id, sale_date=sale, units_sold=units,
                deadline=sale + timedelta(days=window), policy_id=f"DEMO-{window}",
            ))
            probability = {1: 0.28, 2: 0, 3: 0.18, 7: 0}.get(i, 0.08)
            count = sum(rng.random() < probability for _ in range(units))
            if i == 3 and j == 0:
                count = max(3, count)
            for k in range(count):
                delay = rng.randint(1, min(age, window))
                if i == 3 and j == 0:
                    delay = age
                request = sale + timedelta(days=delay)
                arrival = request + timedelta(days=rng.randint(2, 8))
                received = arrival if arrival <= reference else None
                resolved = arrival + timedelta(days=rng.randint(1, 5)) <= reference
                condition = rng.choice(["new", "new", "used", "damaged"]) if received else None
                outcome = {"new": "restock", "used": "liquidate", "damaged": "remove"}
                returns.append(ReturnRecord(
                    sku=sku, cohort_id=cohort_id, return_id=f"{cohort_id}-R{k:02}",
                    quantity=1, requested=request, received=received, condition=condition,
                    status="resolved" if resolved else "received" if received else "requested",
                    disposition=outcome[condition] if resolved else None,
                ))
    return Dataset(metadata=metadata, products=products, costs=costs, cohorts=cohorts,
                   returns=returns, snapshots=snapshots)


def export(dataset: Dataset, directory: Path) -> None:
    if not dataset.metadata.synthetic:
        raise ValueError("demo export accepts synthetic data only")
    directory.mkdir(exist_ok=True, parents=True)
    meta = dataset.metadata.model_dump(mode="json")
    meta["synthetic"] = "true"
    for name, model in (("metadata", DatasetMetadata), ("products", Product),
                        ("cohorts", SalesCohort), ("returns", ReturnRecord),
                        ("snapshots", InventorySnapshot), ("costs", CostProfile)):
        columns = list(dict.fromkeys(["dataset_id", "synthetic", *model.model_fields]))
        path = directory / f"{name}.csv"
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
            writer.writeheader()
            if name == "metadata":
                writer.writerow(meta)
            else:
                for row in getattr(dataset, name):
                    writer.writerow(dict(dataset_id=meta["dataset_id"], synthetic="true",
                                         **row.model_dump(mode="json")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--reference-date", type=date.fromisoformat, default=date(2027, 1, 5))
    args = parser.parse_args()
    demo = generate(args.seed, args.reference_date)
    output = ROOT / "datasets" / demo.metadata.dataset_id
    export(demo, output)
    print(output)
    print(len(demo.products), "products,", len(demo.cohorts), "cohorts,",
          sum(c.units_sold for c in demo.cohorts), "units sold")
    print(Counter(r.status.value for r in demo.returns))
    print(len(demo.snapshots), "snapshots,", len(demo.costs), "cost profiles")
