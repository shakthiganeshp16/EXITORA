"""Run from the repository root after generating the default synthetic CSVs."""
import json
import sys
from datetime import timedelta
from pathlib import Path

from verify_demo import DEMO, load

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.repositories.inventory import MemoryInventory
from app.services.backtest import evaluate, scores
from app.services.ingestion import parse


if __name__ == "__main__":
    repo = MemoryInventory(parse(load(ROOT / "datasets" / DEMO)))
    if not repo.metadata.synthetic:
        raise ValueError("This demonstration requires synthetic data")
    print("Synthetic seven-day validation only")
    combined = []
    for offset in (28, 21, 14, 7):
        day = repo.metadata.reference_date - timedelta(days=offset)
        rows = evaluate(repo, day)
        print(day, json.dumps(scores(rows)))
        combined.extend(rows)
    print("Combined", json.dumps(scores(combined)))
