# EXITORA · Mumbai deployment

Local verification uses controlled S3 and DynamoDB doubles and API Gateway v2
events sent directly to Mangum. No AWS account is required for those checks.
[Production demo](https://main.d3vcaqokkg2vra.amplifyapp.com/) runs in Mumbai on the Free Plan.

## Services and trust boundary

SAM and CloudFormation manage the [stack](../infrastructure/template.yaml) in
ap-south-1. API Gateway HTTP API exposes GET /health and synthetic /demo routes. It protects /api/v1 seller
routes with a [JWT authorizer](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-jwt-authorizer.html).
Cognito Lite uses admin-created users and a public SRP client. Use access tokens.
Lambda runs Python 3.12, FastAPI and Mangum. Only trust invocations through this
gateway. Never grant clients direct Lambda invocation, function URLs or storage
access, since direct callers could forge event claims. The execution role can
write function logs, read/query/write the on-demand DynamoDB table and read/write
the private S3 sellers/ prefix. Application code enforces seller isolation.

CloudWatch retains access and function logs for seven days. API Gateway is
throttled at two requests per second with a burst of five. Both functions share the regional
concurrency pool (10 at deployment) without individual reservations. EventBridge
targets a dedicated Lambda with no S3 permissions and writes limited to
monitor partitions. Its invocation permission is restricted to the stack rule.
Local builds do not start a scheduler.

## Free Plan and budget

[AWS plan rules](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html)
limit the Free Plan to six months or credit exhaustion, whichever comes first.
Back up any needed data before closure. The [service catalog](https://aws.amazon.com/free/)
lists S3 and DynamoDB on both plans. The design uses on-demand services with
no reserved capacity. The deployed configuration used the active Free Plan.
Do not upgrade or enable paid-only services.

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

The live static build is packaged locally. Usage can vary with public traffic.
The account-wide EXITORA-monthly-before-credits budget uses actual monthly costs
excluding credits and refunds, with owner email alerts above USD 1, 3 and 5.
USD 5 is a planning threshold. Alerts may lag and cannot stop charges. Check
Billing for remaining credits, expiry and actual usage.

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

## Hosting and isolation checks

The existing EXITORA WEB app serves a single manually published main branch.
The repository does not automatically publish on push. After an authorized
change, verify the CLI identity, plan, credits and region. Set PowerShell
`$awsArgs = @('--profile','exitora','--region','ap-south-1')`. Read the current
stack's WebOrigin and the dedicated exitora-artifacts- bucket from the existing
deployment (packaged template CodeUri). Confirm ownership before reuse.

1. Run the local preparation above. Use AWS CLI CloudFormation package on
   .aws-sam/build/template.yaml with the private artifact bucket and a commit
   prefix, then deploy the packaged template to exitora-p8 with CAPABILITY_IAM,
   CAPABILITY_AUTO_EXPAND and the existing exact HTTPS WebOrigin without a trailing slash.
2. From stack outputs map ApiUrl, PoolId, ClientId and LoginUrl respectively to
   VITE_API_URL, VITE_COGNITO_POOL_ID, VITE_COGNITO_CLIENT_ID and VITE_COGNITO_DOMAIN.
   These are public build values. Never add a client secret.
3. Run npm --prefix frontend run typecheck and npm --prefix frontend run build.
   Zip the contents of frontend/dist with index.html at the archive root. Use
   Amplify manual deploy on main, preserving [security headers](../customHttp.yml).
   Never log upload links. Check the job succeeded and verify the production origin.
4. Judges use the public URL without registration. Test all screens in incognito.
   Check anonymous seller reads and imports return 401, allowed-origin OPTIONS
   succeeds, and public imports and report writes cannot run.
5. For private access only, in Cognito select the Mumbai pool matching PoolId,
   Users → Create user, choose email invitation and a generated temporary password.
   Use one approved address per seller. Never share logins or grant IAM rights.
   Choose Seller sign in and change the password on first use. The app uses
   code flow with PKCE, in-memory access tokens and a 15-minute access lifetime.
6. Verify two separate users cannot see each other's data. Check repeated imports,
   report deduplication and daily worker logs. A manual scheduled-event test
   alone does not verify natural EventBridge delivery.

## Live verification

A fresh Chrome context loaded all eight screens at 320, 375, 768, 1024
and 1440 pixels without browser warnings or errors. Its 33 API requests
used only health and demo endpoints without authorization headers.
All seven reference decisions matched the API. The 50-product synthetic
portfolio returned $5,646.14 in modeled base recommended net recovery.
The read-only baseline contained 48 alerts.

The signed-in check used two temporary Cognito users. It verified valid and
invalid CSV handling, repeated imports, persistence, duplicate suppression,
logout and cross-seller denial. The temporary identities were removed.
A manual Lambda invocation with the configured rule ARN completed one
synthetic snapshot. Verify the first natural daily invocation separately.

## Cleanup after separate deletion approval

Recheck the account and region before any cleanup. Disable the daily rule and stop Amplify builds first. Remove the verified
EXITORA Amplify app in the console after confirming its branch and app ID.
Preserve unrelated apps. Record the dedicated artifact bucket before deleting the stack.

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
aws cloudformation delete-stack --stack-name exitora-p8 @awsArgs
aws cloudformation wait stack-delete-complete --stack-name exitora-p8 @awsArgs
```

Verify DELETE_COMPLETE. Empty and delete only the confirmed dedicated artifact
bucket, including incomplete multipart uploads. Check remaining log groups and
Billing. Retain the account-wide budget unless its owner approves removal. Never delete a shared SAM bucket or another stack's files.
