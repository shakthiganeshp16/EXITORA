import pytest

from app.services.ingestion import ImportIssue, parse


def test_quoted_fields_and_blanks(files):
    files["products.csv"] = files["products.csv"].replace("Scarf", '"Scarf, ""blue"""')
    product = parse(files).products[0]
    assert product.name == 'Scarf, "blue"' and product.asin is None


@pytest.mark.parametrize("table,old,new,field", [
    ("metadata", "true", "1", "synthetic"),
    ("products", "category", "sku", "header"),
    ("products", "sku", "other", "header"),
    ("products", "4.20", "NaN", "acquisition_cost"),
    ("returns", "2026-12-29", "2026-02-29", "received"),
    ("returns", ",C,", ",other,", "cohort_id"),
    ("cohorts", ",2,", ",2.5,", "units_sold"),
    ("costs", "demo,", "other,", "dataset_id"),
    ("snapshots", "true", "false", "synthetic"),
    ("snapshots", ",A,", ",Z,", "sku"),
    ("products", "Scarf", '"Scarf', None),
    ("products", "Scarf", 'Sc"arf', "name"),
    ("products", "Scarf", "Scarf,extra", None),
])
def test_location(files, table, old, new, field):
    file = table + ".csv"
    files[file] = files[file].replace(old, new)
    with pytest.raises(ImportIssue) as error:
        parse(files)
    detail = error.value.detail
    assert detail["file"] == file and detail["field"] == field
    assert detail["row"] == (1 if field == "header" else 2)


def test_duplicate_and_filename(files):
    files["returns.csv"] += files["returns.csv"].splitlines(keepends=True)[1]
    with pytest.raises(ImportIssue, match="duplicate") as error:
        parse(files)
    assert error.value.detail["row"] == 3
    with pytest.raises(ImportIssue, match="unexpected"):
        parse(files | {"../x": ""})
    del files["costs.csv"]
    with pytest.raises(ImportIssue, match="missing"):
        parse(files)


def test_multiline_and_optional_costs(files):
    files["products.csv"] = files["products.csv"].replace("Scarf", '"Wool,\r\nScarf"')
    files["costs.csv"] = files["costs.csv"].rstrip().rsplit(",", 2)[0] + ",,"
    dataset = parse(files)
    assert dataset.products[0].name == "Wool,\r\nScarf"
    assert dataset.costs[0].closure == dataset.costs[0].reactivation == 0
