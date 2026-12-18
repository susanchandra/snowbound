# Everything that needs AWS, in order, once the account is active and `aws configure` works.
# Usage (from D:\snowbound):
#   powershell -ExecutionPolicy Bypass -File scripts\go_live.ps1 -AlertEmail you@example.com
# Steps: identity check (refuses root) -> Free plan check (stops if PAID) -> budgets ($0.01 zero-spend + $5) -> one model call
# (Haiku 5.5, else Nova Lite) -> second transcription of every advisory -> deploy -> smoke test.
# Each step is safe to re-run. Stops at the first failure.
param([Parameter(Mandatory = $true)][string]$AlertEmail, [switch]$SkipTranscribe)
$ErrorActionPreference = "Stop"
$Region = "ap-south-1"; $Py = ".venv\Scripts\python.exe"
$Aws = (Get-Command aws -ErrorAction SilentlyContinue).Source
if (-not $Aws) { $Aws = "$env:LOCALAPPDATA\Programs\Amazon\AWSCLIV2\aws.exe" }
$env:AWS_REGION = $Region
New-Item -ItemType Directory -Force build | Out-Null

Write-Host "== 1. identity"
$arn = & $Aws sts get-caller-identity --query Arn --output text
if ($LASTEXITCODE -ne 0) { throw "aws CLI not configured: run aws configure (docs/AWS_SETUP.md)" }
if ($arn -match ":root$") { throw "signed in as root: create the snowbound-cli IAM user (docs/AWS_SETUP.md step 3)" }
$Account = & $Aws sts get-caller-identity --query Account --output text
Write-Host "   $arn"

Write-Host "== 1b. account plan (must be FREE)"
$plan = & $Aws freetier get-account-plan-state --region us-east-1 --output json 2>$null
if ($LASTEXITCODE -ne 0 -or -not $plan) {
  Write-Host "   !! WARNING: could not read the account plan (the IAM user may lack freetier:GetAccountPlanState)." -ForegroundColor Yellow
  Write-Host "   !! Check by hand: Billing and Cost Management console -> it must say 'Free plan'." -ForegroundColor Yellow
  $ans = Read-Host "   Type FREE to confirm the console shows the Free plan, anything else stops"
  if ($ans -ne "FREE") { throw "stopped: plan not confirmed as Free" }
} else {
  $state = $plan | ConvertFrom-Json
  $credits = $state.accountPlanRemainingCredits
  Write-Host "   plan $($state.accountPlanType), status $($state.accountPlanStatus), credits left $($credits.amount) $($credits.unit)"
  if ($state.accountPlanType -ne "FREE") { throw "account is on the $($state.accountPlanType) plan, not FREE: stopping before anything is created" }
}

Write-Host "== 2. budgets"
$existing = & $Aws budgets describe-budgets --account-id $Account --query "Budgets[].BudgetName" --output text 2>$null
foreach ($b in @(@{Name = "snowbound-zero-spend"; Amount = "0.01"}, @{Name = "snowbound-5usd"; Amount = "5.00"})) {
  if ("$existing" -match $b.Name) { Write-Host "   $($b.Name) exists"; continue }
  $budget = '{"BudgetName":"' + $b.Name + '","BudgetLimit":{"Amount":"' + $b.Amount + '","Unit":"USD"},"TimeUnit":"MONTHLY","BudgetType":"COST","CostTypes":{"IncludeCredit":false,"IncludeRefund":false}}'
  $notif = '[{"Notification":{"NotificationType":"ACTUAL","ComparisonOperator":"GREATER_THAN","Threshold":100,"ThresholdType":"PERCENTAGE"},"Subscribers":[{"SubscriptionType":"EMAIL","Address":"' + $AlertEmail + '"}]}]'
  Set-Content -Path build\budget.json -Value $budget -Encoding ascii
  Set-Content -Path build\notif.json -Value $notif -Encoding ascii
  & $Aws budgets create-budget --account-id $Account --budget file://build/budget.json --notifications-with-subscribers file://build/notif.json
  if ($LASTEXITCODE -ne 0) { throw "budget $($b.Name) failed (the IAM user needs budgets permissions)" }
  Write-Host "   created $($b.Name) (alert to the given email; credits not counted)"
}

Write-Host "== 3. one model call (synthetic advisory, cached afterwards)"
& $Py -m src.extract.extract --include-pending --out out\extract_check tests\fixtures\advisory_synthetic.json
if ($LASTEXITCODE -ne 0) {
  Write-Host "   Haiku failed; trying the Nova Lite fallback"
  $env:SNOWBOUND_MODEL_ID = "apac.amazon.nova-lite-v1:0"
  & $Py -m src.extract.extract --include-pending --out out\extract_check tests\fixtures\advisory_synthetic.json
  if ($LASTEXITCODE -ne 0) { throw "no model reachable: enable model access in the Bedrock console (docs/AWS_SETUP.md step 5)" }
  Write-Host "   USING NOVA LITE: record this in DECISIONS.md"
}

if (-not $SkipTranscribe) {
  Write-Host "== 4. second transcription of every advisory image"
  & $Py -m scripts.transcribe_check
  if ($LASTEXITCODE -ne 0) { throw "transcription check failed" }
  Write-Host "   read out\transcribe\REPORT.md; differences are resolved by zooming the page image, then:"
  Write-Host "   $Py -m scripts.transcribe_check --mark"
}

Write-Host "== 5. deploy"
& powershell -ExecutionPolicy Bypass -File scripts\deploy.ps1
if ($LASTEXITCODE -ne 0) { throw "deploy failed" }
$Url = & $Aws cloudformation describe-stacks --stack-name snowbound --region $Region --query "Stacks[0].Outputs[?OutputKey=='GuestUrl'].OutputValue" --output text

Write-Host "== 6. smoke test against $Url"
& $Py -m scripts.smoke $Url 2026-12-16_lsp_dc_roadstatus_01
if ($LASTEXITCODE -ne 0) { throw "smoke test failed" }
Write-Host "LIVE: $Url   (teardown: powershell -ExecutionPolicy Bypass -File scripts\teardown.ps1)"
Write-Host ""
Write-Host "Never click Upgrade plan. After the hackathon: run teardown, close the account, revoke the UPI mandate." -ForegroundColor Yellow
