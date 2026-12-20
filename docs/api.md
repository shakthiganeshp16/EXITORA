# Inventory Intelligence API v1

Run one local Uvicorn process on 127.0.0.1:8000 as described in the README.
Use synthetic files only. Dataset IDs separate records, but anyone reaching this
process can read all datasets. Never expose it publicly. Restarts erase local imports.
Production memory mode disables business routes. See [AWS deployment](aws.md)
for authenticated storage and the gateway trust boundary.

## Import and verify

From the repository root, with the API running in another terminal:

```powershell
$python = '.\backend\.venv\Scripts\python.exe'
& $python scripts/generate_demo.py --seed 2026 --reference-date 2027-01-05
& $python scripts/verify_demo.py
$base = 'http://127.0.0.1:8000/api/v1/datasets'
$id = 'synthetic-v1-2026-2027-01-05'
Invoke-RestMethod "$base/$id/summary" | ConvertTo-Json -Depth 6
Invoke-RestMethod "$base/$id/products?search=scarf&page=1&page_size=5"
Invoke-RestMethod "$base/$id/products/SYN-006"
```

The verifier posts all six files, checks the summary against a separate CSV
calculation and retrieves seven example SKUs. Run it again to check replay.

POST /api/v1/datasets/import accepts a flat application/json object with exactly
six keys. Each value is the entire CSV text including its header. No paths,
multipart uploads or compression. Follow the [v1 columns and units](data.md).
For example, this Python snippet sends the generated files directly:

```python
import json
from pathlib import Path
from urllib.request import Request, urlopen

folder = Path("datasets/synthetic-v1-2026-2027-01-05")
names = ("metadata", "products", "cohorts", "returns", "snapshots", "costs")
files = {f"{n}.csv": (folder / f"{n}.csv").read_text(encoding="utf-8") for n in names}
request = Request("http://127.0.0.1:8000/api/v1/datasets/import",
                  data=json.dumps(files).encode(), headers={"Content-Type": "application/json"})
with urlopen(request, timeout=15) as response:
    print(response.status, json.load(response))
```

Limit is 2 MiB (2,097,152 bytes) of UTF-8 JSON including escaping. CSV fields
use Python's default 131,072 character limit. Use lowercase true/false, unsigned
integer counts up to 18 digits, plain decimal text and YYYY-MM-DD dates.
Dataset IDs and SKUs must fit one URL segment. Percent-encode them when querying.
Row ordering, CSV quoting, line endings and equivalent decimal spellings do not
affect the SHA-256 fingerprint of the normalized records. All validation precedes
publication. A conflicting ID requires a new ID across all six files.

## Routes

Paths below are relative to /api/v1/datasets. See /docs for interactive schemas.

| Method and suffix | Success response |
|---|---|
| POST /import | 201 created or 200 unchanged with status, metadata and counts of the five entity tables |
| GET (base path) | 200 array of dataset metadata sorted by ID |
| GET /{dataset_id}/summary | 200 metadata and metrics |
| GET /{dataset_id}/products | 200 items, total matching before paging, page, page_size |
| GET /{dataset_id}/products/{sku} | 200 product, latest_snapshot, costs, cohorts, returns and metrics |

Products sort by SKU. Combine case-insensitive substring search on SKU or name
via search, exact category and listing_status, page (default 1) and page_size
(default 25, range 1–100). GET /health remains independent of inventory.

## Interpreting metrics

- Each unique SKU represents one listing. Count active, paused and closed products.
- Sum cohort units sold. Sum return quantities once per current return ID across
  requested (awaiting receipt), received (awaiting resolution) and resolved.
  A header-only returns file means no recorded requests for the supplied sales.
- Observed request rate is requested units across all states divided by units sold,
  a fraction rather than a percentage. Open cohorts are included. This is descriptive.
- Eligible units sum units sold minus all previously requested quantities within
  each cohort whose deadline is on or after the dataset reference date.
- Sum only the latest snapshot per SKU. Stranded acquisition value sums stranded
  units times unit acquisition cost. This is inventory value, not realized loss.
- Storage groups total tracked units times per-unit storage charge by day or month.
  No conversion between periods or currencies. Decimal results use JSON strings.
- Missing sales invalidate sales, request and eligibility totals. Missing stock
  invalidates stock totals and stranded value. Missing costs, missing stock or
  untracked reserved units invalidate full storage totals. Affected metrics are
  null. Indicators list affected SKUs. A single cohort is flagged as limited
  history without withholding observed counts or making a statistical forecast.

## Errors

Malformed JSON or duplicate object keys return 400, missing dataset or SKU 404,
conflicting content 409, oversized body 413, unsupported media 415 and invalid
input 422. Import errors report the first failure under detail. CSV errors use
the physical ending line (header is 1). Unavailable locations are null.
Query parameter validation uses FastAPI's detail array.

```json
{"detail":{"file":"returns.csv","row":2,"field":"cohort_id","message":"unknown cohort"}}
```

## Local forecasts

GET /api/v1/datasets/{dataset_id}/forecast returns portfolio totals.
GET /api/v1/datasets/{dataset_id}/products/{sku}/forecast adds cohort-level
request curves for one SKU. Both accept horizon in calendar days, default 90,
range 1–180. Unknown IDs return 404 and invalid horizons return 422.
Use the same process and dataset ID as the import above.

```powershell
Invoke-RestMethod "$base/$id/forecast?horizon=30" | ConvertTo-Json -Depth 10
Invoke-RestMethod "$base/$id/products/SYN-003/forecast" | ConvertTo-Json -Depth 10
```

The Forecast response includes dataset_id, sku (null for portfolio), reference_date,
method, version, horizon, dates, evidence by SKU, status, missing_sales,
observed_requested, eligible, pending, pending_receipts, scenarios, cohorts and
assumptions. Each low/base/high scenario includes requests, new_receipts and
total_receipts. Each available curve has expected, daily, cumulative, remaining
and tail in fractional units. Null means insufficient evidence. Inspect evidence
for pool source, quality, cohort count, units, events, unit-days and band hazards.
See [forecasting](forecasting.md) for equations and synthetic validation.

## Exit optimization

After importing the synthetic demo, call GET /api/v1/datasets/{dataset_id}/optimization
or GET /api/v1/datasets/{dataset_id}/products/{sku}/optimization locally.

```powershell
Invoke-RestMethod "$base/$id/optimization" | Select-Object -ExpandProperty totals
Invoke-RestMethod "$base/$id/products/SYN-001/optimization?horizon=90" | ConvertTo-Json -Depth 10
```

Both routes accept horizon (1–180 days, default 90). Optional nonnegative decimal
inputs extra_holding (additional cost per held unit per day) and disposal
(all-in disposal per unit) apply uniformly in the dataset currency. The v1 files
supply neither rate. Omission excludes the extra charge or the disposal route,
returns null for the missing cost and flags the limitation. No invented rates.

Evaluate each end of day from the reference date through the horizon, inclusive.
Immediate is day zero and delayed is the final day. Proposed seasonal end is
context, not a hard constraint. Maximize base net recovery per active SKU,
breaking ties toward earlier dates. Compare the same decision in all three P4
scenarios and report each scenario's own best date. Totals cover recommended
SKUs only. Closed listings show remaining exposure without another closure fee.
Paused listings, incomplete inputs and unsupported forecasts are excluded.

### Conditional economics

- The latest non-stranded stock stays constant through exit. Charge storage
  per held unit, prorating monthly rates by each calendar month's length.
  Holding includes storage plus any specified extra. The terminal value of
  this stock is excluded as common to all dates. No future sales are forecast.
- Split pending and new physical receipts separately using P4 remaining curves.
  Later arrivals include the forecast tail. Only future arrivals incur processing.
  Previously received units are represented by the snapshot alone.
- Assume immediate recovery for arrivals through exit at the profile's resale
  values weighted by known received condition quantities. Use the first pool
  with ten known units across SKU, category, then dataset. Flag fallback.
  This heuristic does not model demand, sell-through time or price changes.
- Assume existing stranded stock is handled now and post-exit receipts when
  they arrive. Choose the higher net of liquidation less removal or negative
  supplied disposal cost, with ties going to liquidation. Never charge both.
  Show acquisition exposure separately for existing and potential new stranded
  units. No inventory write-off is assumed.
- Net recovery equals resale plus liquidation less holding, processing, closure,
  removal and disposal. Cash saving is immediate cash cost less recommended
  cash cost and can be negative despite positive net gain. Decimal amounts
  are strings. Keep precision until presentation. Results are conditional
  comparisons, not guaranteed savings or estimates of total seller profit.

## What-if Simulator

Local POST routes under /api/v1/datasets/{dataset_id} are /simulate and
/products/{sku}/simulate. Example synthetic sensitivity inputs:

```json
{"exit_date":"2027-01-19","horizon":90,"changes":{"exposure_multiplier":1.25,"extra_holding":"0.05","recovery_rate":"0.80","liquidation":"2.00"}}
```

Choose a date from the reference day through the horizon (1–180 days, default
90). It compares a fixed date without constraining the optimized date. Omit
changes for unchanged economics. Use decimal strings for financial inputs.
Storage overrides storage per unit in the existing period (key storage).
Extra holding is per unit per day. Liquidation is per unit. Recovery rate
retains 0–1 of P5 condition-weighted resale. Exposure scales only future
request probability (0–10 multiplier capped at 100% probability per cohort).
Known pending units retain their original receipt timing.

All values are conditional estimates. The synthetic flag identifies generated
data. Compare each low/base/high strategy to the original P5 recommendation
under the corresponding exposure scenario and same horizon. Positive expense
changes mean increased spending. Late units indicate potential post-exit exposure.
Impacts change one input at a time, so shifts need not add up. Portfolio inputs
apply uniformly. Excluded SKUs do not enter totals. No changes are persisted.

## Integrated dashboards

Under /api/v1/datasets/{dataset_id}, GET /dashboard or /products/{sku}/dashboard
after the six-file import. GET accepts the optimization query parameters. POST to
either path with the simulation JSON above to compare a hypothetical decision
against the original profile over the same horizon. Private AWS routes require authenticated gateway claims.

Both views return metadata (including synthetic and reference_date), estimate_label,
inventory, forecast, optimization and simulation (null for GET). Portfolio totals
include only supported decisions. Check excluded and included counts before comparing
scenarios. Portfolio listings include recommendation dates, warnings and baseline
gains. SKU responses include the product and complete breakdowns. Monetary values
are decimal strings in the inventory currency. Inventory observations remain distinct
from estimates. Errors include code and the existing detail object or validation list.

Run scripts/verify_backend.py with the backend interpreter against the loopback
server after generating the demo. It compares seven products and the portfolio
against standalone calls. The backend suite also sends these requests through the
existing Mangum handler using API Gateway HTTP API v2 events in one process.

See the [web guide](web.md) for the read-only demo, inventory and recovery curve routes.

### P8 storage boundaries

STORAGE_BACKEND defaults to memory. In production, aws mode requires TABLE_NAME,
BUCKET_NAME, JWT_ISSUER, JWT_CLIENT and exact HTTPS CORS_ORIGINS. A verified
Cognito access token's sub scopes each request. Headers cannot select a seller.

The AWS adapter stages six validated CSVs in encrypted private S3 storage
(30-day expiration) and immutable normalized chunks in DynamoDB. A conditional
manifest makes a complete revision visible. Same-content retries are safe.
Conflicting imports return 409 and storage failures return 503. Consistent
paginated queries load one dataset for analysis. Normalized records outlive
source files. Abandoned chunks remain invisible but consume storage until
reconciled or the table is deleted. Never expire a committed revision.

## Risk monitor

GET /api/v1/datasets/{dataset_id}/monitor reads saved reports in the current
seller's namespace. POST to the same path recalculates and returns history.
The web client sends an empty JSON object. No seller or financial override is
accepted from the body. A first check flags stranded, pending and review
conditions. The daily EventBridge worker uses the same refresh service.

The baseline is the closest strictly earlier import for that seller with the
same synthetic flag and seed and at least one matching SKU, currency, season
and ASIN. Dataset ID breaks date ties in descending order. Only matching
products are compared. New observations require a new dataset ID and later
reference date. Neither today's date nor simulated inputs advance evidence.

Each report includes current signals and at most one alert per affected SKU.
Changes cover pending and stranded units, base physical arrivals, holding cost
at the recommended date, storage rate and period, risk, decision status and
exit date. Arrivals and holding are compared at two decimal places. Missing
values remain null. The monitor reuses the optimizer's own base forecast.

The deduplication digest excludes the check timestamp. Only distinct reports
are published per dataset. The stored timestamp denotes first publication of
that result. Select an older dataset to inspect its history. In memory this
history lasts until restart. DynamoDB stages report chunks and publishes a
conditional pointer after staging. Incomplete chunks are invisible. The daily
worker enumerates hashed seller subscriptions recorded at import, then reads
only committed datasets. Failed runs can retry without duplicate alerts.
The single worker has a five-minute budget. Verify completion time before
increasing the number of datasets.

## Anonymous demonstration

In configured AWS mode, GET /demo/datasets lists exactly one generated dataset.
Use its ID for summary, inventory, dashboard, monitor and product forecast,
optimization and curve reads under this prefix. GET /demo/datasets/demo/preview
serves the landing chart. The only public POST is
`/demo/datasets/{dataset_id}/products/{sku}/simulate`. It returns a calculation
without saving inputs. The baseline monitor report is calculated in process
and can receive a new computation timestamp after a cold start. No seller
resolver, private registry or storage adapter runs for demo requests.
