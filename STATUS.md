# STATUS (resume from "Next")

Phase: A (unblock) → B (data) + C (network) in parallel. Checkpoints (shifted +3 h): Fri 16:00, Sat 09:00
(was Sat 01:00 per owner), Sat 12:00, Sat 22:00, Sun 16:00, Sun 22:00 submit.

## Done
- Core logic: extraction + evidence validation, resolver, fold, staleness, time, display, multi_claim, eval skeleton.
- 4 official advisories transcribed from screen (pending_human), INDEX.md.

## Next
1. Push main to https://github.com/susanchandra/snowbound.git
2. Download district PDFs → data/raw/ (+ sidecar JSON); re-verify the 4 advisories; side-by-side check page.
3. More advisories (Kullu district orders, police posts). 4. network.proposed.json + NETWORK_REVIEW.md.

## Blocked on Susan
- "aws ready" (checklist in docs/AWS_SETUP.md once written).
- Confirm advisories (check page), confirm network.

## Numbers
- Tests: 250 passed. Advisories: 0 confirmed / 4 pending (1 Hindi). Labels: 0. Rejection rate: n/a.
- Bedrock cost so far: $0 (no calls).

## Resume
```
cd D:\snowbound
.venv\Scripts\python -m pytest -q
```
