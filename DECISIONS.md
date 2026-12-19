# Decisions log

Format: date (IST) · decision · reason · alternatives rejected. Newest at the bottom.
"Owner-approved" means Susan confirmed it in chat.

## Dec 17

- **Bedrock via `AnthropicBedrockMantle` in ap-south-1 (Global endpoint).** Claude in Amazon Bedrock is
  served in Mumbai, so no us-east-1 fallback. Rejected: boto3 Converse (more glue code, no Pydantic
  structured output helper).
- **Default model Claude Haiku 5.5 (`anthropic.claude-haiku-5-5`), env override.** Owner-approved.
- **No temperature parameter.** Haiku 5.5 rejects non-default sampling values with a 400.
  Repeatability comes from structured outputs + deterministic validation. Owner-approved.
- **Evidence must be a whole sentence or line.** A substring can drop a negation
  ("not closed beyond X" → "closed beyond X"). Rejected: substring-only check.
- **Place names must appear in their own evidence; no transliteration.** Catches real sentences
  attached to the wrong stretch. Rejected: fuzzy/transliterated matching (a guess).
- **Conflicting duplicates keep the more warning status, flagged.** Follows "when in doubt, warn more".
- **"since …" keeps reported_at = published_at; start goes to `effective_from`, display only.**
  Otherwise an older 08:00 "open" report beats a fresh 10:00 "closed since morning". Owner-approved.
- **Date without a year → whichever of this/last year is nearer the publish date.** "20 Jan" in a
  5 Jan advisory is a future date (ignored), "30 Dec" in a 2 Jan advisory is last year.
- **IST as fixed +05:30 offset.** India has no DST; avoids a tz database dependency on Windows.
- **"beyond" walks monotonically away from its reference point.** Prevents wrapping round a loop
  (Rohtang route + tunnel route form a cycle) back to the origin.
- **Retractions apply to the time slider at every T.** The slider shows today's best knowledge of
  moment T. Rejected: bitemporal replay (past ingests would make the slider show nothing).
- **Fold tie-break: reported_at, source authority, recorded_at, event_id.** A total order, so the
  state never depends on input order.
- **Synthetic fixtures only in tests** (fictional places Alpha…Yankee). No real geography until the
  owner verifies it.
- **Own git repo in D:\snowbound.** D:\ itself is a git repo owned by SYSTEM.

## Dec 18

- **Seasonal CLOSED stays fresh 720 h; until_further_orders 168 h.** Owner-approved. Seasonal closures
  display as "Seasonal closure, announced <date>".
- **All guest wording lives in `src/state/display.py`, with a test that "safe"/"open" never appear.**
  Source free text (restriction "other") is shown in quotes as the source's words.
- **Events carry `publisher`** so guest lines can say "per Lahaul-Spiti Police" instead of a type code.
- **multi_claim is a flag, never a rejection.** Owner-approved. Triggered by status keywords of more
  than one kind in the evidence, or the same evidence used with different statuses. "close" and
  "block" are deliberately not keywords ("close to X", "Lahaul block").
- **Advisories carry `review_status` (pending_human | confirmed); extraction skips pending unless
  `--include-pending`, eval only reads confirmed.** Follows the rule that nothing unconfirmed is evaluated.
- **First advisories come from official district PDFs (hplahaulspiti.nic.in), transcribed by Claude
  from an on-screen render.** The PDFs are images; downloading them needs Susan's OK. Each record says
  it is an excerpt and must be checked word by word. Rejected: rewriting news summaries.
- **News-quoted official text stays in data/advisories_local/ (gitignored)**; the public repo gets only
  official wording plus URLs/metadata for news items. Copyright.

## Dec 18

- **Downloaded the 4 district PDFs to data/raw/ (owner-approved), with sidecar JSON (URL, listing page,
  download time, sha256).** All are scanned images with no text layer. Re-checking the transcripts at
  200 dpi found 3 small errors (two added full stops, one Hindi verb form). All fixed and noted per file.
- **Check page = static HTML (scripts/check_page.py), confirm = scripts/confirm.py.** No server needed;
  word-level diff appears automatically once a model transcript exists. Rejected: a local web app.
- **Response cache keyed on sha256(model, system prompt, user message, output schema).** Same input is
  never sent twice; cached calls are not logged as cost. Rejected: caching by advisory id (stale after edits).
- **Fallback model: Amazon Nova Lite (`apac.amazon.nova-lite-v1:0`) via the Converse API, used only when
  Bedrock refuses the main model (access errors).** Owner-requested. Nova gets the JSON schema in the
  system prompt; its output goes through the same parser and evidence validation. Other errors (cut-off,
  refusal, timeout) do not trigger fallback, so a bad answer is never silently swapped. Model ID unverified.
- **PyMuPDF added for rendering PDFs (data prep only).** Rejected: pdf2image (needs Poppler on Windows).
- **Kullu order downloaded too (same official CDN, owner asked for Kullu orders).** Only one Kullu notice
  is on the corridor (Rohtang road beyond Gulaba). Its OCR text layer is unreliable ("Anit", "o9"), so
  the transcript was made from the image, not the text layer.
- **Advisory ids and published_at follow the document's own date, not the listing date** (4 Dec listing,
  document dated 05-12-2026). Date-only documents get 00:00 IST and a "confirm" note.
- **A no-claim advisory (5 Dec, Hindi) is kept on purpose** as a check that the model invents nothing.
- **Network proposal from OpenStreetMap (Nominatim + Overpass) and the official reports.** Each node/edge
  has a source and confidence. ATNP is the north end of the OSM 'Atal Tunnel' way (no named node).
  Pass nodes are named plainly (Rohtang, Kunzum, Baralacha) so "Rohtang Pass" resolves to the feature;
  otherwise node and feature names collide in the alias table. Not used by code until confirmed.
- **Alias `seen_in` lists are computed from the advisory texts**, not typed by hand (a test checks every
  cited advisory exists). Unlocated names (Khadu/Kadhu Nallah, Kurched, Kuthbihal) are listed as
  `unresolved`, not guessed.
- **Open question for Susan: should "beyond X" stop at the end of the road the advisory names?** With
  the proposal, "beyond Gulaba" (Rohtang Road) also covers NH-505 to Sumdo. Conservative today, but it
  will cost precision in the eval. Not changed without an answer.

## Dec 18 (autopilot, owner-approved rules)

- **"beyond X" follows the road through X and stops at the road's end or the next junction** (owner
  decision). Road = the one named in the mention, else the road of the edge arriving at X. Junction =
  node with 3+ edges; the edge into it is included. Four resolver tests encoded the old "to the end of the
  branch" rule; their expected values were updated to the owner's new rule (not weakened: same
  assertions, new spec) and 3 tests were added (named road, junction stop, two-road edge).
- **Edges can carry two roads (`also_roads`).** GRAMPHU__KOKSAR and KOKSAR__ATNP carry NH505 + NH3: the
  owner decided Gramphu–Koksar carries both, and the district reports list "Koksar to Darcha" (which runs
  over Koksar–ATNP) under NH-003, so the same applies to Koksar–ATNP.
- **Network promoted** to data/network.json and data/aliases.json (owner-approved). Kuthbihal → KOKSAR alias, low confidence.
- **5 past-winter orders from the Wayback Machine** (Kullu 2024-02-01, 2024-03-28, 2025-12-19, 2026-01-02;
  L&S 2024-02-09). Found via the CDX index of each district's CDN; only small winter PDFs were checked.
  One PDF is 10 MB: kept locally, gitignored, URL + sha256 in its sidecar. Hindi target (5) not met: no
  Hindi road orders in the archives.
- **One Lambda serves everything** (guest HTML server-rendered from the event log, operator page, JSON
  API) behind a Function URL; no Amplify, no S3 website, no API Gateway. Fewer moving parts and the
  guest page works without JS. The "snapshot" is the server-rendered HTML (cached 60 s).
- **DynamoDB items store their payload as one JSON string** (no Decimal conversion, same shape as the
  local store). Events use a conditional put so the log is append-only in the database too.
- **Deploy without SAM CLI or Docker**: Linux wheels via `pip --platform manylinux2014_x86_64`, then
  `aws cloudformation package/deploy` (the SAM transform runs in CloudFormation).
- **Operator token** generated into .env (gitignored) by deploy.ps1; passed as a NoEcho parameter.
- **double_verified** review status (owner instruction): saved transcript (by Claude from the image)
  and an independent Bedrock vision transcription agree on every saved line. Counted like confirmed.
- **Blind human labels for the eval (owner decision, 18 Dec)**: `scripts.label_page` is blind by default
  (no drafts, no banner, no prefill); `--no-blind` exists but its rows are marked `blind: false` and
  `eval.run_eval` skips them. Claude's text-only labels stay in `eval/labels.draft.jsonl` and are used
  only for `eval.agreement` (per-field agreement + Cohen's kappa for status, written into RESULTS.md).
  Agreement unit: every (advisory, edge) either annotator labelled; a missing edge counts as "none".
- **go_live.ps1 Free-plan guard**: reads `freetier get-account-plan-state`; stops if not FREE; if it
  can't read the plan, asks Susan to confirm from the console. Inline IAM policy in docs/iam-inline-policy.json.
- **18 Dec, Bedrock fallbacks**: Claude Haiku 5.5 gave 404 on Mantle in ap-south-1 for this Free-plan account.
  Extraction falls back to Nova Lite (Converse). Transcription now tries Claude, then Nova Pro, then Nova Lite;
  a refused model is skipped for the rest of the run, and any model's cached answer is reused.
  Nova Pro vs Lite for extraction is chosen by `scripts.compare_models`: lowest evidence-rejection rate,
  then lowest multi_claim rate, then most accepted mentions. This compares validation outcomes, not accuracy.
  Claude stays first in both chains.
- **18 Dec, multi_claim calibration**: one "open" word plus restriction words ("open for 4x4 with chains
  only") is a single RESTRICTED claim. This holds only when the sentence has no closure word, exactly one
  "open", and the mention itself carries the restriction (status restricted, or open with restriction or
  time window). Otherwise the mention is still flagged. Regression tests are in tests/test_multi_claim.py.
- **18 Dec, go_live resumable**: build/go_live.state records finished steps; -Skip / -Redo.
  On the account-wide Bedrock block, deploy went ahead with -Skip transcribe,extract.
- **18 Dec, Bedrock diagnosis** (docs/BEDROCK_STATUS.md): every model and ID, in-region and apac.,
  returns HTTP 400 ValidationException "Operation not allowed". IAM has AmazonBedrockFullAccess, and
  model availability says authorizationStatus NOT_AUTHORIZED. Not IAM, not throttling (no 429), not a
  wrong ID. Treated as an account-level block: Susan opens a free Account-and-billing support case
  (text in the doc). Deploy went ahead without Bedrock.
- **18 Dec, contingency** (docs/CONTINGENCY.md): Option A is live (operator draft returns 503 "Model
  unavailable … Nothing was saved"; guest page unaffected). Option B (Strands + Ollama local model,
  labelled as such) is written up only and runs on Susan's "go B".
- **18 Dec, idempotent publish**: approve skips claims already live from an earlier publish of the same
  advisory (key: advisory, edge, status, restriction, time window, reported_at, evidence, inferred).
  Retracted publishes don't count. Recorded as duplicates_skipped on the publish.
- **18 Dec, ops**: one JSON log line per request (no bodies or tokens); unexpected errors are logged and
  re-raised so the Lambda Errors metric sees them; alarm snowbound-lambda-errors (SNS email only if
  AlarmEmail is given); GitHub Actions CI runs pytest; pytest.ini testpaths = tests.
- **18 Dec, root cause**: new-account Nova Lite quotas in ap-south-1 are 0. L-89F8391A (cross-region RPM)
  and L-45E0AD92 (max tokens/day) are not adjustable; the TPM increase was requested and a support case
  opened (Susan).
- **18 Dec, contingency B prepared**: qwen3:4b (2.5 GB) chosen by hardware (4 GB VRAM, little free RAM);
  portable Ollama v0.40.24 on D:; Strands `OllamaModel.structured_output` (Agent.structured_output is
  deprecated); local answers go through the identical validation; tests use a fake Strands. Extraction
  waits for Susan's "go B" (decision Sat 19 Dec, 10:00 IST).
- **18 Dec, 22:26, tier 2 outcome**: per the "finish tonight" plan (max 2 attempts), attempt 1 qwen3:4b
  with thinking on gave an empty answer (592 s); attempt 2 qwen2.5:7b (4.7 GB) returned both sentences but
  empty place fields, so the shape check rejected both. Stopped there; no extraction on real advisories,
  no calibration change (correct rejections). Recorded in eval/RESULTS.md.
- **18 Dec, slider fix**: the live guest slider started at the smoke test's time, because time_range read
  all events. It now reads live events only (regression test). Smoke events stay a separate set.
- **18 Dec, 22:39, tier 2 attempt 3 (Susan's final approval)**: local-only prompt (Claude prompt + one
  synthetic worked example, places not from the test) and local-only schema (place fields required per
  kind) in src/extract/local_contract.py; converted back to the normal contract before validation.
  Claude/Nova prompt, schema and cache keys unchanged (test). qwen2.5:7b: 2/2 synthetic claims accepted.
  Real advisories wait for Susan's confirmation; then cached extraction, calibration, eval.
- **18 Dec, 23:30, eval reference = AI-drafted labels (Susan: "u do urself ... i dont have time")**:
  Susan's 4 blind labels never reached disk (labels.jsonl empty, label server held 0). Scored qwen2.5:7b
  on all 13 confirmed advisories against eval/labels.draft.jsonl (Claude, from text only, committed
  14:05, before any model run, unchanged since). Every place the numbers appear says they are
  AI-drafted, not human; no kappa claimed. Calibration: 1 false partial_sentence (quoted line) fixed
  with tests; 5 other rejections judged correct.
- **19 Dec, prepared drafts from reference labels (Susan asked)**: manual entry gained "closed beyond X"
  (accepted only when the chosen stretches equal the resolver's beyond-X result). Kullu Manali–Gulaba
  NO_CLOSURE_REPORTED left out: its label was marked CHECK and the less cautious reading is not prepared.
  duration_text copied verbatim where the line says "till further orders". Nothing published.
