# STATUS (resume from "Next")

Phase: SUBMISSION-READY except the video and form. Fri 18 Dec, about 22:20 IST.

**Remaining for Susan: record video, upload, submit form.** Before recording (optional but makes the
video real): confirm advisories, save blind labels, publish them via manual entry. See Next.

Live guest URL: https://wafhefxnlxynjjzqyjdjpodcga0kwlyv.lambda-url.ap-south-1.on.aws/
(operator: same URL + /operator, token in .env). No live publishes yet (the guest page shows
"No information" everywhere until you publish).

## Tiers (README "Three ways")
- **Tier 1, manual entry: works, live.** Operator page section 1b. Same evidence checks as model
  claims; events carry method `manual`; history shows it. Live smoke covers it end to end with a
  synthetic `smoke_` advisory (separate test set, `?test=1`, retracted after).
- **Tier 2, local model (Strands + Ollama): built, not usable.** qwen3:4b: 0 mentions (thinking off),
  empty answer after 592 s (thinking on). qwen2.5:7b: right sentences, place fields empty, all
  rejected by the shape check (35 s). Two-attempt limit reached; recorded in eval/RESULTS.md.
- **Tier 3, Bedrock: blocked.** New-account quotas 0 (docs/BEDROCK_STATUS.md); support case open.

## Done tonight
- Manual entry (backend, operator UI, tests, deploy, live smoke).
- `scripts/prepare_batch.py`: pending drafts from blind labels, evidence found deterministically,
  "needs evidence" list, never publishes. Tested; waits for labels.
- Slider fix: smoke-test events no longer set the guest slider's start (seen on the live page).
- Final docs: README, docs/DEMO_SCRIPT.md, docs/RECORDING.md, docs/SUBMISSION.md, eval/RESULTS.md,
  architecture diagram.
- Checks: secret scan clean (no .env, keys, token or email in tracked files/history); CI green;
  guest page 11.5 KB, no sideways scroll at 375 px.

## Next (Susan)
1. Check each transcript against its source, then `python -m scripts.confirm <id> [<id> ...]`
   (all 13 still `pending_human`).
2. Save blind labels: `python -m scripts.label_page` → commit eval/labels.jsonl →
   `python -m eval.agreement` (kappa) → put the numbers in RESULTS.md / SUBMISSION.md.
3. Optional: `python -m scripts.prepare_batch --url <live URL>` → review each draft on the operator
   page → approve yourself (nothing is auto-published).
4. Record (docs/RECORDING.md + DEMO_SCRIPT.md), upload, put the link in SUBMISSION.md, submit.
5. If Bedrock quotas come back: `powershell -ExecutionPolicy Bypass -File scripts\go_live.ps1`
   (resumes at transcribe + extract), then `python -m eval.run_eval`.
6. After the hackathon: `scripts\teardown.ps1`, close the account, revoke the UPI mandate.
   Never click Upgrade plan.

## Numbers
Tests 354. Bedrock: 1 successful call (Nova Lite, 1,426 in / 136 out tokens, well under $0.001).
Local model calls: $0. AWS spend: $0 billed (Free plan, credits untouched by any measurable charge).
