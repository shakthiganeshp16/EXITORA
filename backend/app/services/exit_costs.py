"""Incremental exit economics for a single SKU, conditional on a recovery policy."""
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal, localcontext

from app.models.inventory import Amount, CostProfile, InventorySnapshot, Record
from app.services.forecast import Curve

ZERO = Decimal(0)


class Charges(Record):
    extra_holding: Amount | None = None
    disposal: Amount | None = None


class Breakdown(Record):
    exit_date: date
    pending_by_exit: Decimal
    pending_after: Decimal
    new_by_exit: Decimal
    new_after: Decimal
    late_units: Decimal
    late_acquisition_exposure: Decimal
    existing_stranded: int
    existing_acquisition_exposure: Decimal
    storage_cost: Decimal
    extra_holding_cost: Decimal | None
    holding_cost: Decimal
    processing_cost: Decimal
    closure_cost: Decimal
    removal_cost: Decimal
    disposal_cost: Decimal | None
    resale_recovery: Decimal
    liquidation_recovery: Decimal
    gross_recovery: Decimal
    cash_cost: Decimal
    net_recovery: Decimal


def split(curve: Curve, days: int) -> tuple[Decimal, Decimal]:
    total = Decimal(str(curve.expected))
    after = Decimal(str(curve.remaining[days - 1])) if days else total
    return total - after, after


def storage_schedule(start: date, horizon: int, cost: CostProfile) -> list[Decimal]:
    """Accrued per-unit storage for each close-of-day candidate."""
    schedule = [ZERO]
    for offset in range(1, horizon + 1):
        day = start + timedelta(days=offset)
        divisor = monthrange(day.year, day.month)[1] if cost.storage_period == "month" else 1
        schedule.append(schedule[-1] + cost.storage / divisor)
    return schedule


def evaluate(start: date, stock: InventorySnapshot, cost: CostProfile,
             acquisition: Decimal, resale: Decimal, pending: Curve, new: Curve,
             charges: Charges, *, closed: bool = False) -> list[Breakdown]:
    if stock.sku != cost.sku or len(pending.daily) != len(new.daily):
        raise ValueError("mismatched stock, cost or forecast horizon")
    with localcontext() as context:
        context.prec = 60
        horizon = 0 if closed else len(new.daily)
        held = stock.total - stock.stranded
        disposal = charges.disposal
        discard = disposal is not None and -disposal > cost.liquidation - cost.removal
        results = []
        for days, rate in enumerate(storage_schedule(start, horizon, cost)):
            early_p, late_p = split(pending, days)
            early_n, late_n = split(new, days)
            early = early_p + early_n
            late = late_p + late_n
            handled = stock.stranded + late
            storage = held * rate
            extra = (held * days * charges.extra_holding
                     if charges.extra_holding is not None else None)
            holding = storage + (extra or ZERO)
            closure = ZERO if closed else cost.closure
            processing = (early + late) * cost.processing
            removal = ZERO if discard else handled * cost.removal
            disposal_cost = handled * disposal if discard else (None if disposal is None else ZERO)
            liquidation = ZERO if discard else handled * cost.liquidation
            recovery = early * resale
            gross = recovery + liquidation
            cash = holding + closure + processing + removal + (disposal_cost or ZERO)
            results.append(Breakdown(
                exit_date=start + timedelta(days=days), pending_by_exit=early_p,
                pending_after=late_p, new_by_exit=early_n, new_after=late_n,
                late_units=late, late_acquisition_exposure=late * acquisition,
                existing_stranded=stock.stranded,
                existing_acquisition_exposure=stock.stranded * acquisition,
                storage_cost=storage, extra_holding_cost=extra, holding_cost=holding,
                processing_cost=processing, closure_cost=closure, removal_cost=removal,
                disposal_cost=disposal_cost, resale_recovery=recovery,
                liquidation_recovery=liquidation, gross_recovery=gross,
                cash_cost=cash, net_recovery=gross - cash,
            ))
        return results


def best(rows: list[Breakdown]) -> Breakdown:
    return max(rows, key=lambda r: (r.net_recovery, -r.exit_date.toordinal()))
