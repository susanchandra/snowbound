# STATUS (resume from "Next")

Phase: waiting for AWS account activation (Susan says "aws ready"; no AWS calls before that).
Susan labels BLIND: `python -m scripts.label_page` (default hides drafts). AWS payment method re-added;
waiting for activation, then IAM user (+ docs/iam-inline-policy.json) and aws configure.

## Done (all local, 286 tests)
- Core logic, network (29 stretches), 13 official advisories (2 Hindi), blind labelling page + drafts.
- Backend + guest/operator pages; guest page polished (summary line, OLD badge, focus styles, 375 px checked).
- Offline pipeline: `python -m scripts.offline_pipeline` (synthetic responses → validate → resolve →
  publish → guest HTML; 1 fragment rejected, Khadu Nallah UNMAPPED). In the test suite.
- scripts/go_live.ps1: identity → budgets → model call (Nova fallback) → transcribe_check → deploy → smoke.
- Docs: README, docs/architecture.svg, DEMO_SCRIPT.md, RECORDING.md, SUBMISSION.md (eval numbers pending).
- Stranded-tourist source: PTI via ThePrint, 5 Dec 2026 (URL in README).

## Next
1. After labels: commit eval/labels.jsonl; `python -m eval.agreement` (writes the agreement section).
2. After "aws ready": `powershell -ExecutionPolicy Bypass -File scripts\go_live.ps1 -AlertEmail <email>`
   → resolve transcription diffs → `--mark` → `python -m src.extract.extract data/advisories` →
   calibrate → `python -m eval.run_eval` → eval/RESULTS.md → fill numbers in README/DEMO/SUBMISSION.
3. Publish reviewed advisories on the live operator page; record video (docs/RECORDING.md).

## Numbers
Tests 292. Advisories 13 (0 verified). Labels: in progress. Bedrock calls 0, cost $0.
Guest page 13.9 KB with 29 stretches populated.
