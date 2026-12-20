# EXITORA web workspace

Start FastAPI and Vite using the [README](../README.md). Open
[Data Management](http://127.0.0.1:5173/#data), select **Load synthetic demo**
and **Open dashboard**. Local memory is shared, ephemeral and intended for
synthetic data only. The winter demo has 50 products, including seven reference
cases. Reimporting an identical bundle is safe.

| Hash | Primary task |
| --- | --- |
| #home | Inspect the synthetic optimizer preview, architecture and API status. |
| #overview | Read exposure and recovery totals and open a recommended SKU. |
| #inventory | Search, filter, sort and page through stock. Select a product name for details. |
| #returns | Compare additional requests with expected physical receipts by scenario. |
| #optimizer | Inspect the base net recovery curve and compare exit strategies. |
| #simulator | Set an exit date and overrides, run all three scenarios and reset. |
| #monitoring | Refresh risk, inspect saved alerts and open affected products. |
| #data | Select or drop all six files. Expand filenames for exact headers. |

Hash parameters carry the dataset and SKU through browser history. Use
non-sensitive identifiers. The responsive shell shares typed controls and
tables. Wide tables scroll inside a focusable region. Inter is bundled locally.
The eight Stitch HTML references stay in the ignored design-reference folder.

## Data and interpretation

The [client](../frontend/src/api.ts) reads VITE_API_URL and uses bounded,
cancelable requests. Health is public. The hosted demo starts anonymously. The seller workspace uses a Cognito
access-token provider over HTTPS. Session tokens stay in memory. Reloading
returns to the demo. Sign in again for private data. Only temporary PKCE request state uses session storage. Never store tokens in
Vite variables, URLs or browser storage. The API's verified seller scope remains
authoritative. A 401 or 403 is an access error, with no anonymous fallback.

Public requests use /demo/datasets and cache synthetic reads in the current page.
CSV controls and risk refresh require seller sign-in in the hosted app.
Local and private requests use /api/v1/datasets. GET /demo/preview computes a fixed
synthetic example without publishing data. GET /demo/files exports the same
generator used by scripts/generate_demo.py. Both it and user-selected files
feed POST /import through the [normal validator](api.md).
GET /{dataset_id}/inventory returns products with existing descriptive metrics
and cost profiles in one call. GET /{dataset_id}/products/{sku}/curve projects
the optimizer's base path into date and net recovery pairs. The dashboard,
forecast, optimization and simulation calls use the original engine endpoints.

Signal counts use the first applicable category per SKU, in order of stranded
units, pending requests, data limitations, then no open signal. These are
snapshot categories. The [risk monitor](api.md#risk-monitor) also identifies
expected arrivals without pending requests and records changes. Monetary totals are rounded for display. Unit rates retain up
to six decimals. A dash denotes unavailable values. Net gain compares strategies,
and exposure represents acquisition value at risk. Neither measures actual loss.

## Local browser regression

Use a disposable, empty default API instance, or one containing only the default
demo. Start both servers on 127.0.0.1 using ports 8000 and 5173. With Chrome
installed, run from the repository root in PowerShell.

```powershell
npm install --prefix .tmp --no-save playwright-core@1.66.1
node scripts/verify_web.mjs
```

The script imports synthetic data, tests malformed CSV input, verifies decisions
and simulated outputs against real HTTP responses, checks repeated monitoring, and checks all eight routes
at five widths. It simulates access denial and connection failure locally.
Desktop and mobile captures go to .tmp/screens. The browser check is separate
from the Pytest, Vitest, type and build checks in GitHub Actions.
