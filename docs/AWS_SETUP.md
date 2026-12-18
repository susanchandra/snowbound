# AWS setup checklist (do once, in order; about 20 minutes)

The account is on the AWS Free plan with $100 credits. Nothing here should cost money beyond credits.
Region for everything: **Asia Pacific (Mumbai) ap-south-1**.

## 1. Check the credit balance
1. Sign in to the console as the account owner.
2. Search **Billing and Cost Management** → left menu **Credits**.
3. Note the remaining amount and expiry date. Tell Claude the number (for STATUS.md).

## 2. Budget alerts ($1 and $5)
Claude creates these with the CLI once step 4 works (`snowbound-1usd`, `snowbound-5usd`, email alerts,
credits not counted against them). To make them by hand instead:
1. Billing and Cost Management → **Budgets** → **Create budget**.
2. Choose **Customize (advanced)** → **Cost budget**.
3. Name `snowbound-1usd`, period Monthly, amount **1.00**.
4. Under **Advanced options**, untick **Credits**, so usage that credits pay for still counts toward
   the budget. Otherwise the alert would never fire while credits last.
5. Alert: Actual cost > 100% of budget → your email. Create.
6. Repeat with name `snowbound-5usd`, amount **5.00**.

## 3. IAM user for the CLI (never root access keys)
1. Console → **IAM** → **Users** → **Create user**, name `snowbound-cli`. No console access.
2. Permissions → **Attach policies directly**. For the hackathon, attach:
   - `AmazonBedrockFullAccess`
   - `AWSCloudFormationFullAccess`, `AmazonS3FullAccess`, `AmazonDynamoDBFullAccess`,
     `AWSLambda_FullAccess`, `IAMFullAccess`, `CloudWatchLogsFullAccess` (needed by the deploy)
   Then on the user's **Permissions** tab → **Add permissions** → **Create inline policy** → **JSON**, paste
   `docs/iam-inline-policy.json` (lets the CLI create the budget alerts and read whether the account is
   still on the Free plan; nothing else). Name it `snowbound-budgets-plan`.
   Delete the user after the hackathon (teardown in README).
3. Open the user → **Security credentials** → **Create access key** → "Command Line Interface (CLI)".
   Download the .csv and keep it outside the repo. Never paste the keys into chat.

## 4. Configure the CLI (PowerShell)
The AWS CLI is already installed (per user, 18 Dec). SAM CLI is not needed: the template deploys with
`aws cloudformation deploy`. Open a new terminal, then:
```powershell
& "$env:LOCALAPPDATA\Programs\Amazon\AWSCLIV2\aws.exe" configure
```
Enter the access key, the secret, region `ap-south-1`, output `json`. Check:
```powershell
& "$env:LOCALAPPDATA\Programs\Amazon\AWSCLIV2\aws.exe" sts get-caller-identity
```
It must show `user/snowbound-cli`, not `root`.

## 5. Bedrock model access
1. Console → **Amazon Bedrock** (region Mumbai) → left menu **Model access** (or **Model catalog**).
2. Request/enable **Claude Haiku 5.5** (Anthropic). If the Free plan blocks it, enable **Amazon Nova Lite**;
   Snowbound falls back to Nova Lite automatically (`SNOWBOUND_FALLBACK_MODEL_ID`).
3. Anthropic models may ask for a short use-case form: "Extract road-closure mentions from official
   advisories for a hackathon project."

## 6. One real call (Claude runs this after you say "aws ready")
```powershell
.venv\Scripts\python -m src.extract.extract --include-pending --out out\extract_check tests\fixtures\advisory_synthetic.json
```
This sends one synthetic advisory (about 2k tokens) and confirms the model ID. Unverified until run:
the Nova Lite ID `apac.amazon.nova-lite-v1:0` for ap-south-1.

Then say **"aws ready"** (and the credit balance).

## Bedrock blocked ("Operation not allowed")

If every model, Amazon Nova included, answers `ValidationException: Operation not allowed`, the block is on
the account, not the model. Seen on 18 Dec 2026: Nova Lite answered once at 15:43 IST, then every
model was refused from about 15:47 IST. Model access settings cannot fix this. Open a free AWS Support
case (Account and billing > Account > Other) asking for Amazon Bedrock on-demand access in ap-south-1
on the Free plan. Then re-run go_live.ps1: it skips the steps that already finished.

## Never
- Never click **Upgrade plan** (it moves the account to paid). `go_live.ps1` stops if the plan is not FREE.
- After the hackathon: run `scripts\teardown.ps1`, close the account, and revoke the UPI AutoPay mandate in
  your UPI app.
