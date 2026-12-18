"""Run against the local API after generating the default six-file demo."""
from pathlib import Path

if __package__:
    from .verify_demo import BASE, DEMO, http, load
else:
    from verify_demo import BASE, DEMO, http, load


def verify(files, request):
    root = f"{BASE}/{DEMO}"
    metadata = request(BASE + "/import", files)["metadata"]
    body = {"horizon": 90, "exit_date": "2027-01-19", "changes": {
        "exposure_multiplier": 1.25, "extra_holding": "0.05",
        "recovery_rate": "0.80", "liquidation": "2.00"}}
    dashboard = request(root + "/dashboard", body)
    assert dashboard["estimate_label"] == "synthetic estimate"
    assert dashboard["metadata"] == metadata
    assert dashboard["inventory"] == request(root + "/summary")["metrics"]
    assert dashboard["forecast"] == request(root + "/forecast")
    assert dashboard["optimization"]["totals"] == request(root + "/optimization")["totals"]
    assert dashboard["simulation"]["totals"] == request(root + "/simulate", body)["totals"]
    cards = {item["sku"]: item for item in dashboard["optimization"]["listings"]}
    for number in range(1, 8):
        sku = f"SYN-{number:03}"
        path = root + "/products/" + sku
        row = request(path + "/dashboard", body)
        assert row["metadata"] == metadata and row["product"]["sku"] == sku
        assert row["inventory"] == request(path)["metrics"]
        for key, route in (("forecast", "forecast"), ("optimization", "optimization"),
                           ("simulation", "simulate")):
            result = row[key]
            assert result == request(path + "/" + route, body if route == "simulate" else None)
            assert result["reference_date"] == metadata["reference_date"] and result["sku"] == sku
        assert row["forecast"]["dataset_id"] == row["simulation"]["dataset_id"] == DEMO
        assert row["inventory"]["currency"] == row["optimization"]["currency"] == row["simulation"]["currency"]
        assert cards[sku]["recommended_date"] == row["optimization"]["recommended_date"]
        assert cards[sku]["simulated_date"] == row["simulation"]["recommended_date"]
    original = request(root + "/dashboard")
    assert original["simulation"] is None
    assert original["optimization"]["totals"] == dashboard["optimization"]["totals"]
    return dashboard


if __name__ == "__main__":
    folder = Path(__file__).resolve().parents[1] / "datasets" / DEMO
    result = verify(load(folder), http)
    print("Seven SKUs matched. Synthetic USD baseline and simulation:",
          result["optimization"]["totals"]["base"]["recommended_net"],
          result["simulation"]["totals"]["base"]["recommended"]["net_recovery"])
