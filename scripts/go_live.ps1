# Everything that needs AWS, in order, once the account is active and `aws configure` works.
# Usage (from D:\snowbound):
#   powershell -ExecutionPolicy Bypass -File scripts\go_live.ps1 -AlertEmail you@example.com
#   (-AlertEmail is needed only until the budgets step is done)
#   ... -Skip transcribe,extract     skip steps (e.g. while Bedrock is unavailable); they stay pending
#   ... -Redo model                  run a completed step again
# Steps: identity (refuses root) -> Free plan check (stops if not FREE) -> budgets -> model -> transcribe
#        -> extract -> deploy -> smoke.
# RESUMABLE: each finished step is recorded in build\go_live.state and skipped on the next run, so after
# a failure just run the same command again. Identity and plan checks always run. Stops at the first failure.
param([string]$AlertEmail = "", [string[]]$Skip = @(), [string[]]$Redo = @(),
      [switch]$SkipTranscribe)
# Continue, not Stop: in PowerShell 5.1 any stderr from aws.exe would otherwise throw (e.g. head-bucket
# on a bucket that does not exist yet). Every native call is checked via $LASTEXITCODE and throws itself.
$ErrorActionPreference = "Continue"
$Region = "ap-south-1"; $Py = ".venv\Scripts\python.exe"
$Aws = (Get-Command aws -ErrorAction SilentlyContinue).Source
if (-not $Aws) { $Aws = "$env:LOCALAPPDATA\Programs\Amazon\AWSCLIV2\aws.exe" }
$env:AWS_REGION = $Region
New-Item -ItemType Directory -Force build | Out-Null
if ($SkipTranscribe) { $Skip += "transcribe" }
$Skip = @($Skip | ForEach-Object { $_ -split "," }); $Redo = @($Redo | ForEach-Object { $_ -split "," })

# --- state: one "step=value" line per finished step -----------------------------------------------
$StateFile = "build\go_live.state"
$State = @{}
if (Test-Path $StateFile) { Get-Content $StateFile | ForEach-Object { $k, $v = $_ -split "=", 2; if ($k) { $State[$k] = $v } } }
function Save-Step([string]$name, [string]$value = "done") {
  $State[$name] = $value
  ($State.GetEnumerator() | Sort-Object Name | ForEach-Object { "$($_.Name)=$($_.Value)" }) | Set-Content -Path $StateFile -Encoding ascii
}
function Test-Pending([string]$name, [string]$title) {
  Write-Host "== $title"
  if ($Skip -contains $name) { Write-Host "   skipped (-Skip $name); still pending" -ForegroundColor Yellow; return $false }
  if ($State.ContainsKey($name) -and -not ($Redo -contains $name)) { Write-Host "   already done ($($State[$name])); -Redo $name to repeat"; return $false }
  return $true
}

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
  $st = $plan | ConvertFrom-Json
  $credits = $st.accountPlanRemainingCredits
  Write-Host "   plan $($st.accountPlanType), status $($st.accountPlanStatus), credits left $($credits.amount) $($credits.unit)"
  if ($st.accountPlanType -ne "FREE") { throw "account is on the $($st.accountPlanType) plan, not FREE: stopping before anything is created" }
}

if (Test-Pending "budgets" "2. budgets") {
  if (-not $AlertEmail) { throw "budgets not created yet: pass -AlertEmail you@example.com" }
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
  Save-Step "budgets"
}

# The model that answered is remembered and used by the later steps.
if (Test-Pending "model" "3. one model call (synthetic advisory, cached afterwards)") {
  $env:SNOWBOUND_FALLBACK_MODEL_ID = ""
  $chosen = $null
  foreach ($m in @("anthropic.claude-haiku-5-5", "apac.amazon.nova-lite-v1:0")) {
    $env:SNOWBOUND_MODEL_ID = $m
    & $Py -m src.extract.extract --include-pending --out out\extract_check tests\fixtures\advisory_synthetic.json
    if ($LASTEXITCODE -eq 0) { $chosen = $m; break }
    Write-Host "   $m not available; trying the next model" -ForegroundColor Yellow
  }
  Remove-Item Env:SNOWBOUND_MODEL_ID, Env:SNOWBOUND_FALLBACK_MODEL_ID -ErrorAction SilentlyContinue
  if (-not $chosen) { throw "no model reachable. 'Operation not allowed' on every model = an account-level Bedrock block: see docs/AWS_SETUP.md 'Bedrock blocked'. Re-run this command once fixed, or add -Skip model,transcribe,extract to deploy without Bedrock." }
  Save-Step "model" $chosen
}
# Extraction uses Claude first, then the fallback chosen by scripts.compare_models (if recorded).
if ($State["extract_fallback"]) { $env:SNOWBOUND_FALLBACK_MODEL_ID = $State["extract_fallback"] }

if (Test-Pending "transcribe" "4. second transcription of every advisory image (Claude, else Nova Pro, else Nova Lite)") {
  & $Py -m scripts.transcribe_check
  if ($LASTEXITCODE -ne 0) { throw "transcription check failed: see out\transcribe\REPORT.md" }
  Write-Host "   read out\transcribe\REPORT.md; differences are resolved by zooming the page image, then:"
  Write-Host "   $Py -m scripts.transcribe_check --mark"
  Save-Step "transcribe"
}

if (Test-Pending "extract" "5. extraction on every reviewed advisory (cached; pending_human ones are skipped)") {
  $files = Get-ChildItem data\advisories -Filter *.json | Where-Object { $_.Name -notlike "_*" } | ForEach-Object { $_.FullName }
  & $Py -m src.extract.extract @files
  if ($LASTEXITCODE -ne 0) { throw "extraction failed for at least one advisory (see above)" }
  Save-Step "extract"
}

if (Test-Pending "deploy" "6. deploy") {
  & powershell -ExecutionPolicy Bypass -File scripts\deploy.ps1
  if ($LASTEXITCODE -ne 0) { throw "deploy failed" }
  Save-Step "deploy"
}
$Url = & $Aws cloudformation describe-stacks --stack-name snowbound --region $Region --query "Stacks[0].Outputs[?OutputKey=='GuestUrl'].OutputValue" --output text

Write-Host "== 7. smoke test against $Url (always runs)"
& $Py -m scripts.smoke $Url 2026-12-16_lsp_dc_roadstatus_01
if ($LASTEXITCODE -eq 3) { Write-Host "   smoke passed up to the model call; Bedrock unavailable (docs/BEDROCK_STATUS.md)" -ForegroundColor Yellow }
elseif ($LASTEXITCODE -ne 0) { throw "smoke test failed" }
Write-Host "LIVE: $Url   (teardown: powershell -ExecutionPolicy Bypass -File scripts\teardown.ps1)"
$pending = @("budgets", "model", "transcribe", "extract", "deploy") | Where-Object { -not $State.ContainsKey($_) }
if ($pending) { Write-Host "Still pending: $($pending -join ', ')  (run this command again without -Skip when ready)" -ForegroundColor Yellow }
Write-Host ""
Write-Host "Never click Upgrade plan. After the hackathon: run teardown, close the account, revoke the UPI mandate." -ForegroundColor Yellow
