"""Rolling-origin evaluation for already sold units only."""
from datetime import date, timedelta

import numpy as np

from app.models.inventory import Record
from app.repositories.inventory import InventoryRepository
from app.services.forecast import forecast
from app.services.hazards import Fit


class Sample(Record):
    cutoff: date
    sku: str
    target: str
    observed: int
    predicted: float
    baseline: float


def historical_rates(fit: Fit, sku: str, days: int) -> tuple[float, float]:
    """Constant pooled events per observed at-risk unit-day, independent of age."""
    request, receipt = fit.pools[("dataset", "")]
    p = request.events.total() / request.exposure.total()
    q = receipt.events.total() / receipt.exposure.total() if receipt.units else 0
    history = fit.history[sku]
    daily = np.zeros(days)
    for c in history.cohorts:
        n = min(days, (c.deadline - fit.cutoff).days)
        if n > 0:
            left = c.units_sold - history.requested[c.cohort_id]
            daily[:n] += left * p * (1 - p) ** np.arange(n)
    pending = history.waiting.total() * (1 - (1 - q) ** days)
    new = daily @ (1 - (1 - q) ** np.arange(days, 0, -1))
    return float(daily.sum()), float(pending + new)


def evaluate(repo: InventoryRepository, cutoff: date, days: int = 7) -> list[Sample]:
    if not 1 <= days <= min(180, (repo.metadata.reference_date - cutoff).days):
        raise ValueError("evaluation needs a fully observed follow-up window")
    fit = Fit(repo, cutoff)
    end = cutoff + timedelta(days=days)
    rows = []
    for sku, history in fit.history.items():
        if not history.cohorts:
            continue
        base = forecast(fit, days, sku).scenarios["base"]
        naive = historical_rates(fit, sku, days)
        known = {c.cohort_id for c in history.cohorts}
        records = [r for r in repo.returns(sku) if r.cohort_id in known]
        for target, curve, baseline, field in (
            ("requests", base.requests, naive[0], "requested"),
            ("receipts", base.total_receipts, naive[1], "received"),
        ):
            if curve is None:
                continue
            observed = sum(r.quantity for r in records
                           if (event := getattr(r, field)) and cutoff < event <= end)
            rows.append(Sample(cutoff=cutoff, sku=sku, target=target, observed=observed,
                               predicted=curve.cumulative[-1], baseline=baseline))
    return rows


def scores(samples: list[Sample]) -> dict:
    report = {}
    for target in ("requests", "receipts"):
        rows = [s for s in samples if s.target == target]
        metrics = {"n": len(rows)}
        if rows:
            for model in ("predicted", "baseline"):
                errors = np.array([getattr(s, model) - s.observed for s in rows])
                metrics[model] = dict(mae=float(np.abs(errors).mean()),
                                      rmse=float(np.sqrt((errors ** 2).mean())),
                                      bias=float(errors.mean()))
        report[target] = metrics
    return report
