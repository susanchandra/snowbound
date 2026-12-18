# Snowbound

[![tests](https://github.com/susanchandra/snowbound/actions/workflows/ci.yml/badge.svg)](https://github.com/susanchandra/snowbound/actions/workflows/ci.yml)

**Sourced, time-aware road status for the Manali–Lahaul–Spiti corridor, built from official advisories.**
Every stretch shows its source and its age, and old information is marked as old.

Built by Susan Chandra Bonkuri (team Snowtrace) for WeMakeDevs × AWS Winter Hacks, Dec 17–20, 2026.

> Shows what officials last published. Not a safety guarantee. Check with local police before travelling.

**Live:** guest page https://wafhefxnlxynjjzqyjdjpodcga0kwlyv.lambda-url.ap-south-1.on.aws/ ·
operator page at `/operator` (token needed) · deployed in ap-south-1 (Mumbai).

## The problem

On 5 Dec 2026 more than 200 vehicles were stuck in snow near the Atal Tunnel and were guided out
overnight ([PTI via ThePrint, 5 Dec 2026](https://theprint.in/india/over-200-vehicles-stuck-in-snow-near-atal-tunnel-rescued-stranded-tourists-narrate-plight/3118776/)).

Road information for this corridor exists, but it is scattered and often undated. On 18 Dec 2026 the
Lahaul & Spiti district "Road Status" page showed "Manali to Keylong: Open" and "Keylong to Leh: Open" in
a table with no date. Its footer read "Last Updated: 14.05.2024". The same district's dated report from
16 Dec 2026 said Darcha–Sarchu (on the Keylong–Leh road) was "Officially Closed" until summer 2027.
Both are official, and a reader cannot tell which one is current. Screenshot and HTML:
[docs/evidence](docs/evidence/README.md).

Snowbound turns each official advisory into claims about specific road stretches. Every claim carries
the exact source sentence, and the page shows how old each status is.

## What it does

- **Operator** (a taxi operator or homestay owner) turns an advisory they already received into claims
  about road stretches, reviews a per-stretch diff ("Sissu–Tandi: UNKNOWN → CLOSED"), approves it and
  publishes. Any publish can be retracted.
- **Guests** open a read-only link that works on slow phones. Each stretch shows its status, source
  and age, and stale entries are marked OLD. Tapping a stretch shows its history with the official
  sentences and how each claim was made. A slider replays the record as it stood at any earlier time,
  and "Copy as text" gives a summary to paste into WhatsApp.
- Four states only: **CLOSED**, **RESTRICTED**, **NO CLOSURE REPORTED**, **NO INFORMATION**.
  The guest page never says "safe" or "open", and a test enforces that.

### Three ways to turn an advisory into claims (same checks for all three)

| Tier | How | Status (18 Dec) |
|---|---|---|
| 1. Manual entry | The operator picks the stretches and status and pastes the exact sentence | **Works, live.** Covered by the deployed smoke test |
| 2. Local model | Strands Agents + Ollama on the operator's laptop (`ollama:` model IDs) | **Works, on the laptop.** qwen2.5:7b with a local-only worked example: run on all 13 confirmed advisories, status P 59.4 % / R 65.6 % against AI-drafted labels; weak on Hindi (eval/RESULTS.md) |
| 3. Bedrock | Claude Haiku 5.5, with Amazon Nova Lite as fallback | **Blocked**: new-account Bedrock quotas are 0 ([docs/BEDROCK_STATUS.md](docs/BEDROCK_STATUS.md)). Support case open |

Whatever the tier, a claim is published only if its evidence passes the same code checks: a whole
sentence or line of the advisory, its places named in it, and the same normalisation. Each event
records its method (`manual` or `model:<id>`), and the history shows it. When no model is reachable,
the operator page says "Model unavailable … Nothing was saved" (HTTP 503) and the guest page keeps
working.

## How it works

![architecture](docs/architecture.svg)

1. **Extraction (AI only reads; tiers 2–3).** Claude Haiku 5.5 on Amazon Bedrock returns a JSON list of mentions
   (span / point / beyond / upto / road) using structured outputs. Each mention carries its evidence
   sentence in the original script, Hindi included. Every response is cached by input hash and
   never re-requested.
2. **Evidence validation (code).** After Unicode, quote, dash, digit and "4×4" normalisation, the
   evidence must be a substring of the advisory, and it must be a whole sentence or line, not a fragment
   (a fragment can drop a "not"). Place names must appear in their own evidence. Duplicates and
   conflicting duplicates are resolved towards the more cautious status. A sentence with more than one
   kind of status word is flagged `multi_claim` for the operator.
3. **Resolver (code).** Place names go through an alias table (English, Hindi, spelling variants) to a
   graph of 29 atomic road stretches. A span becomes a shortest path. "Beyond X" follows the road through
   X to its end or the next junction. "Up to X" implies closure beyond X, stored as `inferred` and
   shown differently. Unknown names are listed as UNMAPPED and never guessed.
4. **Event log and fold (code).** Status is never stored. Approved claims are appended as events
   (DynamoDB, conditional put). Status at time T is computed from events reported at or before T:
   newest wins, then the more authoritative source. Retractions are events too.
5. **Staleness (code).** Each status has a fresh window: 24 h for a closure, 7 days "until further
   orders", 30 days seasonal, 12 h for restrictions and "no closure reported". After that the stretch
   keeps its last status, marked OLD with its age. Nothing is hidden.

## Evaluation

**Stated plainly:** the reference labels are **AI-drafted, not human**. Claude labelled all 13
advisories from the text alone (`eval/labels.draft.jsonl`, committed before any model run and not changed
since). Susan's blind human labels (`scripts/label_page.py`) were not saved in time, so there is no
human–AI agreement (kappa) yet. The numbers below are agreement between two AIs, not accuracy against a human.

Model: **qwen2.5:7b** on the laptop through Strands Agents + Ollama (tier 2). Bedrock is quota-blocked.

| Metric (13 official advisories, AI-drafted reference labels) | Value |
|---|---|
| Edge-level status precision / recall | 59.4 % / 65.6 % |
| Restriction precision / recall | 88.0 % / 78.6 % |
| Status precision for "X to Y" spans | 96.0 % (48 of 50) |
| Mentions rejected by the evidence checks | 6 of 56 (10.7 %); none claimed text not in the advisory |
| UNMAPPED / open-ended / inferred / multi_claim | 20.0 % / 14.0 % / 4.3 % / 0.0 % |
| Hindi | 0 of 3 expected stretches found |
| Human–AI label agreement (Cohen's kappa) | not available (no human labels saved) |

Weak spots: whole-road mentions (16 % precise, because they spread to every stretch of the road) and
Hindi. Calibration found one false rejection (a quoted line), now fixed with tests. Full report and
misses: [eval/RESULTS.md](eval/RESULTS.md).

## Data

- **13 official advisories** (`data/advisories/`) from Lahaul & Spiti and Kullu district
  administrations: 8 from this winter, and 5 orders from 2024–2026 recovered from the Wayback Machine.
  Two are in Hindi. Each has its source PDF (or URL and sha256 when over 1 MB) and a sidecar in `data/raw/`.
- **Transcripts.** Claude transcribed the PDFs, and an independent Bedrock vision transcription was
  compared line by line (`scripts/transcribe_check.py`). Advisories where both agree are marked
  `double_verified`; differences are resolved by zooming into the page image. Susan spot-checks
  two at random. _(The Bedrock check is blocked by the quota, so all 13 are still `pending_human` until
  Susan confirms them by hand with `scripts/confirm.py`.)_
- **Road network** (`data/network.json`): 29 nodes and 29 stretches, each with a cited source
  (OpenStreetMap and official documents) and a confidence level.

## Limitations

- Low-confidence network items stay flagged ([data/NETWORK_REVIEW.md](data/NETWORK_REVIEW.md)): the
  order of Koksar and Kuthbihal near the north portal (Kuthbihal is mapped to Koksar), some intermediate
  nodes, and road numbering on the Gramphu–Koksar link (carries both NH-505 and NH-3).
- Places not in the network are reported as UNMAPPED, not resolved: Khadu/Kadhu Nallah, Kurched,
  Stingri, Commander Nala, Kukumseri, 15 Mile.
- Code cannot tell which status in a multi-status sentence belongs to which stretch. Those sentences
  are flagged `multi_claim` for the operator.
- There were few Hindi road orders in the archives (2 of 13), so the Hindi results are thin.
- **Bedrock quota.** The new account's Nova Lite quotas are 0, two of them not adjustable. Model
  extraction on AWS (tier 3) waits for AWS Support, and so does the model eval.
- **Local model (tier 2)** runs on the operator's laptop, not in the cloud, and a small model is
  weaker than the hosted ones. See eval/RESULTS.md for what it actually did.
- **No official feed.** Advisories are PDFs and scanned images on district websites. The operator
  brings them in by hand; nothing is scraped.
- **Transcripts are confirmed by a human.** Scanned advisories were transcribed and must be checked
  word by word before they are used.
- The Hindi status-keyword lists (`src/extract/status_words.py`) have not yet been reviewed by a
  native speaker.
- One operator, a shared token, no user accounts. No forecasts and no alerts.

## Run it

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m pytest -q
```
Whole pipeline offline (hand-written synthetic responses, no AWS):
```powershell
.venv\Scripts\python -m scripts.offline_pipeline
```
```powershell
.venv\Scripts\python -m scripts.serve_local --store out/offline/store
```
Then open http://127.0.0.1:8780 (guest) and http://127.0.0.1:8780/operator (token `local`).
Manual entry (tier 1) is section 1b of the operator page.

Local model (tier 2, optional; docs/CONTINGENCY.md): start Ollama with `scripts\ollama_serve.ps1`, then
run extraction with `$env:SNOWBOUND_MODEL_ID="ollama:qwen3:4b"`.

Deploy to AWS (ap-south-1): budgets, model check, second transcription, deploy and smoke test. It is
resumable, and `-Skip transcribe,extract` deploys without Bedrock:
```powershell
powershell -ExecutionPolicy Bypass -File scripts\go_live.ps1 -AlertEmail <your email>
```
Teardown (deletes the stack, tables and artifacts bucket):
```powershell
powershell -ExecutionPolicy Bypass -File scripts\teardown.ps1
```

AWS used: Bedrock (Claude Haiku 5.5 first, Amazon Nova as fallback), one Lambda with a Function URL, four on-demand DynamoDB tables,
an S3 bucket for deploy artifacts, CloudWatch Logs (3-day retention), one CloudWatch alarm. No VPC, no NAT, no API Gateway,
nothing billed per hour.

## Operations

- **CI:** GitHub Actions runs the whole test suite on every push and pull request
  ([.github/workflows/ci.yml](.github/workflows/ci.yml)). Tests never call AWS. `deploy.ps1` also
  refuses to deploy unless the tests pass locally.
- **Logs:** the Lambda writes one JSON line per request: `level`, `method`, `path`, `status`, `ms`,
  `request_id` and, on failure, `error`. Bodies and the operator token are never logged. To query:
  CloudWatch Logs Insights → `fields ts, status, path, error | filter level != "info" | sort ts desc`.
- **Alarm:** `snowbound-lambda-errors` fires when the Lambda raises an unhandled error within 5 minutes.
  It emails you if you deploy with `SNOWBOUND_ALARM_EMAIL` set (confirm the SNS email once). Free tier.
- **When the model is down:** if Bedrock refuses or times out, the operator gets a clear
  "Model unavailable … Nothing was saved" message (HTTP 503). The guest page keeps serving the last
  published state. Any advisory already extracted is served from the bundled cache.
- **Rollback:**
  - *Data:* retract the publish on the operator page. A retraction is an event, so nothing is deleted
    and the old state comes back.
  - *Code:* check out the previous commit and run `scripts\deploy.ps1`. CloudFormation also rolls a
    failed deploy back by itself.
- **Re-running go-live:** `go_live.ps1` records finished steps in `build\go_live.state`, so after a
  failure the same command resumes. Use `-Skip` / `-Redo <step>` to skip or repeat a step.
- **Teardown:** `scripts\teardown.ps1` deletes the stack, tables and artifacts bucket. The budgets
  ($0.01 and $5, credits not counted) stay until you close the account.

## Scaling notes (hackathon scale, stated honestly)

Built for one corridor, one operator, tens of advisories and a few hundred events.
- **Fold:** reads the whole event log on every request (a DynamoDB Scan). That's fine at this size.
  At scale: query by edge (the table is already keyed `edge_id` + `reported_at#event_id`), and cache a
  snapshot per publish.
- **Publish is idempotent:** approving the same advisory again writes no duplicate events (the same
  claim already live is skipped and counted as `duplicates_skipped`). After a retraction, republishing
  writes the events again. This is a read-then-write check, safe for one operator. Many concurrent
  operators would need a conditional write on a claim key.
- **Guest page:** server-rendered HTML under 100 KB with a 60 s cache header. Under real load, put
  CloudFront in front, or write a static snapshot on each publish.
- **Model calls:** one per new advisory, cached by input hash, never repeated for the same text.

## AI tools used

- **Claude Code (Claude Opus 5.5)** wrote most of the code and tests under Susan's direction: the
  extraction prompt, evidence validation, resolver, fold, staleness, API, pages, deploy scripts and
  eval harness. It also searched official sites and the Wayback Machine for advisories, transcribed
  the advisory PDFs, proposed the road network with cited sources, wrote a second, independent set of
  labels from the text (used only for the agreement check; the eval uses Susan's blind labels) and
  drafted these docs. Design decisions are logged in
  [DECISIONS.md](DECISIONS.md).
- **Claude Haiku 5.5 / Amazon Nova on Amazon Bedrock** are the runtime extraction models (tier 3), and
  a Bedrock vision model does the second transcription. Both are blocked for now by the new-account quota.
  Nova Lite answered one synthetic test call before the block.
- **Local open-source models through Strands Agents + Ollama** (tier 2): qwen3:4b and qwen2.5:7b were
  tested; qwen2.5:7b with a local-only worked example read all 13 advisories for the results (eval/RESULTS.md).
- **Claude (this session) also drafted the reference labels** used for scoring, from the advisory text
  alone, before any model run. They are not human labels, and the README and RESULTS say so.
- None of these models decides a status; deterministic, tested code does.
