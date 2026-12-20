"""Private immutable S3 bundles of the six validated UTF-8 source texts."""
from base64 import b64encode
from hashlib import sha256
from typing import Protocol

from botocore.exceptions import BotoCoreError, ClientError

from app.repositories.registry import StorageUnavailable
from app.services.ingestion import FILES, MAX_BYTES


class SourceArchive(Protocol):
    def stage(self, scope: str, dataset_id: str, sources: dict[str, str]) -> str: ...


class S3Sources:
    def __init__(self, client, bucket: str):
        self.client = client
        self.bucket = bucket

    def stage(self, scope: str, dataset_id: str, sources: dict[str, str]) -> str:
        if not scope.strip() or set(sources) != FILES:
            raise ValueError("expected seller scope and six known CSV names")
        bodies = {name: sources[name].encode("utf-8") for name in sorted(FILES)}
        if sum(map(len, bodies.values())) > MAX_BYTES or not all(bodies.values()):
            raise ValueError("invalid CSV bundle size")
        seller = sha256(scope.encode()).hexdigest()
        dataset = sha256(dataset_id.encode()).hexdigest()
        hashes = {name: sha256(body).digest() for name, body in bodies.items()}
        revision = sha256(b"".join(hashes.values())).hexdigest()
        prefix = f"sellers/{seller}/{dataset}/{revision}/"
        try:
            for name, body in bodies.items():
                params = dict(Bucket=self.bucket, Key=prefix + name)
                checksum = b64encode(hashes[name]).decode("ascii")
                try:
                    self.client.put_object(**params, Body=body, ContentType="text/csv; charset=utf-8",
                                           ServerSideEncryption="AES256", IfNoneMatch="*",
                                           ChecksumSHA256=checksum)
                except ClientError as exc:
                    if exc.response["Error"]["Code"] not in ("412", "PreconditionFailed"):
                        raise
                    previous = self.client.head_object(**params, ChecksumMode="ENABLED")
                    if previous.get("ChecksumSHA256") != checksum:
                        raise StorageUnavailable() from exc
        except (ClientError, BotoCoreError) as exc:
            raise StorageUnavailable() from exc
        return prefix
