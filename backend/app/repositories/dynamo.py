"""Immutable dataset revisions. Only a conditional manifest makes a revision visible."""
import re
from collections.abc import Iterator
from hashlib import sha256

from botocore.exceptions import BotoCoreError, ClientError
from pydantic import ValidationError

from app.repositories.sources import SourceArchive
from app.models.inventory import Dataset, DatasetMetadata
from app.repositories.inventory import MemoryInventory
from app.repositories.registry import COLLECTIONS, Conflict, Entry, StorageUnavailable, fingerprint

CHUNK = 240 * 1024


def token(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()


def conditional(exc: ClientError) -> bool:
    return exc.response["Error"]["Code"] == "ConditionalCheckFailedException"


class DynamoStore:
    """Use one Boto3 Table per request. No scan or shared seller state."""

    def __init__(self, table, seller: str, archive: SourceArchive | None = None):
        self.archive = archive
        if not seller.strip():
            raise ValueError("seller required")
        self.table = table
        self.scope = "seller#" + token(seller)

    def _key(self, dataset_id: str) -> dict:
        return {"pk": self.scope, "sk": "manifest#" + token(dataset_id)}

    def _manifest(self, dataset_id: str) -> dict | None:
        try:
            return self.table.get_item(Key=self._key(dataset_id), ConsistentRead=True).get("Item")
        except (ClientError, BotoCoreError) as exc:
            raise StorageUnavailable() from exc

    def _query(self, pk: str) -> Iterator[dict]:
        args = dict(KeyConditionExpression="pk = :p", ExpressionAttributeValues={":p": pk},
                    ConsistentRead=True)
        try:
            while True:
                page = self.table.query(**args)
                yield from page["Items"]
                if not page.get("LastEvaluatedKey"):
                    break
                args["ExclusiveStartKey"] = page["LastEvaluatedKey"]
        except (ClientError, BotoCoreError) as exc:
            raise StorageUnavailable() from exc

    def metadata(self) -> list[DatasetMetadata]:
        try:
            return sorted((DatasetMetadata.model_validate_json(m["metadata"])
                           for m in self._query(self.scope)), key=lambda m: m.dataset_id)
        except (KeyError, ValidationError) as exc:
            raise StorageUnavailable() from exc

    def entries(self) -> list[Entry]:
        return [self._load(meta.dataset_id) for meta in self.metadata()]

    def get(self, dataset_id: str) -> MemoryInventory:
        return self._load(dataset_id).repository

    def _partition(self, dataset_id: str, revision: str) -> str:
        return f"{self.scope}#data#{token(dataset_id)}#{revision}"

    def _load(self, dataset_id: str) -> Entry:
        manifest = self._manifest(dataset_id)
        if not manifest:
            raise KeyError(dataset_id)
        try:
            revision = manifest["revision"]
            rows = self._query(self._partition(dataset_id, revision))
            raw = b"".join(bytes(row["payload"]) for row in rows)
            if sha256(raw).hexdigest() != revision:
                raise StorageUnavailable()
            dataset = Dataset.model_validate_json(raw)
            if dataset.metadata.dataset_id != dataset_id or fingerprint(dataset) != manifest["digest"]:
                raise StorageUnavailable()
            return Entry(MemoryInventory(dataset), manifest["digest"],
                         {k: len(getattr(dataset, k)) for k in COLLECTIONS})
        except (ValidationError, KeyError, TypeError) as exc:
            raise StorageUnavailable() from exc

    def _stage(self, pk: str, raw: bytes) -> None:
        for offset in range(0, len(raw), CHUNK):
            part = raw[offset:offset + CHUNK]
            key = {"pk": pk, "sk": f"part#{offset:012d}"}
            try:
                self.table.put_item(Item={**key, "payload": part},
                                    ConditionExpression="attribute_not_exists(pk)")
            except ClientError as exc:
                if not conditional(exc):
                    raise
                old = self.table.get_item(Key=key, ConsistentRead=True).get("Item")
                if not old or bytes(old["payload"]) != part:
                    raise StorageUnavailable() from exc

    def publish(self, dataset: Dataset, *, sources: dict[str, str] | None = None) -> tuple[Entry, bool]:
        identifier = dataset.metadata.dataset_id
        digest = fingerprint(dataset)
        counts = {k: len(getattr(dataset, k)) for k in COLLECTIONS}
        entry = Entry(MemoryInventory(dataset), digest, counts)
        current = self._manifest(identifier)
        if current:
            if current["digest"] != digest:
                raise Conflict("dataset ID already has different content")
            return entry, False

        raw = dataset.model_dump_json().encode("utf-8")
        revision = sha256(raw).hexdigest()
        manifest = {**self._key(identifier), "digest": digest, "revision": revision,
                    "metadata": dataset.metadata.model_dump_json(), "counts": counts}
        try:
            if self.archive is not None:
                if sources is None:
                    raise StorageUnavailable()
                manifest["source_prefix"] = self.archive.stage(self.scope, identifier, sources)
            self._stage(self._partition(identifier, revision), raw)
            self._put_once({"pk": "monitor#sellers", "sk": self.scope})
            try:
                self.table.put_item(Item=manifest, ConditionExpression="attribute_not_exists(pk)")
                return entry, True
            except ClientError as exc:
                if not conditional(exc):
                    raise
                winner = self._manifest(identifier)
                if not winner:
                    raise StorageUnavailable() from exc
                if winner["digest"] != digest:
                    raise Conflict("dataset ID already has different content") from exc
                return entry, False
        except (ClientError, BotoCoreError) as exc:
            raise StorageUnavailable() from exc

    def reports(self, dataset_id: str) -> list[bytes]:
        pk = self.scope + "#monitor#" + token(dataset_id)
        results = []
        for item in self._query(pk):
            revision = item["revision"]
            data = b"".join(bytes(row["payload"]) for row in self._query(pk + "#" + revision))
            if sha256(data).hexdigest() != revision:
                raise StorageUnavailable()
            results.append(data)
        return results

    def _put_once(self, item: dict) -> None:
        try:
            self.table.put_item(Item=item, ConditionExpression="attribute_not_exists(pk)")
        except ClientError as exc:
            if not conditional(exc):
                raise

    def save_report(self, dataset_id: str, digest: str, payload: bytes) -> None:
        pk = self.scope + "#monitor#" + token(dataset_id)
        key = {"pk": pk, "sk": digest}
        try:
            if self.table.get_item(Key=key, ConsistentRead=True).get("Item"):
                return
            revision = sha256(payload).hexdigest()
            self._stage(pk + "#" + revision, payload)
            self._put_once({**key, "revision": revision})
        except (ClientError, BotoCoreError) as exc:
            raise StorageUnavailable() from exc

    @classmethod
    def subscriptions(cls, table) -> Iterator["DynamoStore"]:
        # Only the daily worker enumerates hashed seller scopes. No raw subjects.
        reader = cls(table, "worker")
        for record in reader._query("monitor#sellers"):
            scope = record["sk"]
            if not re.fullmatch(r"seller#[a-f0-9]{64}", scope):
                raise StorageUnavailable()
            store = cls(table, "worker")
            store.scope = scope
            yield store
