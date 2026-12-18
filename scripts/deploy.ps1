# Deploy Snowbound (ap-south-1): tests -> build -> package -> CloudFormation deploy -> print URLs.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\deploy.ps1
# Continue, not Stop: in PowerShell 5.1 any stderr from aws.exe would otherwise throw (e.g. head-bucket
# on a bucket that does not exist yet). Every native call is checked via $LASTEXITCODE and throws itself.
$ErrorActionPreference = "Continue"
$Region = "ap-south-1"; $Stack = "snowbound"
$Py = ".venv\Scripts\python.exe"
$Aws = (Get-Command aws -ErrorAction SilentlyContinue).Source
if (-not $Aws) { $Aws = "$env:LOCALAPPDATA\Programs\Amazon\AWSCLIV2\aws.exe" }

& $Py -m pytest -q; if ($LASTEXITCODE -ne 0) { throw "tests failed: not deploying" }

# Operator token: kept in .env (gitignored), generated once.
if (-not (Test-Path .env) -or -not (Select-String -Path .env -Pattern "^SNOWBOUND_OPERATOR_TOKEN=" -Quiet)) {
  $tok = -join ((48..57) + (97..122) | Get-Random -Count 32 | ForEach-Object { [char]$_ })
  Add-Content -Path .env -Value "SNOWBOUND_OPERATOR_TOKEN=$tok" -Encoding ascii
}
$Token = ((Select-String -Path .env -Pattern "^SNOWBOUND_OPERATOR_TOKEN=(.*)$").Matches[0].Groups[1].Value)

& $Py -m scripts.build_lambda; if ($LASTEXITCODE -ne 0) { throw "build failed" }

$Account = (& $Aws sts get-caller-identity --query Account --output text)
$Bucket = "snowbound-artifacts-$Account-$Region"
& $Aws s3api head-bucket --bucket $Bucket 2>$null
if ($LASTEXITCODE -ne 0) {
  & $Aws s3api create-bucket --bucket $Bucket --region $Region --create-bucket-configuration LocationConstraint=$Region | Out-Null
  if ($LASTEXITCODE -ne 0) { throw "could not create the artifacts bucket" }
  & $Aws s3api put-public-access-block --bucket $Bucket --public-access-block-configuration "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"
  if ($LASTEXITCODE -ne 0) { throw "could not block public access on the artifacts bucket" }
}
& $Aws cloudformation package --template-file template.yaml --s3-bucket $Bucket --output-template-file build\packaged.yaml --region $Region
if ($LASTEXITCODE -ne 0) { throw "package failed" }
$Overrides = @("OperatorToken=$Token")
if ($env:SNOWBOUND_ALARM_EMAIL) { $Overrides += "AlarmEmail=$($env:SNOWBOUND_ALARM_EMAIL)" }
if ($env:SNOWBOUND_FALLBACK_MODEL_ID) { $Overrides += "FallbackModelId=$($env:SNOWBOUND_FALLBACK_MODEL_ID)" }
& $Aws cloudformation deploy --template-file build\packaged.yaml --stack-name $Stack --region $Region `
  --capabilities CAPABILITY_IAM CAPABILITY_AUTO_EXPAND --parameter-overrides $Overrides --no-fail-on-empty-changeset
if ($LASTEXITCODE -ne 0) { throw "deploy failed" }
& $Aws cloudformation describe-stacks --stack-name $Stack --region $Region --query "Stacks[0].Outputs" --output table
