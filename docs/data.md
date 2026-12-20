# Seasonal dataset v1.0

P2 defines immutable records in [inventory.py](../backend/app/models/inventory.py).
One dataset represents one seller, reference date and currency. Products own cohorts,
costs and dated snapshots. Each return belongs to exactly one cohort of the same SKU.
The [P3 API](api.md) imports these records locally and reports descriptive metrics.

## Recreate the fictional demo

After the README's backend setup, run from the repository root using Python 3.12.

```powershell
.\backend\.venv\Scripts\python scripts/generate_demo.py --seed 2026 --reference-date 2027-01-05
```

Both flags default to the values shown. On Linux use backend/.venv/bin/python.
The command writes six UTF-8 CSVs under datasets/synthetic-v1-2026-2027-01-05/.
Repeating the command replaces those files. Changing the nonnegative integer seed
or date creates a separate directory. Keep datasets local. All policies, dates,
prices, outcomes and sale patterns are illustrative, unrelated to actual seller
records or Amazon policy. The date represents a simulated post-holiday cutoff.

## CSV contract

Comma delimiter, double-quote escaping, LF line endings, header first. Every file
starts with `dataset_id,synthetic` followed by the columns below in order.
Dataset ID must match metadata and synthetic is lowercase true for every demo row.
Use empty cells only for optional values. Convert booleans and integer counts
explicitly before validation. Keep identifiers as text and decimal fields as base-10
strings, never binary floats. Use YYYY-MM-DD calendar dates without timestamps.

| File | Remaining columns |
|---|---|
| metadata.csv | seed,reference_date,schema_version |
| products.csv | sku,asin,name,category,season,currency,acquisition_cost,volume_m3,listing_status,proposed_end |
| cohorts.csv | cohort_id,sku,sale_date,units_sold,deadline,policy_id |
| returns.csv | return_id,sku,cohort_id,quantity,requested,received,status,condition,disposition |
| snapshots.csv | sku,snapshot_date,sellable,unsellable,stranded,reserved,total |
| costs.csv | sku,currency,storage,storage_period,removal,processing,resale_new,resale_used,resale_damaged,liquidation,closure,reactivation |

- **Metadata** has a single row. Seed is required for synthetic data. Schema version
  is the string 1.0. Reference date limits sales, requests, receipts and stock observations.
- **Products** use unique nonblank SKU, optional 10-character uppercase alphanumeric
  ASIN, display name, season label and proposed listing end date. Listing status is
  active, closed or paused. Category is christmas_decorations, winter_apparel,
  gift_sets, new_year_party_supplies or seasonal_home_accessories. Acquisition cost
  is per unit. Volume is positive cubic metres per unit.
- **Cohorts** use a unique cohort_id, positive units_sold and a policy identifier.
  The sale date and deadline are inclusive. Each cohort supplies its own deadline.
- **Returns** use a unique return_id and positive quantity. A request must fall
  inside its cohort window. Receipt may follow the deadline but never precede request.
  Store one current row per ID. Requested has no receipt, received requires one,
  resolved requires receipt and disposition (restock, liquidate or remove).
  Optional condition is new, used or damaged. All three states together cannot
  exceed units sold. Never add a second row to record a state change.
- **Snapshots** are unique by SKU and date. Total equals the sum of nonnegative
  disjoint sellable, unsellable, stranded and reserved units. Blank reserved means
  untracked and contributes nothing to tracked total. Normalize overlapping source
  buckets before use. Stock is an independent observation, not a sales ledger.
- **Costs** allow one profile per SKU. Storage is per unit per day or month,
  removal per removed unit and processing per returned unit. Resale fields give
  recoverable amounts by condition. Liquidation is an alternative per-unit recovery.
  Closure and reactivation are flat listing charges defaulting to zero. All amounts
  are nonnegative Decimal values with up to 18 digits and six fractional places.
  Supported currencies are USD, INR, EUR, GBP, CAD and AUD. No conversion or
  mixed-currency totals. Gross inventory value at risk is not a realized loss.

## Demo scenarios

| SKU | Inspect |
|---|---|
| SYN-001 | Large recent cohorts with 60-day eligibility and frequent requests |
| SYN-002 | Low observed exposure with no requests, without implying zero future risk |
| SYN-003 | Several requests awaiting receipt at the cutoff |
| SYN-004 | Bulky stock at USD 0.65 per unit per day |
| SYN-005 | New-condition resale assumption of 1.8 times acquisition cost |
| SYN-006 | Closed listing with 26 stranded units |
| SYN-007 | Only two units sold in one cohort, insufficient history |

The generator uses fictional 21- and 60-day windows, one unit per return record
and one stock observation per SKU. Models also support multi-unit returns and
multiple snapshot dates. No cancelled, partially resolved or reopened states in v1.

## Storage and query plan

[InventoryRepository](../backend/app/repositories/inventory.py) scopes reads and
return updates to one dataset. MemoryInventory uses sorted reads, raises KeyError
for unknown keys and returns None for an absent cost profile on a known product.
Initial imports can contain any valid current state. Subsequent writes start at
requested and progress through received to resolved. Exact retries are no-ops.
The local adapter revalidates the entire candidate before replacement. It is
single-process test storage without concurrent write guarantees.

Original logical proposal. The [deployed adapter](../backend/app/repositories/dynamo.py) uses hashed seller partitions, immutable chunks and conditional manifests instead of the per-row keys below. Derive seller identity from trusted
authentication, authorize dataset membership and encode every variable key segment
with delimiter-safe base64url except fixed ISO dates. Let D stand for
`SELLER#<seller>#DATASET#<dataset>` and S for `D#SKU#<sku>` with D expanded.

| PK | SK | Access |
|---|---|---|
| D | META | Get provenance, version and cutoff |
| D | PRODUCT#<sku> | Get product or prefix-query catalog |
| S | COST | Get per-SKU cost assumptions |
| S | STOCK#<date> | Query range or descending limit one for latest snapshot |
| S | SALE#<date>#<cohort> | Range-query sale cohorts by SKU and date |
| S | RETURN#<cohort>#<return> | Prefix-query all SKU returns or one cohort |
| D | COHORT#<cohort> | Resolve unique ID to SKU and sale key |
| D | RID#<return> | Resolve unique ID to SKU and current return key |

Paginate queries. Join product, costs, latest stock, cohorts and current returns by
SKU. Use cohort deadlines for exposure analysis. Use direct ID lookups instead of
table scans. Persist dates as ISO strings, quantities and Decimal as DynamoDB
numbers through Boto3. Restore integer counts exactly. Preserve null versus zero.

Conditionally create identity mappings and base rows in one transaction. For new
requests include a conditional cohort increment bounded by units sold. For later
states compare the stored version and expected state and replace the same item
without incrementing the cohort counter. Treat identical retries as success and
reject conflicting ID reuse. For batch loads validate first, stage by dataset ID
and publish only a complete manifest. Scope every key, cache and authorization
check to seller and dataset. Revisit hot partitions before scaling beyond demos.
