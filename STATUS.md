# STATUS (resume from "Next")

Phase: autopilot (owner instruction 18 Dec). Waiting on Susan for `aws configure` + labelling.
Checkpoints: Sat 09:00, Sat 12:00, Sat 22:00 (freeze), Sun 16:00 (docs), Sun 22:00 submit.

## Done
- Core logic, 284 tests. Network promoted (data/network.json, 29 nodes / 29 edges, confidence on each);
  "beyond" follows its road to the next junction; Gramphu–Koksar–ATNP carry NH505 + NH3.
- 13 official advisories (8 this winter, 5 from earlier winters via the Wayback Machine), all pending.
- Blind labelling page: `python -m scripts.label_page` → http://127.0.0.1:8765 → eval/labels.jsonl.
- Backend: src/api (service, LocalStore + DynamoStore, Lambda handler), guest + operator pages
  (guest 11.6 KB / 3.2 KB gzipped), template.yaml (1 Lambda + Function URL, 4 on-demand tables,
  3-day logs), scripts/build_lambda.py (no Docker), scripts/deploy.ps1, scripts/teardown.ps1,
  scripts/smoke.py. Offline smoke flow passes in tests/test_api.py.
- scripts/transcribe_check.py: second transcription by Bedrock vision → out/transcribe/REPORT.md,
  `--mark` sets review_status double_verified (counted by extraction and eval).
- AWS CLI installed (per user). SAM CLI not needed.

## Next (needs AWS credentials)
1. Budgets via CLI ($0.01 "zero-spend" + $5). One Haiku call (else Nova Lite).
2. transcribe_check on all 13 → resolve differences by zooming → `--mark`.
3. Extraction on reviewed advisories (cached) → out/review → calibrate → eval/RESULTS.md (after labels).
4. deploy.ps1 → smoke.py → publish reviewed advisories → check guest page on a phone viewport.
5. Docs: README, docs/architecture.svg, DEMO_SCRIPT.md, RECORDING.md, SUBMISSION.md.

## Blocked on Susan
- `aws configure` (docs/AWS_SETUP.md steps 3–5), Bedrock model access for Haiku 5.5.
- Labelling the 13 advisories.

## Numbers
- Tests 284. Advisories 13 (0 reviewed, 2 Hindi). Labels 0. Rejection rate n/a. Bedrock $0.
- Guest page 11.6 KB (3.2 KB gzipped).

## Resume
```
cd D:\snowbound
.venv\Scripts\python -m pytest -q
& "$env:LOCALAPPDATA\Programs\Amazon\AWSCLIV2\aws.exe" sts get-caller-identity
```
