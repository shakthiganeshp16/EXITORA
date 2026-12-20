"""Process-local publication of fully validated imports."""
import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from app.models.inventory import Dataset, DatasetMetadata, Record
from app.repositories.inventory import InventoryRepository, MemoryInventory

COLLECTIONS = ("products", "cohorts", "returns", "snapshots", "costs")


def canonical(record: Record) -> str:
    fields = record.model_dump(mode="json")
    for key, value in record.model_dump().items():
        if isinstance(value, Decimal):
            fields[key] = format(value.normalize(), "f")
    return json.dumps(fields, sort_keys=True, separators=(",", ":"))


def fingerprint(dataset: Dataset) -> str:
    content = {name: sorted(map(canonical, getattr(dataset, name))) for name in COLLECTIONS}
    content["metadata"] = [canonical(dataset.metadata)]
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


class Conflict(ValueError):
    pass


@dataclass(frozen=True)
class Entry:
    repository: InventoryRepository
    digest: str
    counts: dict[str, int]


class DatasetStore(Protocol):
    """Bound to one trusted seller scope by the application."""
    def reports(self, dataset_id: str) -> list[bytes]: ...
    def save_report(self, dataset_id: str, digest: str, payload: bytes) -> None: ...
    def metadata(self) -> list[DatasetMetadata]: ...
    def entries(self) -> list[Entry]: ...
    def get(self, dataset_id: str) -> InventoryRepository: ...
    def publish(self, dataset: Dataset, *, sources: dict[str, str] | None = None) -> tuple[Entry, bool]: ...


class DatasetArchive(Protocol):
    """Immutable normalized snapshots addressed by dataset ID and content hash."""
    def put_if_absent(self, dataset_id: str, digest: str, payload: bytes) -> None: ...
    def read(self, dataset_id: str, digest: str) -> bytes: ...


class StorageUnavailable(RuntimeError):
    """Adapters translate provider failures without exposing credentials or keys."""


class Registry:
    def __init__(self, archive: DatasetArchive | None = None) -> None:
        self.archive = archive
        self._entries: dict[str, Entry] = {}
        self._reports: dict[str, dict[str, bytes]] = {}

    def reports(self, dataset_id: str) -> list[bytes]:
        return list(self._reports.get(dataset_id, {}).values())

    def save_report(self, dataset_id: str, digest: str, payload: bytes) -> None:
        self._reports.setdefault(dataset_id, {}).setdefault(digest, payload)

    def metadata(self) -> list[DatasetMetadata]:
        return [entry.repository.metadata for entry in self.entries()]

    def entries(self) -> list[Entry]:
        return [self._entries[key] for key in sorted(self._entries)]

    def get(self, dataset_id: str) -> InventoryRepository:
        return self._entries[dataset_id].repository

    def publish(self, dataset: Dataset, *, sources: dict[str, str] | None = None) -> tuple[Entry, bool]:
        identifier = dataset.metadata.dataset_id
        candidate = Entry(MemoryInventory(dataset), fingerprint(dataset),
                          {name: len(getattr(dataset, name)) for name in COLLECTIONS})
        if self.archive is not None and identifier not in self._entries:
            self.archive.put_if_absent(identifier, candidate.digest,
                                       dataset.model_dump_json().encode("utf-8"))
        current = self._entries.setdefault(identifier, candidate)
        if current.digest != candidate.digest:
            raise Conflict("dataset ID already has different content")
        return current, current is candidate
