"""Parse the six v1 CSV strings. Names are keys, never paths."""
import csv
import re
from datetime import date
from decimal import Decimal
from io import StringIO

from pydantic import ValidationError

from app.models.inventory import (
    CostProfile, Dataset, DatasetMetadata, IntegrityError, InventorySnapshot,
    Product, Record, ReturnRecord, SalesCohort,
)

MAX_BYTES = 2 * 1024 * 1024
TABLES = {
    "metadata": DatasetMetadata, "products": Product, "cohorts": SalesCohort,
    "returns": ReturnRecord, "snapshots": InventorySnapshot, "costs": CostProfile,
}
FILES = {f"{table}.csv" for table in TABLES}
COUNTS = {"seed", "units_sold", "quantity", "sellable", "unsellable", "stranded",
          "reserved", "total"}
DATES = {"reference_date", "proposed_end", "sale_date", "deadline", "requested",
         "received", "snapshot_date"}
AMOUNTS = {"acquisition_cost", "volume_m3", "storage", "removal", "processing",
           "resale_new", "resale_used", "resale_damaged", "liquidation",
           "closure", "reactivation"}


class ImportIssue(ValueError):
    def __init__(self, file: str | None, row: int | None, field: str | None, message: str):
        self.detail = dict(file=file, row=row, field=field, message=message)
        super().__init__(message)


def convert(field: str, value: str) -> object:
    if not value:
        return None
    if field == "synthetic":
        if value not in ("true", "false"):
            raise ValueError("expected true or false")
        return value == "true"
    if field in COUNTS:
        if not re.fullmatch(r"[0-9]{1,18}", value):
            raise ValueError("expected a nonnegative integer of at most 18 digits")
        return int(value)
    if field in AMOUNTS:
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value) or len(value) > 64:
            raise ValueError("expected a nonnegative decimal")
        return Decimal(value)
    if field in DATES:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            try:
                return date.fromisoformat(value)
            except ValueError:
                pass
        raise ValueError("expected a valid YYYY-MM-DD date")
    if field in ("sku", "dataset_id") and (
        value.strip() in (".", "..") or "/" in value or "\\" in value
        or any(ord(c) < 32 for c in value)
    ):
        raise ValueError("expected a single URL path segment")
    return value


def check_quotes(file: str, line: int, raw: str, header: list[str]) -> None:
    # csv.reader(strict=True) still accepts a quote midway through an unquoted field.
    # Only inspect records containing quotes. Skip complete doubled-quote fields.
    start = 0
    for field in header:
        if raw.startswith('"', start):
            match = re.match(r'"(?:[^"]|"")*+"', raw[start:])
            if match is None:
                raise ImportIssue(file, line, field, "malformed quoted field")
            start += match.end() + 1
        else:
            end = raw.find(",", start)
            if '"' in raw[start:end if end >= 0 else None]:
                raise ImportIssue(file, line, field, "quote in unquoted field")
            start = end + 1


def rows(file: str, text: str, model: type[Record]):
    try:
        text.encode("utf-8")
    except UnicodeError:
        raise ImportIssue(file, None, None, "invalid UTF-8") from None
    if "\x00" in text:
        raise ImportIssue(file, None, None, "NUL character in CSV")
    text = text.removeprefix("\ufeff")
    stream = StringIO(text, newline="")
    reader = csv.reader(stream, strict=True)
    expected = list(dict.fromkeys(["dataset_id", "synthetic", *model.model_fields]))
    try:
        header = next(reader, [])
        if header != expected:
            message = "duplicate header" if len(set(header)) != len(header) else "expected columns"
            raise ImportIssue(file, 1, "header", f"{message}: {','.join(expected)}")
        start = stream.tell()
        for values in reader:
            if len(values) != len(header):
                raise ImportIssue(file, reader.line_num, None, f"expected {len(header)} fields")
            end = stream.tell()
            if '"' in text[start:end]:
                check_quotes(file, reader.line_num, text[start:end], header)
            start = end
            row = {}
            for field, value in zip(header, values, strict=True):
                try:
                    row[field] = convert(field, value)
                except ValueError as exc:
                    raise ImportIssue(file, reader.line_num, field, str(exc)) from None
            yield reader.line_num, row
    except csv.Error:
        raise ImportIssue(file, reader.line_num, None, "malformed CSV or oversized field") from None


def parse(files: dict[str, str]) -> Dataset:
    missing = FILES - files.keys()
    if missing:
        raise ImportIssue(sorted(missing)[0], None, None, "missing required file")
    if files.keys() != FILES:
        raise ImportIssue(None, None, None, "unexpected filename")

    sources = {}
    tables = {}
    for name, model in TABLES.items():
        file = name + ".csv"
        records = []
        for line, row in rows(file, files[file], model):
            if name != "metadata":
                for field in ("dataset_id", "synthetic"):
                    if row.pop(field) != getattr(tables["metadata"], field):
                        raise ImportIssue(file, line, field, "does not match metadata")
            elif records:
                raise ImportIssue(file, line, None, "expected one metadata record")
            if model is CostProfile:
                for optional in ("closure", "reactivation"):
                    if row[optional] is None:
                        del row[optional]  # Use the schema's zero default.
            try:
                record = model.model_validate(row)
            except ValidationError as exc:
                error = exc.errors(include_input=False)[0]
                field = next(iter(error["loc"]), None)
                if not field:
                    field = {"metadata": "seed", "snapshots": "total", "cohorts": "deadline",
                             "returns": "disposition" if "disposition" in error["msg"]
                             else "received"}.get(name)
                raise ImportIssue(file, line, field, error["msg"]) from None
            sources[id(record)] = (file, line)
            records.append(record)
        if not records and name in ("metadata", "products"):
            raise ImportIssue(file, 2, None, "expected a data row")
        tables[name] = records[0] if name == "metadata" else tuple(records)

    try:
        return Dataset.model_validate(tables)
    except ValidationError as exc:
        cause = exc.errors(include_input=False)[0].get("ctx", {}).get("error")
        if isinstance(cause, IntegrityError):
            raise ImportIssue(*sources[id(cause.row)], cause.field, str(cause)) from None
        raise ImportIssue(None, None, None, "invalid dataset") from None
