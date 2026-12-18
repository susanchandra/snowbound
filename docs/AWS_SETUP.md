# AWS setup checklist (do once, in order; about 20 minutes)

The account is on the AWS Free plan with $100 credits. Nothing here should cost money beyond credits.
Region for everything: **Asia Pacific (Mumbai) ap-south-1**.

## 1. Check the credit balance
1. Sign in to the console as the account owner.
2. Search **Billing and Cost Management** → left menu **Credits**.
3. Note the remaining amount and expiry date. Tell Claude the number (for STATUS.md).

## 2. Budget alerts at $1 and $5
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
     `AWSLambda_FullAccess`, `IAMFullAccess`, `CloudWatchLogsFullAccess` (needed by SAM deploy, Phase F)
   Delete the user after the hackathon (teardown in README).
3. Open the user → **Security credentials** → **Create access key** → "Command Line Interface (CLI)".
   Download the .csv and keep it outside the repo. Never paste the keys into chat.

## 4. Install and configure the CLI (PowerShell)
```powershell
winget install -e --id Amazon.AWSCLI
```
```powershell
winget install -e --id Amazon.SAM-CLI
```
Open a new terminal, then:
```powershell
aws configure
```
Enter the access key, the secret, region `ap-south-1`, output `json`. Check:
```powershell
aws sts get-caller-identity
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
