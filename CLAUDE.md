# Snowbound — project brief (v2)

Team: Snowtrace (2 people). Event: WeMakeDevs × AWS Winter Hacks, Dec 17–20, 2026.
Internal deadline: Sun Dec 20, 22:00 IST (form closes at midnight).
No code written before Dec 17 08:00 IST may be used. Planning and data collection are fine.

## 1. What we are building

Snowbound turns official road advisories for the Manali–Lahaul–Spiti corridor into a sourced,
time-aware status for every road stretch.

Pitch: "A road-status page can carry forward old statuses without telling you. Snowbound shows the
source and age of every stretch, and marks old information as old."

Who uses it: one operator (a Manali taxi operator or homestay) updates it from the advisories they
already receive; every guest gets a read-only link.

Judged on: idea and impact, built on AWS, usability, a working build, and a 3-minute video (no live
demo). A small thing that works beats a big thing that almost works.

## 2. Core design principles

- **The AI only reads.** Models transcribe and extract. Plain, tested code decides every status.
- **Every claim needs evidence.** Every extracted claim carries the exact source sentence, and code
  checks that sentence is really in the source.
- **Event sourcing.** Status is never stored and edited. We store an append-only log of events, and
  status at any time T is computed by folding events with `reported_at <= T`. That gives the time
  slider, the audit trail and corrections for free.
- **Never say "safe" or "open".** The best the system can say is
  "No closure reported since <time>, per <source>".
- **Inference is visible.** Anything read between the lines (e.g. "restored up to Solang" implying
  closure beyond Solang) is stored as `inferred: true`, shown differently, and needs operator approval.
- **When in doubt, be conservative.** If a mention is ambiguous, choose the reading that warns more,
  flag it, and let the operator narrow it in review.

## 3. Data first (humans collect; Claude never invents data)

`data/advisories/<id>.json`, one file per real advisory:

```json
{
  "id": "2026-12-05_lsp_police_01",
  "source_type": "police_post | district_admin | pwd | bro | news_report",
  "publisher": "Lahaul-Spiti Police",
  "source_url": "https://...",
  "published_at": "2026-12-05T09:30:00+05:30",
  "language": "en | hi | mixed",
  "raw_text": "...",
  "image_path": null,
  "collected_by": "susan",
  "notes": ""
}
```

- Target: 30–50 advisories from past winters plus this week. Include Hindi/Hinglish ones.
- If an advisory is an image, keep the image. The transcript step (section 6) produces `raw_text`.
- Claude must never write, paraphrase or "fill in" advisory text, dates, publishers or URLs.
- Files whose name starts with `_` (e.g. `_template.json`) are templates and are skipped by loaders.

## 4. Road network: atomic, non-overlapping edges

Graph in `data/network.json`. Status lives only on edges. Every edge is atomic: no edge contains
another edge, and no two edges overlap. Routes like "Manali to Keylong" are never stored; they are
resolved by path search over edges.

```json
{
  "nodes": [{ "id": "MANALI", "name": "Manali", "lat": null, "lon": null }],
  "edges": [{ "id": "MANALI__PALCHAN", "a": "MANALI", "b": "PALCHAN", "road": "NH-03" }],
  "features": [{ "id": "ATAL_TUNNEL", "name": "Atal Tunnel", "edges": ["ATSP__ATNP"] }],
  "origin": "MANALI"
}
```

Draft nodes. A human must verify order and connections against a map before use; Claude must not
assert geography:

- NH-03 main line: Manali → Palchan → Solang Nallah → Dhundi → Atal Tunnel South Portal (ATSP) →
  Atal Tunnel North Portal (ATNP) → Sissu → Tandi → Keylong → Jispa → Darcha → Sarchu
- Rohtang route: Palchan → Marhi → Rohtang Pass → Gramphu
- North-portal link to Gramphu: ATNP → (Kuthbihal / Koksar, order to be verified) → Gramphu
- NH-505 (Spiti): Gramphu → Chhatru → Batal → Kunzum Pass → Lossar
- Branches: Darcha → Shinkula; Tandi → Udaipur

`features` map named places that are not plain nodes (Atal Tunnel, Rohtang Pass, Kunzum Pass,
Baralacha) to the edges they cover.

`data/aliases.json` maps every spelling to a node or feature ID, including Hindi:
"Gramphoo" → GRAMPHU, "Kokser" → KOKSAR, "North Portal" → ATNP, "मनाली" → MANALI,
"अटल टनल" → ATAL_TUNNEL. New aliases learned from the operator are stored in DynamoDB with who and
when (section 10).

## 5. Extraction contract v2

The model returns a JSON list of mentions. Each mention:

| Field | Type | Meaning |
|---|---|---|
| kind | span \| point \| beyond \| upto \| road | Shape of the mention |
| from, to | string \| null | Places as written in the text (span) |
| place | string \| null | The single place (point, beyond, upto) |
| direction_hint | string \| null | e.g. "towards Keylong", "beyond Darcha", "from Manali side" |
| road | string \| null | Road named in the text, e.g. "NH-3", "Manali-Leh highway" |
| status | closed \| restricted \| open | As stated in the text |
| restriction | object \| null | `{ "vehicle": "4x4" \| "4x4_chains" \| "emergency_only" \| null, "one_way": bool \| null, "other": string \| null }` |
| time_window | string \| null | e.g. "10 AM to 2 PM" |
| duration_text | string \| null | e.g. "until further orders", "for the winter season" |
| time_text | string \| null | Any time phrase as written ("today", "since morning", "5 Dec") |
| evidence | string | The exact sentence used, in the original language |

Prompt rules: use only what the text says; null when not stated; never guess; handle English, Hindi
and Hinglish; keep evidence in the original script. One sentence may yield several mentions.

Validation in code (not AI):
- Normalise whitespace, quote marks, dashes, Devanagari digits, "4X4/4×4" and Unicode (NFC) on both
  sides, then require evidence (≥ 10 chars) to be a substring of the advisory text. Reject otherwise
  and log it (`rejected_evidence`).
- Evidence must be a whole sentence or line in the source, not a fragment (`partial_sentence`):
  a fragment can drop a negation ("not closed beyond X" → "closed beyond X").
- Evidence must say more than its place names (`rejected_evidence`).
- Reject mentions whose kind and fields don't match (`shape`), and items that break the schema,
  including unknown fields (`schema`).
- Reject mentions whose place names (from/to/place) do not appear in their own evidence
  (`place_not_in_evidence`). Place names must be in the script of the evidence; no transliteration.
- Same evidence + same kind + same places: drop exact duplicates (`duplicate`); if statuses conflict,
  keep the one that warns more, flag it `conflicting_duplicate`, reject the rest.
- `multi_claim` (flag, never a rejection): the evidence contains status keywords of more than one
  kind (closed / open / restricted, English + Hindi, `src/extract/status_words.py`), or another
  accepted mention uses the same evidence with a different status. Sent to operator review with the
  keywords highlighted. This is how the known limit (code cannot pair statuses to stretches inside
  one sentence) is handled; eval reports the multi_claim rate.
- No temperature is sent: Claude Haiku 5.5 rejects non-default sampling values. Structured outputs +
  this validation give the repeatability.
- `extract.py --dry-run` replays a saved raw response (every live run saves one) without AWS.

## 6. Image advisories: two steps

1. A multimodal Bedrock model transcribes the image to text (same language, no translation).
2. The operator confirms or corrects the transcript. The confirmed transcript becomes `raw_text`, and
   normal extraction plus the evidence check run on it. Textract is not used unless this fails.

## 7. Time handling

- Every advisory has `published_at` (IST), entered or confirmed by the operator at ingest.
- `reported_at` for each event comes from `time_text`, resolved relative to `published_at`, in IST
  (fixed +05:30). It is when the information was true *as reported*, never after published_at.
  - no time phrase, "today", a same-day date → published_at.
  - "since morning" / "since yesterday" / "since <date>" → reported_at = published_at, and the start
    goes in `effective_from` (morning = 06:00). [Changed from v2, which set reported_at = 06:00: that
    let an older 08:00 "open" report beat a fresh 10:00 "closed since morning" report.]
  - "yesterday" or an explicit earlier date (no "since") → 00:00 IST of that date (date-only), or
    that date + clock time if given.
  - a clock time today → that time, unless it is after published_at.
  - future dates, and ambiguous words like "kal" (yesterday/tomorrow) → published_at.
  - a date without a year → this or last year, whichever is nearer the publish date.
- Always store `time_text` and the resolution rule used (`time_rule`), so the UI can show
  "time inferred from publish time".

## 8. Resolver (deterministic, fully tested)

Input: validated mentions, the network, the aliases. Output: proposed events per edge.

1. Resolve names via aliases → node/feature IDs. Unknown name → UNMAPPED, sent for operator review.
   Never guess.
2. Map a mention to edges:
   - `span(from, to)` → shortest path between the two nodes → all edges on the path. If several paths
     exist and `road` is given, keep paths on that road; otherwise flag `ambiguous`.
   - `point(place)` → the feature's edges if it is a feature. A plain node → flag for review; never
     spread to all incident edges silently.
   - `beyond(place)` → edges going away from origin past the place. Direction from `direction_hint`
     if given, else away from origin. It follows the road through the place (the road named in the
     mention, else the road it is reached on) and stops at that road's end or the next junction
     (owner decision, 18 Dec); flagged `open_ended`. The inferred part of `upto` uses the same walk.
     An edge may carry two road numbers (`also_roads`, e.g. Gramphu–Koksar: NH-505 and NH-003).
   - `upto(place)` with open or restricted → stated claim covers origin…place (or X…place for
     "from X side"). Implied claim covers edges beyond the place as closed, with `inferred: true`,
     needing operator approval. `upto` with closed implies nothing.
   - `road(name)` → all edges with that road ID, flagged `broad`.
   - Status mapping: `open` + a restriction or time window → RESTRICTED; `closed` + a time window
     → RESTRICTED (a timed closure is a restriction).
   - "beyond" walks only to nodes farther away (from the origin, from X in "from X side", or from the
     place itself along the path "towards Y"), so it never wraps round a loop back to the start.
   - Features: a feature may have a `node`; without one it cannot be a span endpoint
     (`feature_endpoint`, operator review) and "beyond" it is measured from its far end
     (`feature_anchor`).
   - Direction hints understood: "towards X", "X ki taraf/or", "X की ओर/तरफ" (toward);
     "from X side", "X side se", "X ki taraf se", "X की तरफ से" (away from). Anything else →
     `direction_unresolved`, fall back to away-from-origin.
   - Other flags: `road_unmapped`, `road_mismatch`, `no_path`, `nothing_beyond`.
3. Create events: `{event_id, edge_id, status, restriction, time_window, duration_class, reported_at,
   advisory_id, source_type, evidence, inferred, flags, publish_id}`.
4. Fold rule (status at time T): events with `reported_at <= T` for the edge; newest `reported_at`
   wins. Tie → more authoritative source (district_admin = police > pwd = bro > news_report), then a
   later publish. Corrections and retractions are events too; nothing is deleted or edited.
   Retractions apply to the slider at every T (the slider shows best current knowledge of time T).
5. Absence is not evidence. An edge not mentioned in a new advisory keeps its last event.

## 9. Staleness: fade, never hide

Config in `data/staleness.json`, per status and duration class:

| Status | Duration class | Fresh for |
|---|---|---|
| CLOSED | seasonal ("for the winter season") | 30 days (720 h) |
| CLOSED | until_further_orders | 7 days (168 h) |
| CLOSED | normal | 24 h |
| RESTRICTED | any | 12 h |
| NO_CLOSURE_REPORTED | any | 12 h |

- Past its fresh window, a stretch still shows its last known status, faded, with its age:
  "CLOSED as of Tue 09:00 (30 h old, may have changed)".
- Display text (`src/state/display.py`, the only place guest wording is produced):
  - CLOSED seasonal: "Seasonal closure, announced <date>, per <publisher>".
  - CLOSED: "Closed as of <time>, per <publisher>".
  - RESTRICTED: "Restricted (<restriction>) as of <time>, per <publisher>".
  - NO_CLOSURE_REPORTED: "No closure reported since <time>, per <publisher>".
  - `effective_from` is display only: "since about 06:00 (per 10:00 report)".
  - Stale: the same line plus "(<age> old, may have changed)".
  - UNKNOWN: "No information".
  The words "safe" and "open" never appear in guest wording (a test enforces it).
- UNKNOWN is shown only when an edge has no events at all.
- `duration_class` is derived in code from `duration_text` using a fixed keyword list (English + Hindi).

## 10. Operator flow

1. Paste text (or upload an image → confirm the transcript), set or confirm `published_at` and source.
2. Extract → validate evidence → resolve.
3. Diff review: per edge, "Sissu–Tandi: CLOSED → RESTRICTED (4x4 + chains)", with evidence, flags
   (inferred, open_ended, ambiguous, broad, multi_claim) and the UNMAPPED list. multi_claim
   mentions show their evidence with the status keywords highlighted.
4. One-click alias fix for UNMAPPED names (stored, then re-resolve). AI is not re-asked.
5. Approve → events written under one `publish_id`. A publish can be retracted (a retraction event).

## 11. Guest view (mobile-first, slow networks)

- Plain HTML + small vanilla JS, under 100 KB, works on 2G/3G. Snapshot HTML first, JS optional
  (static Amplify cannot server-render: publish writes a snapshot, or a Lambda returns HTML).
- Corridor strip: each edge shows status, restriction, source, time and age. Faded when stale.
- Tap an edge → its history with evidence sentences.
- Time slider (`as_of`): the same fold, with a different T.
- WhatsApp share: "copy as text" with sources and times; Open Graph tags for link previews.
- Footer: "Shows what officials last published. Not a safety guarantee. Check with local police
  before travelling."

## 12. Architecture (minimal)

- Python 3.12, AWS SAM, region ap-south-1.
- Bedrock: Claude in Amazon Bedrock (`bedrock-mantle`) is available in ap-south-1 via the Global
  endpoint, so no us-east-1 fallback is needed. Default model `anthropic.claude-haiku-5-5`; env
  `SNOWBOUND_MODEL_ID` overrides it. 60 s timeout, one SDK retry with backoff, per-call token log in
  `out/extract/calls.jsonl` (cost only if `SNOWBOUND_PRICE_*_PER_MTOK` are set from the pricing page).
- Hour-1 check: Bedrock model access enabled and the model ID confirmed with one real call.
- S3: raw advisories and images as received.
- Lambda (Function URLs, no API Gateway). Prefer few functions with routing over many.
- DynamoDB: advisories, events (PK edge_id, SK reported_at#event_id), publishes, aliases.
- Frontend: Amplify Hosting (static).
- No auth beyond a shared operator token for the demo (never committed). No alerts or forecasts.
- Budget alert at $5 on the account.

## 13. Evaluation (the differentiator; numbers go in the README and video)

- `eval/labels.jsonl`: per advisory, the expected edge-level outcome (edge, status, restriction),
  hand-labelled by humans from the raw text, written before looking at model output.
- `eval/run_eval.py` reports: edge-level precision/recall for status and restriction; evidence
  rejection rate; UNMAPPED, inferred, open-ended and multi_claim rates; breakdown by language and mention kind;
  a list of every miss with its evidence sentence.
- Hard cases must be in the set: spelling variants, Hindi, "4x4 with chains", time windows,
  "until further orders", beyond/upto/point mentions, and old reports.

## 14. Tests (pytest)

Evidence validation (Unicode, quotes, whitespace, Hindi substrings); resolver (one test per kind,
ambiguous paths, conservative beyond, inferred upto); fold (determinism, insertion-order independence,
tie-breaking); staleness (each config row, fading vs UNKNOWN); time resolution (today, since morning,
missing → published_at, IST boundaries).

## 15. Repo layout

```
snowbound/
  CLAUDE.md  README.md  template.yaml  requirements.txt
  src/common/        # models, normalisation, config loading
  src/extract/       # prompt, Bedrock call, evidence validation
  src/transcribe/    # image → text
  src/resolve/       # aliases, graph, path search, mention→edges, events
  src/state/         # fold, staleness, as_of, history
  src/api/           # Lambda handlers
  data/network.json  data/aliases.json  data/staleness.json  data/advisories/
  eval/labels.jsonl  eval/run_eval.py
  web/guest/  web/operator/
  tests/
```

## 16. Build order (stop after each step for a human to test)

1. Hour 1: Bedrock access confirmed; local extraction on 2 real advisories; evidence validation.
2. network.json (human-verified), aliases.json, resolver + fold + staleness, with the full test suite.
3. Eval harness on the labelled set; first numbers.
4. SAM deploy: S3, Lambdas, DynamoDB. Operator flow with diff review and alias fix.
5. Guest view with corridor strip, history, time slider and WhatsApp share.
6. Image transcription (only if 1–5 are solid by Saturday 12:00).
7. Polish, README (architecture, eval numbers, limitations, "AI tools used"), demo script.

## 17. Team ownership

- Susan: src/extract, src/resolve, src/state, eval/, data/ schemas, tests for these.
- Partner: template.yaml, src/api, web/, deployment, video edit. Adjust as agreed.
- Don't edit the other person's folders in parallel sessions without telling them.

## 18. Working rules for Claude

- Follow the build order and stop after each step.
- Run locally first. Deploy only when told to.
- Never invent advisory data, geography, dates, metrics or user feedback. Ask instead.
- Keep code small and readable: type hints, small pure functions, docstrings.
- Warn before using anything outside the free tier.
- Keep README.md "AI tools used" up to date (required by the rules).

## 19. Video plan (3 minutes)

1. A real, cited news report of tourists stranded in snow (20 s).
2. The problem: road-status pages carry old statuses forward without saying so.
3. Operator pastes a real advisory → evidence checked → diff review → publish.
4. Guest link on a phone: the strip, the history, faded stale entries.
5. Time slider replaying a real snowfall week.
6. Eval numbers, including the evidence-rejection rate.
7. AWS architecture slide; the "never safe" principle.
