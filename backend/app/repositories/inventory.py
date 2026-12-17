"""One repository instance represents one seller dataset."""
from typing import Protocol

from app.models.inventory import (
    CostProfile, Dataset, DatasetMetadata, InventorySnapshot, Product,
    ReturnRecord, SalesCohort, Status,
)


class InventoryRepository(Protocol):
    @property
    def metadata(self) -> DatasetMetadata: ...
    def products(self) -> tuple[Product, ...]: ...
    def product(self, sku: str) -> Product: ...
    def cost(self, sku: str) -> CostProfile | None: ...
    def snapshots(self, sku: str) -> tuple[InventorySnapshot, ...]: ...
    def cohorts(self, sku: str) -> tuple[SalesCohort, ...]: ...
    def cohort(self, cohort_id: str) -> SalesCohort: ...
    def returns(self, sku: str, cohort_id: str | None = None) -> tuple[ReturnRecord, ...]: ...
    def save_return(self, record: ReturnRecord) -> None: ...


class MemoryInventory:
    def __init__(self, dataset: Dataset):
        self._dataset = dataset
        self._products = {p.sku: p for p in dataset.products}
        self._costs = {c.sku: c for c in dataset.costs}
        self._cohorts = {c.cohort_id: c for c in dataset.cohorts}
        self._returns = {r.return_id: r for r in dataset.returns}

    @property
    def metadata(self) -> DatasetMetadata:
        return self._dataset.metadata

    def products(self) -> tuple[Product, ...]:
        return tuple(self._products[key] for key in sorted(self._products))

    def product(self, sku: str) -> Product:
        return self._products[sku]

    def cost(self, sku: str) -> CostProfile | None:
        self.product(sku)
        return self._costs.get(sku)

    def snapshots(self, sku: str) -> tuple[InventorySnapshot, ...]:
        self.product(sku)
        rows = (s for s in self._dataset.snapshots if s.sku == sku)
        return tuple(sorted(rows, key=lambda s: s.snapshot_date))

    def cohorts(self, sku: str) -> tuple[SalesCohort, ...]:
        self.product(sku)
        rows = (c for c in self._cohorts.values() if c.sku == sku)
        return tuple(sorted(rows, key=lambda c: (c.sale_date, c.cohort_id)))

    def cohort(self, cohort_id: str) -> SalesCohort:
        return self._cohorts[cohort_id]

    def returns(self, sku: str, cohort_id: str | None = None) -> tuple[ReturnRecord, ...]:
        self.product(sku)
        if cohort_id is not None and self.cohort(cohort_id).sku != sku:
            raise ValueError("cohort SKU mismatch")
        rows = (r for r in self._returns.values() if r.sku == sku
                and (cohort_id is None or r.cohort_id == cohort_id))
        return tuple(sorted(rows, key=lambda r: (r.requested, r.return_id)))

    def save_return(self, record: ReturnRecord) -> None:
        previous = self._returns.get(record.return_id)
        if previous == record:
            return
        if previous is None:
            if record.status != Status.REQUESTED:
                raise ValueError("new return must start as requested")
        else:
            next_state = {Status.REQUESTED: Status.RECEIVED, Status.RECEIVED: Status.RESOLVED}
            if next_state.get(previous.status) != record.status:
                raise ValueError("expected requested -> received -> resolved")
            for field in ("sku", "cohort_id", "quantity", "requested", "received"):
                value = getattr(previous, field)
                if value is not None and value != getattr(record, field):
                    raise ValueError(f"cannot change {field} on an existing return")

        # Validate the entire candidate before publishing either change.
        pending = self._returns | {record.return_id: record}
        candidate = self._dataset.model_dump()
        candidate["returns"] = tuple(pending.values())
        self._dataset = Dataset.model_validate(candidate)
        self._returns = pending
