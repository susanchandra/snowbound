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
- **Tier 2, local model: works on the laptop.** qwen2.5:7b ran on all 13 confirmed advisories
  (1,297 s, $0). Against AI-drafted reference labels (not human): status P 59.4 % / R 65.6 %,
  restriction P 88.0 % / R 78.6 %. Hindi 0/3. One false rejection fixed (quoted line). eval/RESULTS.md.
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
2. Optional, if time: blind labels via `python -m scripts.label_page` (your 4 earlier saves never
   reached disk; check for "saved ✓"), then rerun the eval with `--labels eval/labels.jsonl` + kappa.
3. Optional: `python -m scripts.prepare_batch --url <live URL>` → review each draft on the operator
   page → approve yourself (nothing is auto-published).
4. Record (docs/RECORDING.md + DEMO_SCRIPT.md), upload, put the link in SUBMISSION.md, submit.
5. If Bedrock quotas come back: `powershell -ExecutionPolicy Bypass -File scripts\go_live.ps1`
   (resumes at transcribe + extract), then `python -m eval.run_eval`.
6. After the hackathon: `scripts\teardown.ps1`, close the account, revoke the UPI mandate.
   Never click Upgrade plan.

## Numbers
Tests 359. Bedrock: 1 successful call (Nova Lite, 1,426 in / 136 out tokens, well under $0.001).
Local model calls: $0. AWS spend: $0 billed (Free plan, credits untouched by any measurable charge).

## Pending on the live operator page (19 Dec, not published)
Three drafts prepared from the reference labels (method "manual (prepared from reference labels, approved by
Susan)"): pub_77493f4218e3 (01 Dec DDMA, 4 stretches), pub_e4a290e8a2a7 (09 Dec Kullu, 3),
pub_972946ba2089 (16 Dec road status, 17). Approve oldest first in section 3 of the operator page.
Left out: Kullu "allowed only up to Gulaba" (Manali–Gulaba, label marked CHECK).
