from copy import deepcopy
from decimal import Decimal

import pytest
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import ClientError

from app.models.inventory import Dataset
from app.repositories import dynamo
from app.repositories.dynamo import DynamoStore
from app.repositories.registry import Conflict, StorageUnavailable


class Table:
    """One item per query page with real Boto3 wire conversion."""
    def __init__(self):
        self.rows = {}
        self.fail_after = None

    def put_item(self, Item, ConditionExpression):
        assert ConditionExpression == "attribute_not_exists(pk)"
        key = Item["pk"], Item["sk"]
        if key in self.rows:
            raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "PutItem")
        if len(self.rows) == self.fail_after:
            raise ClientError({"Error": {"Code": "InternalServerError"}}, "PutItem")
        self.rows[key] = TypeDeserializer().deserialize(TypeSerializer().serialize(Item))

    def get_item(self, Key, ConsistentRead):
        assert ConsistentRead
        return {"Item": self.rows.get((Key["pk"], Key["sk"]))}

    def query(self, KeyConditionExpression, ExpressionAttributeValues, ConsistentRead,
              ExclusiveStartKey=None):
        assert ConsistentRead and KeyConditionExpression == "pk = :p"
        pk = ExpressionAttributeValues[":p"]
        after = ExclusiveStartKey["sk"] if ExclusiveStartKey else ""
        keys = sorted(k for p, k in self.rows if p == pk and k > after)
        if not keys:
            return {"Items": []}
        page = {"Items": [self.rows[pk, keys[0]]]}
        if len(keys) > 1:
            page["LastEvaluatedKey"] = {"pk": pk, "sk": keys[0]}
        return page


def test_paginated_publication_and_recovery(data, monkeypatch):
    monkeypatch.setattr(dynamo, "CHUNK", 100)
    table = Table()
    store = DynamoStore(table, "first")
    dataset = Dataset(**data)
    table.fail_after = 2
    with pytest.raises(StorageUnavailable):
        store.publish(dataset)
    assert not store.entries()
    with pytest.raises(KeyError):
        store.get("demo")
    table.fail_after = None
    assert store.publish(dataset)[1]
    assert not store.publish(dataset)[1]
    data["metadata"]["dataset_id"] = "aaa"
    store.publish(Dataset(**data))
    restored = DynamoStore(table, "first")
    assert [m.dataset_id for m in restored.metadata()] == ["aaa", "demo"]
    repo = restored.get("demo")
    assert repo.product("A").acquisition_cost == Decimal("4.20")
    assert repo.cohort("C").sale_date == dataset.cohorts[0].sale_date
    assert repo.returns("A") == dataset.returns
    del table.rows[next(iter(table.rows))]
    with pytest.raises(StorageUnavailable):
        restored.get("demo")


def test_tenants_and_conflict(data):
    table = Table()
    first, other = DynamoStore(table, "one"), DynamoStore(table, "two")
    first.publish(Dataset(**data))
    assert not other.metadata()
    with pytest.raises(KeyError):
        other.get("demo")
    data["products"][0]["name"] = "Another seller"
    with pytest.raises(Conflict):
        first.publish(Dataset(**data))
    other.publish(Dataset(**data))
    assert first.get("demo").product("A").name == "Scarf"
    assert other.get("demo").product("A").name == "Another seller"


def test_manifest_race(data, monkeypatch):
    table = Table()
    seller = DynamoStore(table, "seller")
    original = seller._stage
    competitor = deepcopy(data)
    competitor["products"][0]["name"] = "winner"

    def race(pk, raw):
        original(pk, raw)
        DynamoStore(table, "seller").publish(Dataset(**competitor))

    monkeypatch.setattr(seller, "_stage", race)
    with pytest.raises(Conflict):
        seller.publish(Dataset(**data))
    assert seller.get("demo").product("A").name == "winner"
