# STATUS (resume from "Next")

Phase: DEPLOYED (Bedrock blocked at account level). Susan labels BLIND (`python -m scripts.label_page`).

Live guest URL: https://wafhefxnlxynjjzqyjdjpodcga0kwlyv.lambda-url.ap-south-1.on.aws/
(operator: same URL + /operator, token in .env). No publishes yet: they need extraction, and
extraction needs Bedrock.

## Bedrock (docs/BEDROCK_STATUS.md)
- Every model and every ID (in-region and apac.) returns HTTP 400 ValidationException "Operation not
  allowed" since about 15:47 IST on 18 Dec; Nova Lite answered once at 15:43.
- IAM is fine (AmazonBedrockFullAccess). Availability API says authorizationStatus NOT_AUTHORIZED.
- Susan: check the Service Quotas values and open the support case (text in the doc).

## Done
- Core logic, 13 advisories, blind labelling, agreement report, offline pipeline, docs.
- go_live.ps1 resumable (build/go_live.state: budgets, model, deploy done; transcribe, extract pending).
- Deployed: Lambda + Function URL, 4 DynamoDB tables, alarm snowbound-lambda-errors.
  Smoke: guest page, token check, graceful 503 at the model step (exit 3).
- Transcription fallback (Claude → Nova Pro → Nova Lite); `scripts.compare_models` (Nova Lite vs Pro;
  not run yet, Bedrock blocked).
- multi_claim calibration (open + its own restriction = one claim) with regression tests.
- Idempotent publish, JSON logs, CI (GitHub Actions), README Operations + Scaling sections.
- docs/EXPLAIN.md (interview prep); docs/CONTINGENCY.md (A live; B on "go B" only).

## Next
1. When Bedrock works:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\go_live.ps1
   ```
   It resumes at transcribe and extract. Then `python -m scripts.compare_models` → resolve
   transcription diffs → `--mark` → extract → `python -m eval.run_eval` → RESULTS.md → fill numbers
   → redeploy (bundles the cache) → publish the reviewed advisories live.
2. After labels: commit eval/labels.jsonl; `python -m eval.agreement`.
3. Sat 19 Dec 10:00 IST: if still blocked, Susan picks contingency A or B (docs/CONTINGENCY.md).

## Numbers
Tests 318. Bedrock: 1 successful call (Nova Lite, 1,426 in / 136 out tokens, well under $0.001).
AWS spend: $0 billed (Free plan, credits $120 untouched by any measurable charge).
