# EXITORA P8 · Mumbai deployment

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

CloudWatch retains access and function logs for seven days. EventBridge has a
disabled rule with no target. [Amplify Hosting](../amplify.yml) is configuration
only for P11. No schedule or hosting activation is needed for P8.

## Free Plan and budget

[AWS plan rules](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html)
limit the Free Plan to six months or credit exhaustion, whichever comes first.
Back up any needed data before closure. The [service catalog](https://aws.amazon.com/free/)
lists S3 and DynamoDB on both plans. The design uses on-demand services with
no reserved capacity. Full Free Plan compatibility is **unverified**. Check each
service and feature above, including SAM artifact creation and IAM permissions,
in the activated account. Stop if an upgrade is required. No upgrade is authorized.

For one month of light synthetic demos, allow **about USD 1 before credits**
as a planning estimate. Assumptions and rounded allowances follow.

| Usage | USD |
| --- | ---: |
| [Lambda](https://aws.amazon.com/lambda/pricing/) at 1 GB for 1,000 calls averaging 2 seconds and [HTTP API](https://aws.amazon.com/api-gateway/pricing/) | 0.10 |
| [DynamoDB](https://aws.amazon.com/dynamodb/pricing/on-demand/) 100k read and 5k write request units, 100 MB stored | 0.10 |
| [S3](https://aws.amazon.com/s3/pricing/) 1 GB including artifacts, 500 uploads and 1k reads | 0.10 |
| [CloudWatch](https://aws.amazon.com/cloudwatch/pricing/) 50 MB logs and [Cognito](https://aws.amazon.com/cognito/pricing/) five monthly users | 0.20 |
| Contingency | 0.50 |

These allowances exclude taxes, significant data transfer, SMS, hosting and other
workloads. Reprice in the [AWS Calculator](https://calculator.aws/) before approval.
Target total spend below USD 10. Verify credit balance, expiry and eligibility in
Billing. Confirm actual and forecast budget notifications reach the owner at USD 5
and USD 8 before deployment. Alerts can lag and throttling is no spending cap.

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

Outputs include ApiUrl, FunctionName, PoolId, ClientId, TableName, BucketName,
FunctionLogGroup, ApiLogGroup and Schedule. Verify anonymous business requests
fail, untrusted CORS origins are denied by browsers and the rule stays disabled.
With two authorized test users, import the six synthetic files twice as A, check
201 then 200, inspect six encrypted objects and one committed manifest, and
recheck the seven-SKU dashboard after a cold start. B must see an empty list
and 404 for A's dataset. Inspect logs for errors and sensitive content.

## Cleanup after separate deletion approval

Recheck account identity and region in the same session. Export required data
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
