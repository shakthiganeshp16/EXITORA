"""Import the local synthetic demo and print unrounded portfolio and SKU results."""
from collections import Counter
from pathlib import Path

if __package__:
    from .verify_demo import BASE, DEMO, http, load, verify
else:
    from verify_demo import BASE, DEMO, http, load, verify


def check(files, request):
    verified = verify(files, request)
    prefix = f"{BASE}/{DEMO}"
    portfolio = request(prefix + "/forecast")
    assert portfolio["pending"] == verified["metrics"]["awaiting_receipt"]
    assert portfolio["eligible"] == verified["metrics"]["eligible_units"]
    products = []
    for i in range(1, 8):
        sku = f"SYN-{i:03}"
        path = f"{prefix}/products/{sku}"
        detail = request(path)
        output = request(path + "/forecast")
        assert output["sku"] == sku
        assert output["pending"] == detail["metrics"]["awaiting_receipt"]
        assert output["observed_requested"] == detail["metrics"]["requested_units"]
        assert output["eligible"] == sum(c["eligible"] for c in output["cohorts"])
        assert output["reference_date"] == portfolio["reference_date"]
        products.append(output)
    return [portfolio, *products]


if __name__ == "__main__":
    results = check(load(Path(__file__).resolve().parents[1] / "datasets" / DEMO), http)
    for kind in ("requests", "receipts"):
        print(kind, Counter((v[kind]["source"], v[kind]["quality"])
                            for v in results[0]["evidence"].values()))
    print("SKU, sources, observed, eligible, pending, pending tail, (requests, receipts, tail) L/B/H")
    for result in results:
        key = result["sku"]
        levels = [v["source"] for v in result["evidence"][key].values()] if key else []
        print(key or "all", levels, result["observed_requested"], result["eligible"],
              result["pending"], result["pending_receipts"]["tail"],
              [(s["requests"]["expected"], s["total_receipts"]["expected"],
                s["total_receipts"]["tail"]) for s in result["scenarios"].values()])
