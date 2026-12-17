"""Descriptive measures at the dataset cutoff. No projections."""
from collections import Counter
from decimal import Decimal, localcontext

from app.models.inventory import Currency, Record
from app.repositories.inventory import InventoryRepository


class Metrics(Record):
    total_products: int
    unique_skus: int
    active: int
    paused: int
    closed: int
    currency: Currency
    units_sold: int | None
    requested_units: int | None
    awaiting_receipt: int | None
    awaiting_resolution: int | None
    resolved: int | None
    eligible_units: int | None
    observed_request_rate: Decimal | None
    sellable: int | None
    unsellable: int | None
    stranded: int | None
    reserved: int | None
    stranded_acquisition_value: Decimal | None
    storage_by_period: dict[str, Decimal] | None
    indicators: dict[str, list[str]]


def describe(repo: InventoryRepository, sku: str | None = None) -> Metrics:
    # Enough precision for 18-digit quantities multiplied by decimal unit prices.
    with localcontext() as context:
        context.prec = 50
        return _measure(repo, sku)


def _measure(repo: InventoryRepository, sku: str | None) -> Metrics:
    products = repo.products() if sku is None else (repo.product(sku),)
    listings = Counter(p.listing_status for p in products)
    cutoff = repo.metadata.reference_date
    states: Counter[str] = Counter()
    stock: Counter[str] = Counter()
    indicators: dict[str, list[str]] = {}
    storage: dict[str, Decimal] = {}
    sold = eligible = 0
    stranded_value = Decimal(0)

    def flag(reason: str, key: str) -> None:
        indicators.setdefault(reason, []).append(key)

    for product in products:
        key = product.sku
        requested: Counter[str] = Counter()
        for record in repo.returns(key):
            requested[record.cohort_id] += record.quantity
            states[record.status] += record.quantity
        cohorts = repo.cohorts(key)
        if not cohorts:
            flag("missing_sales", key)
        elif len(cohorts) == 1:
            flag("single_cohort", key)
        for cohort in cohorts:
            sold += cohort.units_sold
            if cohort.deadline >= cutoff:
                eligible += cohort.units_sold - requested[cohort.cohort_id]

        costs = repo.cost(key)
        if costs is None:
            flag("missing_cost", key)
        snapshots = repo.snapshots(key)
        if not snapshots:
            flag("missing_stock", key)
            continue
        latest = snapshots[-1]
        for bucket in ("sellable", "unsellable", "stranded", "reserved"):
            quantity = getattr(latest, bucket)
            if quantity is None:
                flag("untracked_reserved", key)
            else:
                stock[bucket] += quantity
        stranded_value += latest.stranded * product.acquisition_cost
        if costs:
            period = costs.storage_period
            storage[period] = storage.get(period, Decimal(0)) + latest.total * costs.storage

    sales_known = "missing_sales" not in indicators
    stock_known = "missing_stock" not in indicators
    all_buckets = stock_known and "untracked_reserved" not in indicators
    return Metrics(
        total_products=len(products), unique_skus=len({p.sku for p in products}),
        active=listings["active"], paused=listings["paused"], closed=listings["closed"],
        currency=products[0].currency, units_sold=sold if sales_known else None,
        requested_units=states.total() if sales_known else None,
        awaiting_receipt=states["requested"] if sales_known else None,
        awaiting_resolution=states["received"] if sales_known else None,
        resolved=states["resolved"] if sales_known else None,
        eligible_units=eligible if sales_known else None,
        observed_request_rate=Decimal(states.total()) / sold if sales_known and sold else None,
        sellable=stock["sellable"] if stock_known else None,
        unsellable=stock["unsellable"] if stock_known else None,
        stranded=stock["stranded"] if stock_known else None,
        reserved=stock["reserved"] if all_buckets else None,
        stranded_acquisition_value=stranded_value if stock_known else None,
        storage_by_period=storage if all_buckets and "missing_cost" not in indicators else None,
        indicators=indicators,
    )
