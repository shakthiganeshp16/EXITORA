"""Monitor observed snapshots only. Never age a dataset beyond its evidence."""
from datetime import UTC, date, datetime
from decimal import Decimal
from hashlib import sha256
from typing import Literal

from app.models.inventory import Record
from app.repositories.inventory import InventoryRepository
from app.repositories.registry import DatasetStore
from app.services.analytics import describe
from app.services.forecast import forecast
from app.services.optimization import Optimizer


class Signal(Record):
    sku: str
    season: str
    currency: str
    asin: str | None
    risk: Literal["Stranded", "Pending", "Review", "Exposed", "Clear"]
    stranded: int | None
    pending: int | None
    arrivals: Decimal | None
    holding: Decimal | None
    storage: Decimal | None
    period: str | None
    exit: date | None
    status: str


class Alert(Record):
    sku: str
    before: Signal | None
    current: Signal
    changes: list[str]


class Report(Record):
    dataset_id: str
    reference_date: date
    synthetic: bool
    baseline: str | None
    baseline_date: date | None
    created: datetime
    signals: list[Signal]
    alerts: list[Alert]


class History(Record):
    reports: list[Report]
    scheduled: bool
    refreshed: datetime | None = None


def measure(repo: InventoryRepository) -> dict[str, Signal]:
    horizon = min(90, (date.max - repo.metadata.reference_date).days)
    if horizon < 1:
        raise ValueError("No forecast dates available")
    engine = Optimizer(repo, horizon)
    result = {}
    for p in repo.products():
        sku = p.sku
        m = describe(repo, sku)
        profile = repo.cost(sku)
        decision = engine.decide(sku)
        receipts = forecast(engine.fit, horizon, sku).scenarios["base"].total_receipts
        holding = (decision.comparisons["base"].recommended.holding_cost
                   if decision.comparisons else None)
        risk = ("Stranded" if m.stranded else "Pending" if m.awaiting_receipt else
                "Review" if m.indicators or decision.status == "unavailable" or not receipts else
                "Exposed" if receipts.expected else "Clear")
        result[sku] = Signal(
            sku=sku, season=p.season, asin=p.asin, currency=p.currency, risk=risk,
            stranded=m.stranded, pending=m.awaiting_receipt,
            arrivals=Decimal(str(round(receipts.expected, 2))) if receipts else None,
            holding=Decimal(format(holding, ".2f")) if holding is not None else None,
            storage=profile.storage if profile else None, period=profile.storage_period if profile else None,
            exit=decision.recommended_date, status=decision.status,
        )
    return result


def compare(current: Signal, prior: Signal | None) -> Alert | None:
    if prior and (prior.currency != current.currency or prior.season != current.season
                  or prior.asin != current.asin):
        prior = None
    if prior:
        changes = [key for key in ("risk", "stranded", "pending", "arrivals", "holding",
                                    "storage", "period", "exit", "status")
                   if getattr(current, key) != getattr(prior, key)]
    else:
        changes = ["initial"] if current.risk in ("Stranded", "Review", "Pending") else []
    if changes:
        return Alert(sku=current.sku, before=prior, current=current, changes=changes)
    return None


def history(store: DatasetStore, identifier: str, scheduled: bool) -> History:
    reports = [Report.model_validate_json(raw) for raw in store.reports(identifier)]
    return History(reports=sorted(reports, key=lambda r: (r.baseline_date or date.min,
                                                          r.baseline or "", r.created), reverse=True),
                   scheduled=scheduled)


def refresh(store: DatasetStore, repo: InventoryRepository, scheduled: bool) -> History:
    meta = repo.metadata
    older = sorted((m for m in store.metadata() if m.reference_date < meta.reference_date
                    and (m.synthetic, m.seed) == (meta.synthetic, meta.seed)),
                   key=lambda m: (m.reference_date, m.dataset_id), reverse=True)
    current = measure(repo)
    baseline, previous = None, {}
    for candidate in older:
        other = store.get(candidate.dataset_id)
        if any(p.sku in current and (p.currency, p.season, p.asin) ==
               (current[p.sku].currency, current[p.sku].season, current[p.sku].asin)
               for p in other.products()):
            baseline, previous = candidate, measure(other)
            break
    alerts = [a for sku, row in current.items() if (a := compare(row, previous.get(sku)))]
    report = Report(dataset_id=meta.dataset_id, synthetic=meta.synthetic,
                    reference_date=meta.reference_date, created=datetime.now(UTC),
                    baseline=baseline.dataset_id if baseline else None,
                    baseline_date=baseline.reference_date if baseline else None,
                    signals=list(current.values()), alerts=alerts)
    digest = sha256(report.model_dump_json(exclude={"created"}).encode()).hexdigest()
    store.save_report(meta.dataset_id, digest, report.model_dump_json().encode())
    return history(store, meta.dataset_id, scheduled).model_copy(update={"refreshed": report.created})
