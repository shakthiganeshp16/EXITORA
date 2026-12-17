"""Immutable inventory records and cross-record invariants for one dataset."""
from collections import Counter
from datetime import date
from decimal import Decimal
from enum import StrEnum
from collections.abc import Callable
from typing import Annotated, Literal, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator


def exact_number(value: object) -> object:
    if isinstance(value, (bool, float)):
        raise ValueError("use decimal text, integer or Decimal")
    return value


def calendar_date(value: object) -> object:
    if type(value) is date or (isinstance(value, str) and len(value) == 10
                               and value[4] == value[7] == "-"):
        return value
    raise ValueError("expected YYYY-MM-DD")


Day = Annotated[date, BeforeValidator(calendar_date)]
Text = Annotated[str, Field(min_length=1)]
Count = Annotated[int, Field(strict=True, ge=0)]
Positive = Annotated[int, Field(strict=True, gt=0)]
Amount = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=6),
                   BeforeValidator(exact_number)]
Currency = Literal["USD", "INR", "EUR", "GBP", "CAD", "AUD"]


class Category(StrEnum):
    CHRISTMAS = "christmas_decorations"
    APPAREL = "winter_apparel"
    GIFTS = "gift_sets"
    PARTY = "new_year_party_supplies"
    HOME = "seasonal_home_accessories"


class Status(StrEnum):
    REQUESTED = "requested"
    RECEIVED = "received"
    RESOLVED = "resolved"


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class Product(Record):
    sku: Text
    asin: Annotated[str, Field(pattern=r"^[A-Z0-9]{10}$")] | None = None
    name: Text
    category: Category
    season: Text
    currency: Currency
    acquisition_cost: Amount
    volume_m3: Annotated[Amount, Field(gt=0)]
    listing_status: Literal["active", "closed", "paused"]
    proposed_end: Day


class SalesCohort(Record):
    cohort_id: Text
    sku: Text
    sale_date: Day
    units_sold: Positive
    deadline: Day
    policy_id: Text

    @model_validator(mode="after")
    def window(self) -> Self:
        if self.deadline < self.sale_date:
            raise ValueError("deadline precedes sale")
        return self


class ReturnRecord(Record):
    return_id: Text
    sku: Text
    cohort_id: Text
    quantity: Positive
    requested: Day
    received: Day | None = None
    status: Status
    condition: Literal["new", "used", "damaged"] | None = None
    disposition: Literal["restock", "liquidate", "remove"] | None = None

    @model_validator(mode="after")
    def lifecycle(self) -> Self:
        if (self.status == Status.REQUESTED) != (self.received is None):
            raise ValueError("only requested returns must lack a receipt date")
        if self.received and self.received < self.requested:
            raise ValueError("receipt precedes request")
        if (self.status == Status.RESOLVED) != (self.disposition is not None):
            raise ValueError("provide disposition exactly when resolved")
        return self


class InventorySnapshot(Record):
    sku: Text
    snapshot_date: Day
    sellable: Count
    unsellable: Count
    stranded: Count
    reserved: Count | None = None
    total: Count

    @model_validator(mode="after")
    def reconcile(self) -> Self:
        if self.total != self.sellable + self.unsellable + self.stranded + (self.reserved or 0):
            raise ValueError("total must equal the sum of disjoint tracked stock buckets")
        return self


class CostProfile(Record):
    sku: Text
    currency: Currency
    storage: Amount
    storage_period: Literal["day", "month"]
    removal: Amount
    processing: Amount
    resale_new: Amount
    resale_used: Amount
    resale_damaged: Amount
    liquidation: Amount
    closure: Amount = Decimal(0)
    reactivation: Amount = Decimal(0)


class DatasetMetadata(Record):
    dataset_id: Text
    synthetic: bool = Field(strict=True)
    seed: Count | None = None
    reference_date: Day
    schema_version: Literal["1.0"]

    @model_validator(mode="after")
    def provenance(self) -> Self:
        if self.synthetic and self.seed is None:
            raise ValueError("synthetic data requires a generation seed")
        return self


class IntegrityError(ValueError):
    """Retain the offending record for source mapping without echoing its contents."""

    def __init__(self, row: Record, field: str, message: str):
        self.row = row
        self.field = field
        super().__init__(message)


def unique[T: Record, K](rows: tuple[T, ...], key: Callable[[T], K], field: str) -> dict[K, T]:
    index = {}
    for row in rows:
        identifier = key(row)
        if identifier in index:
            raise IntegrityError(row, field, f"duplicate {field}")
        index[identifier] = row
    return index


class Dataset(Record):
    metadata: DatasetMetadata
    products: tuple[Product, ...] = Field(min_length=1)
    cohorts: tuple[SalesCohort, ...]
    returns: tuple[ReturnRecord, ...]
    snapshots: tuple[InventorySnapshot, ...]
    costs: tuple[CostProfile, ...]

    @model_validator(mode="after")
    def reconcile(self) -> Self:
        cutoff = self.metadata.reference_date
        products = unique(self.products, lambda p: p.sku, "sku")
        cohorts = unique(self.cohorts, lambda c: c.cohort_id, "cohort_id")
        unique(self.returns, lambda r: r.return_id, "return_id")
        unique(self.snapshots, lambda s: (s.sku, s.snapshot_date), "snapshot_date")
        unique(self.costs, lambda c: c.sku, "sku")
        for rows in (self.cohorts, self.returns, self.snapshots, self.costs):
            for row in rows:
                if row.sku not in products:
                    raise IntegrityError(row, "sku", "unknown SKU")
        for item in (*self.products, *self.costs):
            if item.currency != self.products[0].currency:
                raise IntegrityError(item, "currency", "mixed currencies: separate datasets by currency")
        for cohort in self.cohorts:
            if cohort.sale_date > cutoff:
                raise IntegrityError(cohort, "sale_date", "future sale")
        for snapshot in self.snapshots:
            if snapshot.snapshot_date > cutoff:
                raise IntegrityError(snapshot, "snapshot_date", "future snapshot")
        counts: Counter[str] = Counter()
        for record in self.returns:
            cohort = cohorts.get(record.cohort_id)
            if cohort is None:
                raise IntegrityError(record, "cohort_id", "unknown cohort")
            if cohort.sku != record.sku:
                raise IntegrityError(record, "sku", "cohort SKU mismatch")
            if not cohort.sale_date <= record.requested <= cohort.deadline:
                raise IntegrityError(record, "requested", "request outside cohort window")
            if (record.received or record.requested) > cutoff:
                field = "requested" if record.requested > cutoff else "received"
                raise IntegrityError(record, field, "future return event")
            counts[record.cohort_id] += record.quantity
            if counts[record.cohort_id] > cohort.units_sold:
                raise IntegrityError(record, "quantity", "returns exceed units sold")
        return self
