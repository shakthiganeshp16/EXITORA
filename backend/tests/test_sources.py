import pytest
from botocore.exceptions import ClientError

from app.repositories.dynamo import DynamoStore
from app.repositories.registry import StorageUnavailable
from app.repositories.sources import S3Sources
from app.services.ingestion import MAX_BYTES, parse
from tests.test_dynamo import Table


class Bucket:
    def __init__(self):
        self.saved = {}
        self.fail = False

    def put_object(self, **params):
        assert params["ServerSideEncryption"] == "AES256" and params["IfNoneMatch"] == "*"
        key = params["Key"]
        if key in self.saved:
            raise ClientError({"Error": {"Code": "PreconditionFailed"}}, "PutObject")
        if self.fail and len(self.saved) == 2:
            raise ClientError({"Error": {"Code": "SlowDown"}}, "PutObject")
        self.saved[key] = params

    def head_object(self, **params):
        return self.saved[params["Key"]]


def test_partial_bundle_and_retry(files):
    table, client = Table(), Bucket()
    archive = S3Sources(client, "private")
    store = DynamoStore(table, "seller", archive)
    client.fail = True
    dataset = parse(files)
    with pytest.raises(StorageUnavailable):
        store.publish(dataset, sources=files)
    assert store.metadata() == [] and len(client.saved) == 2
    client.fail = False
    assert store.publish(dataset, sources=files)[1]
    assert not store.publish(dataset, sources=files)[1]
    prefix = store._manifest("demo")["source_prefix"]
    assert len(client.saved) == 6
    for name, value in files.items():
        assert client.saved[prefix + name]["Body"] == value.encode()
    assert archive.stage("other", "demo", files) != prefix


def test_unsafe_keys_and_size(files):
    client = Bucket()
    archive = S3Sources(client, "private")
    for invalid in (files | {"../x": "unsafe"}, files | {"metadata.csv": "x" * MAX_BYTES}):
        with pytest.raises(ValueError):
            archive.stage("scope", "demo", invalid)
    assert not client.saved
    prefix = archive.stage("../scope", "../../demo", files)
    assert ".." not in prefix and prefix.startswith("sellers/")
    next(iter(client.saved.values()))["ChecksumSHA256"] = "wrong"
    with pytest.raises(StorageUnavailable):
        archive.stage("../scope", "../../demo", files)
