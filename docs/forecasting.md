# Return Exposure Engine v1.0

P4 uses the validated [sales and return tables](data.md) through InventoryRepository.
Treat the reference date as the end of the observed day. Use existing sales only.
Costs, inventory levels and listing status do not determine return probabilities.

## Risk sets and evidence

A hazard is the probability of an event today conditional on no earlier event.
Count units, including every unit in a multi-unit record. Each unit contributes
one at-risk day from sale age zero through the request day, or through the earlier
of cutoff and eligibility deadline if no request is visible. A recent sale only
contributes its observed days. No requests can occur beyond that cohort's deadline.

For receipt delays start the clock at request day zero. A visible receipt counts
once regardless of resolution. Pending requests contribute days through cutoff
and no receipt event. These are right-censored observations. Ignore future sales,
requests and receipts and never use current disposition to reconstruct past status.

Choose the first sufficient pool separately for requests and receipts, trying
SKU, category, then dataset. Request fitting requires at least 100 sold units,
three cohorts and 500 at-risk unit-days. Receipt fitting requires ten received
units across a pool of requests from at least three cohorts. These heuristic
minimums reduce reliance on isolated observations. Dataset fallback or fewer
than ten events gives limited quality. Other supported pools are moderate.
Unsupported curves are null when needed. Expired eligibility and empty pending
queues give known zero flows. A SKU without sales has unknown eligibility.
An unknown component makes the corresponding portfolio projection unknown.

## Calculation

Request bands start at ages 0, 8 and 22 days. Receipt bands start at delays
0, 1, 4 and 8. In each selected pool let E count events and D count observed
unit-days. Use pooled rate p = (E + 0.5)/(D + 1). Within band b use
h(b) = (E_b + w p)/(D_b + w), with w = 100 request or 3 receipt unit-days.
These smoothing weights stabilize sparse bands and give positive risk even
with zero observed requests. An unobserved band inherits the pool rate.

For each open cohort let U be sold units less all requested units. Starting
tomorrow at sale age a, daily mass at offset j from tomorrow is
U × h(a+j) × product of (1−h(a+i)) over 0 ≤ i < j, through the inclusive
deadline. Full remaining probability P is one minus the survival product.
Constant bands permit evaluating long tails by exponentiation.

For a request waiting k completed days, start at delay k+1 tomorrow.
For future requests, convolve daily request mass with the delay distribution
starting at delay zero, allowing same-day receipt. Add existing pending arrivals
once. Receipt dates can exceed eligibility. Extrapolate the final positive
hazard indefinitely, assuming every request eventually arrives. Cancellations,
lost shipments, changing policies and future sales are outside this model.

Low/base/high multiply each cohort's P by 1−s, 1 and 1+s, capped at one,
then preserve its conditional timing distribution. Use
s = min(0.75, 1/sqrt(E+1) + penalty) with request-pool penalties 0.10 for
SKU, 0.25 for category and 0.40 for dataset. This widens sensitivities
for sparse or pooled evidence. Pending volume and delay assumptions stay fixed.
These are uncalibrated volume sensitivities. They omit receipt timing uncertainty.

## Reading the response

See [API routes](api.md). The dates array aligns with each daily, cumulative and
remaining array. Expected is the full future quantity. Remaining is expected
mass after each date, including the tail beyond the horizon. For requests this
is expected future unrequested exposure, distinct from the eligible unit ceiling.
Use cumulative[-1] for the horizon total. Keep floating-point units internally.
Residuals within 1e-14 of the full quantity on a relative basis are treated as
roundoff. Round for display only, typically two decimals.

## Synthetic validation

With the local server running, execute from the repository root:

```powershell
$py = '.\backend\.venv\Scripts\python.exe'
& $py scripts/generate_demo.py
& $py scripts/verify_forecast.py
& $py scripts/backtest.py
```

The HTTP check imports six CSVs and retrieves all seven example SKUs. The
offline backtest refits at 28, 21, 14 and 7 days before the reference date.
Each target counts events in the next seven days for sales known at cutoff.
Exclude SKUs without sales then and skip unavailable estimates per target.
The baseline uses dataset-wide events divided by at-risk unit-days at cutoff,
constant across ages, with the same deadlines and a geometric receipt delay.
For error = forecast minus observed, report mean absolute error, square root
of mean squared error and mean signed error. Each SKU-week has equal weight.

Default synthetic evaluation, 196 SKU-weeks per target:

| Target | Model | MAE | RMSE | Bias |
|---|---|---:|---:|---:|
| Requests | P4 | 1.759 | 2.654 | −0.633 |
| Requests | Baseline | 1.744 | 3.346 | −0.722 |
| Receipts | P4 | 0.846 | 1.196 | −0.233 |
| Receipts | Baseline | 1.000 | 1.869 | −0.503 |

Request MAE was slightly worse. The final week showed substantial underprediction.
The generator samples delays within the observable window and forces some
demonstration cases. Its single seasonal snapshot can distort event timing.
Repeated SKUs across weeks are dependent. This exercise cannot establish
accuracy for Amazon sellers or calibrate long-horizon risk.
