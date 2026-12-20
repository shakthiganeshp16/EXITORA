# EXITORA

**Predictive Seasonal Inventory Exit Intelligence**
End the season. Preserve the value.

AWS Winter Hacks 2026 · [Open the public demo](https://main.d3vcaqokkg2vra.amplifyapp.com/) · AWS Mumbai

Closing an Amazon FBA listing too early can leave later customer returns stranded.
Keeping it open too long can increase holding and operating costs. EXITORA
estimates outstanding returns from sales cohorts and historical return patterns,
compares expected costs across closure dates and recommends when to close.

## What's running

The [React workspace](docs/web.md) connects eight screens to FastAPI. For local development, start both
servers, open Data Management and load the synthetic demo to explore the portfolio.
Validated inventory models, a local repository and a reproducible synthetic CSV
generator are available. See the [data guide](docs/data.md) for setup, scenarios,
CSV columns and the proposed DynamoDB design.
The [local inventory API](docs/api.md) validates six CSVs atomically and returns
observed inventory, return and cost metrics. Keep it on loopback with synthetic
data. Local memory mode is anonymous and ephemeral. The [AWS deployment guide](docs/aws.md)
covers the public demo and authenticated seller storage.
The [Return Exposure Engine](docs/forecasting.md) estimates additional requests and physical arrivals with daily timelines and synthetic backtests. The [exit optimizer](docs/api.md#exit-optimization) compares daily closure dates under explicit recovery policies. The [What-if Simulator](docs/api.md#what-if-simulator) compares hypothetical exits without changing imported data. The [integrated dashboards](docs/api.md#integrated-dashboards) combine these stages in one response. The [Monitoring Center](docs/api.md#risk-monitor) refreshes the forecast and exit decision, compares compatible snapshots and records deduplicated alerts.

## Try the synthetic demo

[Launch the dashboard](https://main.d3vcaqokkg2vra.amplifyapp.com/#overview) directly in a private browser window.
All eight screens work without an account. Explore [inventory](https://main.d3vcaqokkg2vra.amplifyapp.com/#inventory),
review a [forecast](https://main.d3vcaqokkg2vra.amplifyapp.com/#returns) and [exit decision](https://main.d3vcaqokkg2vra.amplifyapp.com/#optimizer),
then change assumptions in the [simulator](https://main.d3vcaqokkg2vra.amplifyapp.com/#simulator). The
[monitor](https://main.d3vcaqokkg2vra.amplifyapp.com/#monitoring) shows a read-only synthetic baseline.
[Data Management](https://main.d3vcaqokkg2vra.amplifyapp.com/#data) describes the sample. Only signed-in sellers
can import CSVs, persist datasets or refresh private monitoring history.

For **local development** after setup, use the following steps.

1. Open [Data Management](http://127.0.0.1:5173/#data) and choose **Load synthetic demo**.
2. Select **Open dashboard**, then **Review exit** to inspect the highest modeled gain.
3. Choose **Test assumptions** to compare a custom date. Reset leaves the baseline intact.
4. Open [Monitoring Center](http://127.0.0.1:5173/#monitoring) and **Refresh risk**.
   Repeating an identical check preserves the same report.

All 50 demo SKUs are fictional. No Amazon account is connected. These are
conditional estimates, not realized savings. The desktop screenshots below
show the synthetic data in local Chrome.

![Portfolio Overview](docs/screens/portfolio.png)

![Monitoring Center after refresh](docs/screens/monitor.png)

## Local development

Use Python 3.12 and Node.js 24 with npm. In PowerShell, from the repository root,
run the following in two terminals. Defaults work without an environment file.
For overrides copy `.env.example` to `.env` at the root. Restart both servers
after editing. Only public values belong in `VITE_*` variables.

### API

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m uvicorn app.main:app --reload
```

[GET /health](http://127.0.0.1:8000/health) returns `{"status":"ok"}`.

With the API running, use a separate terminal at the repository root to generate
the default synthetic files, import over HTTP and verify the analytics.

```powershell
.\backend\.venv\Scripts\python scripts/generate_demo.py
.\backend\.venv\Scripts\python scripts/verify_demo.py
.\backend\.venv\Scripts\python scripts/verify_backend.py
.\backend\.venv\Scripts\python scripts/verify_forecast.py
.\backend\.venv\Scripts\python scripts/backtest.py
```

### Web client

```powershell
cd frontend
npm ci
npm test
npm run typecheck
npm run build
npm run dev
```

Open [the landing page](http://127.0.0.1:5173/) or [Data Management](http://127.0.0.1:5173/#data).
The landing page includes API status and manual retry.
If unavailable, verify the API address and the allowed origins, then retry.

## Architecture

- frontend/ uses React, Vite, TypeScript, Tailwind CSS, shadcn/ui, Recharts and Vitest.
- backend/ uses FastAPI, Pydantic, Mangum, NumPy, Boto3 and Pytest. The Lambda
  entry point is `app.main.handler` with backend/ as the code root.
- Defined for Mumbai (ap-south-1) under infrastructure/ using AWS SAM and
  CloudFormation with Cognito, API Gateway HTTP API, Lambda,
  DynamoDB, S3, EventBridge, CloudWatch and IAM. A separate scheduled Lambda
  checks seller snapshots daily. The local server uses manual refresh.
- Private workspaces use Cognito authorization code flow with PKCE. See
  [deployment, judge access and cleanup](docs/aws.md#hosting-and-isolation-checks).
- The [browser checks](docs/web.md#local-browser-regression) verify all eight
  routes, financial outputs, alert history and responsive layouts.
- See [AGENTS.md](AGENTS.md) for phase boundaries, quality rules and workflow.

## AI disclosure

OpenAI Codex assisted with initialization, implementation, testing and documentation.
