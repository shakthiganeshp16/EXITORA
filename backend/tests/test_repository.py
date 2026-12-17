import pytest

from app.models.inventory import Dataset, ReturnRecord
from app.repositories.inventory import InventoryRepository, MemoryInventory


def test_read_contract(data):
    repo: InventoryRepository = MemoryInventory(Dataset(**data))
    assert repo.metadata.synthetic
    assert repo.products() == (repo.product("A"),)
    assert repo.cost("A").processing == 2
    assert repo.snapshots("A")[0].total == 3
    assert repo.cohorts("A") == (repo.cohort("C"),)
    assert repo.returns("A", "C") == repo.returns("A")
    with pytest.raises(KeyError):
        repo.snapshots("missing")


def test_atomic_lifecycle(data):
    original = Dataset(**data)
    repo = MemoryInventory(original)
    row = dict(data["returns"][0], return_id="P")
    pending = ReturnRecord(**dict(row, status="requested", received=None))
    received = ReturnRecord(**row)
    resolved = ReturnRecord(**dict(row, status="resolved", disposition="restock"))
    with pytest.raises(ValueError, match="start"):
        repo.save_return(received)
    repo.save_return(pending)
    repo.save_return(pending)
    with pytest.raises(ValueError, match="expected"):
        repo.save_return(resolved)
    with pytest.raises(ValueError, match="quantity"):
        repo.save_return(ReturnRecord(**dict(row, quantity=2)))
    with pytest.raises(ValueError, match="exceed"):
        repo.save_return(ReturnRecord(**dict(pending.model_dump(), return_id="extra")))
    assert repo.returns("A")[0] == pending
    repo.save_return(received)
    repo.save_return(resolved)
    with pytest.raises(ValueError, match="expected"):
        repo.save_return(received)
    assert repo.returns("A") == (resolved, original.returns[0])
    assert MemoryInventory(original).returns("A") == original.returns
