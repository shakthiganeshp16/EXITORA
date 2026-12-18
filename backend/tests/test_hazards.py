from datetime import date

import pytest

from app.models.inventory import Dataset
from app.repositories.inventory import MemoryInventory
from app.services.hazards import Fit, REQUEST, distribution


def test_cutoff_and_multiunit_censoring(data):
    data["returns"][0]["quantity"] = 2
    repo = MemoryInventory(Dataset(**data))
    before = Fit(repo, date(2026, 12, 19))
    assert before.evidence("A", REQUEST).unit_days == 38
    assert before.history["A"].requested.total() == 0
    fit = Fit(repo, date(2026, 12, 22))
    assert fit.history["A"].waiting == {2: 2}
    assert fit.evidence("A", REQUEST).unit_days == 40
    assert fit.evidence("A", REQUEST).source == "insufficient"
    assert not Fit(repo, repo.metadata.reference_date).history["A"].waiting
    with pytest.raises(ValueError):
        Fit(repo, date(2027, 1, 1))


def test_zero_events_and_pooling(data):
    data["returns"] = []
    for i in range(3):
        data["cohorts"].append(dict(data["cohorts"][0], cohort_id=str(i), units_sold=40))
    data["products"].extend([dict(data["products"][0], sku="B"),
                             dict(data["products"][0], sku="D", category="gift_sets")])
    fit = Fit(MemoryInventory(Dataset(**data)), date(2026, 12, 30))
    evidence = fit.evidence("A", REQUEST)
    assert evidence.source == "sku" and evidence.events == 0
    assert fit.evidence("B", REQUEST).source == "category"
    assert fit.evidence("D", REQUEST).source == "dataset"
    mass, total = distribution(REQUEST, evidence, 1, 45, 90)
    assert 0 < total < 1 and sum(mass) == pytest.approx(total)
    assert not mass[45:].any()
