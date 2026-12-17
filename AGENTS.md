# EXITORA engineering guide

Amazon FBA sellers who close seasonal listings early risk stranding later returns.
Waiting too long can add holding and operating costs. Forecast outstanding returns
from sales cohorts and historical patterns, then compare expected costs by closure date.

## Scope

1. Inventory Intelligence validates CSVs and analyzes seasonal inventory.
2. Return Exposure Engine forecasts outstanding returns.
3. Optimal Exit Engine minimizes expected total cost over candidate closure dates.
4. What-if Simulator compares immediate, delayed and optimized recovery.
5. Continuous Risk Monitor recalculates when conditions change.

Limit primary screens to Overview dashboard, Inventory workspace and Decision simulator.

## Architecture and standards

- frontend/ uses React, Vite, strict TypeScript, Tailwind CSS, shadcn/ui, Recharts and Vitest.
- backend/ uses Python 3.12, FastAPI, Mangum, Pydantic, NumPy, Boto3 and Pytest.
  Keep HTTP adapters in app/api, settings in core, schemas in models, logic in services
  and storage in repositories. Keep modules typed and business rules independently testable.
- infrastructure/ will hold AWS SAM and CloudFormation for ap-south-1 (Mumbai).
  Amplify Hosting serves the client. Cognito secures API Gateway HTTP API and Lambda.
  Use DynamoDB and S3 for storage, EventBridge for scheduling, CloudWatch for observability
  and least-privilege IAM. No extra databases, paid APIs, EC2, Kubernetes or generative services.
- datasets/ is local only. Use scripts/ for utilities, docs/ for decisions and .github/workflows/ for CI.
- Validate inputs and restrict CORS. Never commit credentials, local settings, account IDs
  or customer data. Never expose secrets in client variables or logs.
- Label synthetic data. Separate value at risk from realized loss. Explain optimization
  inputs, assumptions and decisions. Never invent metrics, savings or tests.
  No final placeholders, scope expansion or regressions to previous phases.

## Delivery

Implement, test, review, commit and push every meaningful change to GitHub.
Use atomic Conventional Commits and integrate completed work into main.
Run relevant Pytest and Vitest suites, type checks and production builds.
Verify the remote SHA and report hashes, branch, test outcomes and push status.
Never fabricate or backdate commits. Never force-push without explicit approval.

## Roadmap

Stop after each phase and wait for approval.

- P0 Environment readiness
- P1 Project initialization
- P2 Data foundation
- P3 Inventory Intelligence
- P4 Return Exposure Engine
- P5 Optimal Exit Engine
- P6 What-if Simulator
- P7 Backend integration
- P8 AWS infrastructure
- P9 Frontend development
- P10 Continuous Risk Monitor
- P11 Security and deployment
- P12 Testing and optimization
- P13 Final submission
