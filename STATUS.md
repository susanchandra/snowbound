# STATUS (resume from "Next")

Phase: B (data) + C (network), waiting on Susan. Checkpoints (shifted): Fri 16:00, Sat 09:00,
Sat 12:00, Sat 22:00, Sun 16:00, Sun 22:00 submit.

## Done
- Core logic (extraction, evidence validation, resolver, fold, staleness, time, display, multi_claim, eval).
- Repo public on GitHub, main pushed (https://github.com/susanchandra/snowbound).
- 8 official advisories from district PDFs in data/raw/ (+ sidecars), transcribed at 200 dpi, all pending.
- Check page: `python -m scripts.check_page` → out/check/index.html. Confirm: `python -m scripts.confirm <id>`.
- Model config: Haiku 5.5 default, Nova Lite fallback on access refusal, response cache by request hash.
- docs/AWS_SETUP.md checklist. docs/evidence/ (undated road-status page vs dated closure).
- data/network.proposed.json (29 nodes, 29 edges, 4 features, every item sourced + confidence),
  data/aliases.proposed.json (24 spellings, each with the advisories it appears in), data/NETWORK_REVIEW.md.

## Next
1. When "aws ready": run docs/AWS_SETUP.md step 6 (one synthetic call), record model + cost.
2. When advisories confirmed + "network confirmed": promote proposals → network.json / aliases.json,
   run extraction on confirmed advisories (cached), build out/review/REVIEW.html, calibrate.
3. More advisories: Wayback Machine copies of the L&S notifications page (earlier winters); police posts.
4. Labelling page (Phase E) can be built now against the proposal; switch to network.json on confirm.

## Blocked on Susan
- Say "aws ready" (docs/AWS_SETUP.md) + credit balance.
- Check and confirm the 8 advisories on the check page.
- Go through data/NETWORK_REVIEW.md (16 items, low-confidence first), incl. design question 16.

## Numbers
- Tests: 264 passed. Advisories: 0 confirmed / 8 pending (2 Hindi). Labels: 0. Rejection rate: n/a.
- Bedrock calls: 0. Cost: $0.

## Resume
```
cd D:\snowbound
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m scripts.check_page
```
