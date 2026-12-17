import pytest

from app.repositories.registry import Conflict, Registry
from app.services.ingestion import ImportIssue, parse


def test_atomic_replay_and_conflict(files):
    registry = Registry()
    files["products.csv"] += files["products.csv"].splitlines(True)[1].replace(",A,", ",B,")
    entry, created = registry.publish(parse(files))
    assert created and entry.counts["products"] == 2
    header, a, b = files["products.csv"].splitlines()
    files["products.csv"] = "\r\n".join([header, b, a]).replace("4.20", "4.2")
    assert registry.publish(parse(files)) == (entry, False)
    files["products.csv"] = files["products.csv"].replace("Scarf", "Gloves")
    with pytest.raises(Conflict):
        registry.publish(parse(files))
    files["costs.csv"] = "bad"
    with pytest.raises(ImportIssue):
        registry.publish(parse(files))
    assert registry.entries() == [entry]
    assert registry.get("demo").product("A").name == "Scarf"


def test_isolated_datasets(files):
    registry = Registry()
    registry.publish(parse(files))
    other = {key: value.replace("demo", "other").replace("Scarf", "Hat")
             for key, value in files.items()}
    registry.publish(parse(other))
    assert registry.get("demo").product("A").name == "Scarf"
    assert registry.get("other").product("A").name == "Hat"
