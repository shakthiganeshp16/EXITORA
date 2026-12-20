# EXITORA · Mumbai deployment

Local verification uses controlled S3 and DynamoDB doubles and API Gateway v2
events sent directly to Mangum. No AWS account is required for those checks.
Live deployment and verification are pending account activation and payment verification.

## Services and trust boundary

SAM and CloudFormation manage the [stack](../infrastructure/template.yaml) in
ap-south-1. API Gateway HTTP API serves public GET /health and protects business
routes with a [JWT authorizer](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-jwt-authorizer.html).
Cognito Lite uses admin-created users and a public SRP client. Use access tokens.
Lambda runs Python 3.12, FastAPI and Mangum. Only trust invocations through this
gateway. Never grant clients direct Lambda invocation, function URLs or storage
access, since direct callers could forge event claims. The execution role can
write function logs, read/query/write the on-demand DynamoDB table and read/write
the private S3 sellers/ prefix. Application code enforces seller isolation.

CloudWatch retains access and function logs for seven days. API Gateway is
throttled at two requests per second with a burst of five. Reserved concurrency
limits the API to three invocations and the daily worker to one. EventBridge
targets a dedicated Lambda with no S3 permissions and writes limited to
monitor partitions. Its invocation permission is restricted to the stack rule.
Local builds do not start a scheduler.

## Free Plan and budget

[AWS plan rules](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html)
limit the Free Plan to six months or credit exhaustion, whichever comes first.
Back up any needed data before closure. The [service catalog](https://aws.amazon.com/free/)
lists S3 and DynamoDB on both plans. The design uses on-demand services with
no reserved capacity. Full Free Plan compatibility is **unverified**. Check each
service and feature above, including SAM artifact creation and IAM permissions,
in the activated account. Stop if an upgrade is required. No upgrade is authorized.

For one month of light synthetic demos, allow **about USD 2 before credits**
as a planning estimate. Assumptions and rounded allowances follow.

| Usage | USD |
| --- | ---: |
| [Lambda](https://aws.amazon.com/lambda/pricing/) at 1 GB for 1,000 calls averaging 2 seconds and [HTTP API](https://aws.amazon.com/api-gateway/pricing/) | 0.10 |
| [DynamoDB](https://aws.amazon.com/dynamodb/pricing/on-demand/) 100k read and 5k write request units, 100 MB stored | 0.10 |
| [S3](https://aws.amazon.com/s3/pricing/) 1 GB including artifacts, 500 uploads and 1k reads | 0.10 |
| [CloudWatch](https://aws.amazon.com/cloudwatch/pricing/) 50 MB logs and [Cognito](https://aws.amazon.com/cognito/pricing/) five monthly users | 0.20 |
| Daily Lambda checks at 1 GB for 30 × 30 seconds, plus DynamoDB headroom | 0.25 |
| [Amplify Hosting](https://aws.amazon.com/amplify/pricing/) 20 standard build minutes, 1 GB served and 0.1 GB stored | 0.50 |
| Contingency | 0.75 |

These allowances exclude taxes, significant data transfer, SMS and other
workloads. Reprice in the [AWS Calculator](https://calculator.aws/) before approval.
Target zero out-of-pocket spending. Verify credit balance, expiry and coverage
for every service in Billing. Before provisioning, configure a [zero spend
budget](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-create.html)
with owner email notification and enable Free Tier usage alerts where available.
Check notification delivery and credit depletion alerts. Stop if unavailable,
coverage is uncertain or a paid-only feature is required. Alerts can lag and
do not cap costs.

## Local preparation

From the repository root with Python 3.12 on PATH, SAM CLI and the README environment
in PowerShell, regenerate the staging directory after every backend change.

```powershell
backend/.venv/Scripts/python infrastructure/stage.py
if ($LASTEXITCODE) { throw 'Staging failed' }
sam validate --lint -t infrastructure/template.yaml --region ap-south-1
if ($LASTEXITCODE) { throw 'Validation failed' }
sam build -t infrastructure/template.yaml --region ap-south-1
if ($LASTEXITCODE) { throw 'Build failed' }
```

## Future deployment only

After account activation, [sign in](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html)
with AWS CLI v2 and verify identity privately. Keep identifiers and tokens out of logs.

```powershell
aws login --profile exitora --region ap-south-1
if ($LASTEXITCODE) { throw 'Login failed' }
$awsArgs = @('--profile','exitora','--region','ap-south-1')
$identity = aws sts get-caller-identity @awsArgs --output json | ConvertFrom-Json
if (!$identity.Account -or $identity.Account -ne (Read-Host 'Expected account ID')) { throw 'Check identity' }
```

Review effective permissions with the account administrator, including explicit
denies and permission boundaries. The deployer needs CloudFormation stack and
change set management, SAM transform access, artifact bucket creation/upload,
creation, tagging, updates and deletion of the listed resources, API Gateway log
delivery, Lambda resource permissions, and IAM role creation, inline policy
management and PassRole restricted to the stack's Lambda execution role.
Use a scoped deployment role. STS success alone cannot verify these permissions.

**Obtain explicit approval before running the next block.** Resolve-S3 may
create a shared artifact stack and upload files before change set confirmation.
Review all changes before confirming. Use one trusted HTTPS origin with no path.

```powershell
$origin = Read-Host 'Trusted web origin'
sam deploy --template-file .aws-sam/build/template.yaml --stack-name exitora-p8 @awsArgs --resolve-s3 --capabilities CAPABILITY_IAM --parameter-overrides "WebOrigin=$origin" --confirm-changeset --no-fail-on-empty-changeset
if ($LASTEXITCODE) { throw 'Deployment failed' }
$outputs = aws cloudformation describe-stacks --stack-name exitora-p8 @awsArgs --query 'Stacks[0].Outputs' --output json | ConvertFrom-Json
$api = ($outputs | Where-Object OutputKey -eq ApiUrl).OutputValue
if (!$api) { throw 'Missing API URL' }
Invoke-RestMethod "$api/health"
```

## Hosting and isolation checks

Deployment remains pending. Do not start provisioning until the account owner has
verified activation, credits, eligible services and effective permissions, set
spending notifications and approved the full resource list and estimate. The
target is zero out of pocket. Do not upgrade the plan.

1. After approval, create an Amplify Hosting app in Mumbai linked to the
   repository's main branch. Use a standard static build, no backend environment,
   no branch previews or WAF. Pause automatic builds until configured. Use the
   generated branch HTTPS origin without a trailing slash for WebOrigin above.
2. Run the SAM commands above after configuring WebOrigin with that branch origin. Confirm all stack outputs including LoginUrl,
   WorkerName and WorkerLogGroup. The two reserved concurrency limits require
   sufficient regional quota after AWS's unreserved allocation. Stop on
   insufficient quota, restricted features or unexpected charges.
3. Set these **public** branch variables from the verified stack outputs.

| Amplify variable | Stack output |
| --- | --- |
| VITE_API_URL | ApiUrl |
| VITE_COGNITO_POOL_ID | PoolId |
| VITE_COGNITO_CLIENT_ID | ClientId |
| VITE_COGNITO_DOMAIN | LoginUrl |

4. Build main with [amplify.yml](../amplify.yml) and confirm the deployed
   [headers](../customHttp.yml). Check that /health succeeds, unauthenticated
   business requests fail and the allowed origin passes preflight. Confirm the
   Cognito callback and logout URLs exactly match the origin with a trailing slash.
   The public client uses [code flow with PKCE](https://docs.aws.amazon.com/cognito/latest/developerguide/authorization-endpoint.html)
   and a 15-minute access token. No client secret belongs in the browser.
5. After separate authorization to send invitations, create one new Cognito user
   per judge with a verified recipient address. Use Cognito's direct invitation
   and first-login password change. Grant no IAM, AWS console or administrative
   rights. Never share a seller login. Each new subject starts with an isolated,
   empty dataset namespace. In Data Management choose **Load synthetic demo**
   then **Open dashboard**. Use synthetic data only. Disable users and revoke
   sessions after judging. Allow issued access tokens to expire.
6. With two distinct users, import a synthetic bundle twice as A (201, then
   200), refresh monitoring twice and confirm one report. Verify six encrypted
   source objects and a committed dataset that survives a cold start. B must
   see an empty list and 404 for A's dashboard and monitor. Import as B with
   the same ID and verify independent histories. Confirm EventBridge's daily
   invocation via the worker's aggregate completion log, check the next run
   for duplicates, and inspect the seven-day log groups for errors without
   printing sensitive content.

## Cleanup after separate deletion approval

Recheck the account and region before any cleanup. Disable the daily rule and stop Amplify builds first. Remove the verified
EXITORA Amplify app in the console after confirming its branch and app ID.
Disconnect repository access if dedicated to this demo. Preserve unrelated apps.

```powershell
$rule = aws cloudformation describe-stack-resource --stack-name exitora-p8 --logical-resource-id Monitor @awsArgs --query StackResourceDetail.PhysicalResourceId --output text
if ($LASTEXITCODE -or !$rule -or $rule -eq 'None') { throw 'Missing schedule' }
aws events disable-rule --name $rule @awsArgs
```

Export required data
first. This destroys the stack's CSVs, normalized records, users and logs.
Confirm the stack-owned bucket manually before emptying it.

```powershell
$bucket = aws cloudformation describe-stack-resource --stack-name exitora-p8 --logical-resource-id Sources @awsArgs --query StackResourceDetail.PhysicalResourceId --output text
if ($LASTEXITCODE -or !$bucket -or $bucket -eq 'None') { throw 'Missing stack bucket' }
aws s3 ls "s3://$bucket/" @awsArgs
if ($LASTEXITCODE -or (Read-Host "Type $bucket to empty it") -cne $bucket) { throw 'Stopped' }
aws s3 rm "s3://$bucket/" --recursive @awsArgs
if ($LASTEXITCODE) { throw 'Bucket cleanup failed' }
sam delete --stack-name exitora-p8 @awsArgs
```

Review prompts and verify DELETE_COMPLETE in CloudFormation. Check for leftover
artifact objects and costs. Never delete a shared SAM bucket or another stack's files.
