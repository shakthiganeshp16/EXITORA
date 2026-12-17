"""Verify the default synthetic export against a running loopback API, without app imports."""
import csv
import json
from collections import Counter
from decimal import Decimal, localcontext
from io import StringIO
from pathlib import Path
from urllib.request import Request, urlopen

DEMO = "synthetic-v1-2026-2027-01-05"
BASE = "/api/v1/datasets"


def load(directory: Path) -> dict[str, str]:
    return {f"{name}.csv": (directory / f"{name}.csv").read_text(encoding="utf-8")
            for name in ("metadata", "products", "cohorts", "returns", "snapshots", "costs")}


def independent(files: dict[str, str]) -> dict:
    tables = {key[:-4]: list(csv.DictReader(StringIO(value))) for key, value in files.items()}
    cutoff = tables["metadata"][0]["reference_date"]
    products = {p["sku"]: p for p in tables["products"]}
    latest = {}
    for row in sorted(tables["snapshots"], key=lambda r: r["snapshot_date"]):
        if row["snapshot_date"] <= cutoff:
            latest[row["sku"]] = row
    requests = Counter()
    states = Counter()
    for row in tables["returns"]:
        units = int(row["quantity"])
        requests[row["cohort_id"]] += units
        states[row["status"]] += units
    sold = sum(int(row["units_sold"]) for row in tables["cohorts"])
    open_sales = {r["cohort_id"]: int(r["units_sold"]) for r in tables["cohorts"]
                  if r["deadline"] >= cutoff}
    eligible = sum(open_sales.values()) - sum(requests[key] for key in open_sales)
    buckets = ("sellable", "unsellable", "stranded", "reserved")
    stock = {k: sum(int(row[k]) for row in latest.values()) for k in buckets}
    value = sum(Decimal(products[k]["acquisition_cost"]) * int(r["stranded"])
                for k, r in latest.items())
    daily = sum(Decimal(c["storage"]) * sum(int(latest[c["sku"]][k]) for k in buckets)
                for c in tables["costs"] if c["storage_period"] == "day")
    listings = Counter(p["listing_status"] for p in products.values())
    with localcontext() as ctx:
        ctx.prec = 50
        rate = Decimal(requests.total()) / sold
    return dict(total_products=len(tables["products"]), unique_skus=len(products),
                active=listings["active"], paused=listings["paused"], closed=listings["closed"],
                units_sold=sold, requested_units=requests.total(), awaiting_receipt=states["requested"],
                awaiting_resolution=states["received"], resolved=states["resolved"],
                eligible_units=eligible, observed_request_rate=str(rate), **stock,
                stranded_acquisition_value=str(value), storage_by_period={"day": str(daily)},
                currency="USD", indicators={"single_cohort": ["SYN-007"]})


def verify(files: dict[str, str], request) -> dict:
    result = request(BASE + "/import", files)
    if result["metadata"]["dataset_id"] != DEMO or not result["metadata"]["synthetic"]:
        raise ValueError("expected the default synthetic demo")
    summary = request(f"{BASE}/{DEMO}/summary")["metrics"]
    expected = independent(files)
    if summary != expected:
        raise ValueError(f"summary mismatch: {[k for k in expected if summary.get(k) != expected[k]]}")
    details = [request(f"{BASE}/{DEMO}/products/SYN-{n:03}") for n in range(1, 8)]
    high, low, pending, holding, resale, stranded, sparse = details
    checks = [
        high["metrics"]["eligible_units"] > low["metrics"]["eligible_units"],
        low["metrics"]["requested_units"] == 0,
        pending["metrics"]["awaiting_receipt"] > 0,
        Decimal(holding["costs"]["storage"]) > Decimal(low["costs"]["storage"]),
        Decimal(resale["costs"]["resale_new"]) > Decimal(resale["product"]["acquisition_cost"]),
        stranded["metrics"]["stranded"] > 0 and stranded["product"]["listing_status"] == "closed",
        "single_cohort" in sparse["metrics"]["indicators"],
    ]
    if not all(checks):
        raise ValueError(f"demo scenario mismatch: {checks}")
    return dict(result=result, metrics=summary, scenarios=len(checks))


def http(path: str, files: dict | None = None) -> dict:
    body = json.dumps(files).encode() if files else None
    req = Request("http://127.0.0.1:8000" + path, data=body,
                  headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=15) as response:
        return json.load(response)


if __name__ == "__main__":
    directory = Path(__file__).resolve().parents[1] / "datasets" / DEMO
    print(json.dumps(verify(load(directory), http), indent=2))
