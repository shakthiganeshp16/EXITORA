"""Quantity-weighted risk sets at an inclusive, end-of-day cutoff."""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date

import numpy as np

from app.models.inventory import Record, ReturnRecord, SalesCohort
from app.repositories.inventory import InventoryRepository

REQUEST = (0, 8, 22)
RECEIPT = (0, 1, 4, 8)


class Evidence(Record):
    source: str
    quality: str
    cohorts: int
    units: int
    events: int
    unit_days: int
    daily_hazards: tuple[float, ...]


@dataclass
class Risk:
    bands: tuple[int, ...]
    exposure: Counter = field(default_factory=Counter)
    events: Counter = field(default_factory=Counter)
    units: int = 0
    cohorts: set[str] = field(default_factory=set)

    def observe(self, cohort: str, end: int, quantity: int, event: bool) -> None:
        if not quantity:
            return
        self.cohorts.add(cohort)
        self.units += quantity
        for i, start in enumerate(self.bands):
            if start > end:
                break
            stop = self.bands[i + 1] if i + 1 < len(self.bands) else end + 1
            self.exposure[i] += quantity * (min(stop, end + 1) - start)
            if event and end < stop:
                self.events[i] += quantity

    def evidence(self, level: str) -> Evidence:
        days, events = self.exposure.total(), self.events.total()
        if self.bands == REQUEST:
            sufficient = self.units >= 100 and len(self.cohorts) >= 3 and days >= 500
            weight = 100
        else:
            sufficient = events >= 10 and len(self.cohorts) >= 3
            weight = 3
        pooled = (events + 0.5) / (days + 1)
        rates = tuple((self.events[i] + weight * pooled) / (self.exposure[i] + weight)
                      for i in range(len(self.bands))) if sufficient else ()
        quality = "limited" if events < 10 or level == "dataset" else "moderate"
        return Evidence(source=level if sufficient else "insufficient",
                        quality=quality if sufficient else "insufficient",
                        cohorts=len(self.cohorts), units=self.units, events=events,
                        unit_days=days, daily_hazards=rates)


@dataclass
class History:
    cohorts: tuple[SalesCohort, ...]
    requested: Counter[str]
    waiting: Counter[int]


class Fit:
    def __init__(self, repo: InventoryRepository, cutoff: date):
        if cutoff > repo.metadata.reference_date:
            raise ValueError("cutoff exceeds dataset observations")
        self.cutoff = cutoff
        self.dataset_id = repo.metadata.dataset_id
        self.history: dict[str, History] = {}
        self.pools = defaultdict(lambda: (Risk(REQUEST), Risk(RECEIPT)))
        self.keys = {}
        for product in repo.products():
            sku = product.sku
            keys = (("sku", sku), ("category", product.category), ("dataset", ""))
            self.keys[sku] = keys
            cohorts = tuple(c for c in repo.cohorts(sku) if c.sale_date <= cutoff)
            requests: dict[str, list[ReturnRecord]] = defaultdict(list)
            waiting, counts = Counter(), Counter()
            for r in repo.returns(sku):
                if r.requested > cutoff:
                    continue
                requests[r.cohort_id].append(r)
                counts[r.cohort_id] += r.quantity
                arrived = r.received is not None and r.received <= cutoff
                delay = ((r.received if arrived else cutoff) - r.requested).days
                if not arrived:
                    waiting[delay] += r.quantity
                for key in keys:
                    self.pools[key][1].observe(r.cohort_id, delay, r.quantity, arrived)
            for c in cohorts:
                age = (min(c.deadline, cutoff) - c.sale_date).days
                for key in keys:
                    risk = self.pools[key][0]
                    for r in requests[c.cohort_id]:
                        risk.observe(c.cohort_id, (r.requested - c.sale_date).days, r.quantity, True)
                    risk.observe(c.cohort_id, age, c.units_sold - counts[c.cohort_id], False)
            self.history[sku] = History(cohorts, counts, waiting)

    def evidence(self, sku: str, bands: tuple[int, ...]) -> Evidence:
        for key in self.keys[sku]:
            evidence = self.pools[key][int(bands == RECEIPT)].evidence(key[0])
            if evidence.daily_hazards:
                return evidence
        return evidence


def distribution(bands: tuple[int, ...], evidence: Evidence, start: int,
                 length: int, horizon: int) -> tuple[np.ndarray, float]:
    """First event on each displayed day and probability over the full risk interval."""
    mass = np.zeros(horizon)
    survival = 1.0
    total = 0.0
    for i, (lower, hazard) in enumerate(zip(bands, evidence.daily_hazards, strict=True)):
        upper = bands[i + 1] if i + 1 < len(bands) else start + length
        offset = max(0, lower - start)
        width = min(length, upper - start) - offset
        if width <= 0:
            continue
        shown = max(0, min(width, horizon - offset))
        if shown:
            mass[offset:offset + shown] = survival * hazard * (1 - hazard) ** np.arange(shown)
        probability = 1.0 if hazard >= 1 else -np.expm1(width * np.log1p(-hazard))
        total += survival * probability
        survival *= 1 - probability
    return mass, min(1.0, float(total))
