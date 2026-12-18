"""Conditional request and arrival projections, with shared SKU/portfolio accounting."""
from collections import Counter
from datetime import date, timedelta
from math import fsum

import numpy as np

from app.models.inventory import Record
from app.services.hazards import Evidence, Fit, RECEIPT, REQUEST, distribution


class Curve(Record):
    expected: float
    daily: tuple[float, ...]
    cumulative: tuple[float, ...]
    remaining: tuple[float, ...]
    tail: float


class Scenario(Record):
    requests: Curve | None
    new_receipts: Curve | None
    total_receipts: Curve | None


class CohortForecast(Record):
    cohort_id: str
    deadline: date
    observed_requested: int
    eligible: int
    requests: dict[str, Curve | None]


class Support(Record):
    requests: Evidence
    receipts: Evidence


class Forecast(Record):
    dataset_id: str
    sku: str | None
    reference_date: date
    method: str = "discrete-time piecewise hazards"
    version: str = "1.0"
    horizon: int
    dates: tuple[date, ...]
    evidence: dict[str, Support]
    status: str
    missing_sales: tuple[str, ...]
    observed_requested: int
    eligible: int | None
    pending: int
    pending_receipts: Curve | None
    scenarios: dict[str, Scenario]
    cohorts: tuple[CohortForecast, ...]
    assumptions: tuple[str, ...] = (
        "End-of-day cutoff, existing sales only. No future sales.",
        "All requested units eventually arrive. Last delay hazard continues indefinitely.",
        "Volume sensitivities use fixed timing and are not calibrated intervals.",
        "Pooled evidence assumes comparable behavior across products and policies.",
    )


def curve(daily: np.ndarray, expected: float) -> Curve:
    # Sum the remaining days backwards to avoid cancellation near exhaustion.
    # Treat sub-precision residuals as numerical noise, even for an expired cohort.
    tail = max(0.0, expected - fsum(daily))
    if tail <= 1e-14 * expected:
        tail = 0.0
    remaining = np.empty_like(daily)
    remaining[-1] = tail
    remaining[:-1] = tail + np.cumsum(daily[:0:-1])[::-1]
    np.minimum(remaining, expected, out=remaining)
    cumulative = np.minimum(np.cumsum(daily), expected)
    cumulative[remaining == 0] = expected
    return Curve(expected=expected, daily=tuple(daily), cumulative=tuple(cumulative),
                 remaining=tuple(remaining), tail=remaining[-1])


def combine(parts: list[Curve | None], horizon: int) -> Curve | None:
    if any(p is None for p in parts):
        return None
    known = [p for p in parts if p is not None]
    daily = sum((np.asarray(p.daily) for p in known), np.zeros(horizon))
    return curve(daily, fsum(p.expected for p in known))


def aggregate(rows: list[Scenario], pending: Curve | None, horizon: int) -> Scenario:
    requests = combine([r.requests for r in rows], horizon)
    future = combine([r.new_receipts for r in rows], horizon)
    return Scenario(requests=requests, new_receipts=future,
                    total_receipts=combine([pending, future], horizon))


LEVELS = ("low", "base", "high")


def forecast(fit: Fit, horizon: int = 90, sku: str | None = None, *,
             exposure_multiplier: float = 1.0) -> Forecast:
    if not 0 <= exposure_multiplier <= 10:
        raise ValueError("exposure multiplier outside 0–10")
    if not 1 <= horizon <= 180 or (date.max - fit.cutoff).days < horizon:
        raise ValueError("horizon must span 1–180 representable future dates")
    keys = [sku] if sku is not None else sorted(fit.history)
    evidence, missing, cohorts, pending_parts = {}, [], [], []
    observed = eligible = pending = 0
    by_level = {level: [] for level in LEVELS}
    for key in keys:
        history = fit.history[key]
        req = fit.evidence(key, REQUEST)
        lag = fit.evidence(key, RECEIPT)
        evidence[key] = Support(requests=req, receipts=lag)
        observed += history.requested.total()
        pending += history.waiting.total()
        if not history.cohorts:
            missing.append(key)

        arrivals = np.zeros(horizon)
        if lag.daily_hazards:
            for wait, quantity in history.waiting.items():
                arrivals += quantity * distribution(RECEIPT, lag, wait + 1, horizon, horizon)[0]
        pending_parts.append(curve(arrivals, history.waiting.total())
                             if lag.daily_hazards or not history.waiting else None)

        # Scale total probability per cohort, preserving the conditional timing shape.
        spread = min(0.75, 1 / np.sqrt(req.events + 1) +
                     {"sku": 0.1, "category": 0.25, "dataset": 0.4}.get(req.source, 0))
        paths = {level: [] for level in LEVELS}
        for c in history.cohorts:
            count = history.requested[c.cohort_id]
            days = (c.deadline - fit.cutoff).days
            left = c.units_sold - count if days > 0 else 0
            eligible += left
            mass, probability = np.zeros(horizon), 0.0
            unknown = left > 0 and not req.daily_hazards
            if left and not unknown:
                start = (fit.cutoff - c.sale_date).days + 1
                mass, probability = distribution(REQUEST, req, start, days, horizon)
            projections = {}
            for level, factor in zip(LEVELS, (1 - spread, 1, 1 + spread), strict=True):
                scale = min(factor * exposure_multiplier, 1 / probability) if probability else 0
                total = left * min(1.0, probability * scale)
                result = None if unknown else curve(mass * scale * left, total)
                paths[level].append(result)
                projections[level] = result
            if sku is not None:
                cohorts.append(CohortForecast(cohort_id=c.cohort_id, deadline=c.deadline,
                                              observed_requested=count, eligible=left,
                                              requests=projections))

        kernel = (distribution(RECEIPT, lag, 0, horizon, horizon)[0]
                  if lag.daily_hazards else None)
        for level in LEVELS:
            requests = combine(paths[level], horizon) if history.cohorts else None
            new = None
            if requests is not None:
                if not requests.expected:
                    new = curve(np.zeros(horizon), 0)
                elif kernel is not None:
                    daily = np.convolve(requests.daily, kernel)[:horizon]
                    new = curve(daily, requests.expected)
            by_level[level].append(Scenario(requests=requests, new_receipts=new,
                                            total_receipts=None))

    outstanding = combine(pending_parts, horizon)
    scenarios = {k: aggregate(v, outstanding, horizon) for k, v in by_level.items()}
    complete = scenarios["base"].total_receipts is not None
    return Forecast(dataset_id=fit.dataset_id, sku=sku, reference_date=fit.cutoff,
                    horizon=horizon, dates=tuple(fit.cutoff + timedelta(days=i + 1)
                                                 for i in range(horizon)),
                    evidence=evidence, status="estimated" if complete else "insufficient",
                    missing_sales=tuple(missing), observed_requested=observed,
                    eligible=None if missing else eligible, pending=pending,
                    pending_receipts=outstanding, scenarios=scenarios, cohorts=tuple(cohorts))
