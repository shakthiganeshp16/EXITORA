"""Generate fictional seasonal inventory CSVs. No marketplace data or policy inputs."""
import argparse
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.models.inventory import Dataset
from app.services.demo import csv_files, generate


def export(dataset: Dataset, directory: Path) -> None:
    files = csv_files(dataset)
    directory.mkdir(exist_ok=True, parents=True)
    for name, contents in files.items():
        (directory / name).write_text(contents, encoding="utf-8", newline="")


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
