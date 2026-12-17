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
