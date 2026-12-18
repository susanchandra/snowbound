# Results

**Headline (18 Dec 2026, 23:30 IST):** on 13 real official advisories, the local model qwen2.5:7b
(Strands + Ollama) scored **status precision 59.4 %, recall 65.6 %** and **restriction precision 88.0 %,
recall 78.6 %**, measured against reference labels drafted by Claude from the advisory text alone (committed 18 Dec 14:05, before any model run; not checked by a human).
Span claims ("X to Y") were 96 % precise. Whole-road claims (6 of 37) and Hindi (0 of 3) are the weak spots.

**Read this first.** These are **not** human labels. Susan's blind labels were not saved in time
(eval/labels.jsonl is empty), so the reference is the AI-drafted set. That means:
- the numbers measure agreement between two AIs (the drafting model and qwen2.5:7b), not accuracy
  against a human;
- **no human–AI agreement (Cohen's kappa) exists**, and none is quoted;
- the drafts were not changed after the model ran, so they are independent of its output.
Bedrock (Claude Haiku 5.5 / Nova Lite) results don't exist yet: its quota is 0.

## Local model on real advisories (tier 2)

Model `ollama:qwen2.5:7b` with the local-only prompt and schema (attempt 3 below), on the operator's
laptop (RTX 3050 4 GB). 13 confirmed advisories (11 English, 2 Hindi), 1,297 s in total, $0, no errors.
Report: `out/eval/report_qwen_vs_ai_labels.json` (not committed; reproduce with the commands below).

| Metric (13 advisories, AI-drafted reference labels) | Value |
|---|---|
| Model mentions | 56 |
| Rejected by the code checks (any rule) | 6 of 56 (10.7 %): partial_sentence 4, place_not_in_evidence 2 |
| Rejected as not in the source text (`rejected_evidence`) | 0 % |
| Edge-level status: precision / recall | **59.4 %** (63/106) / **65.6 %** (63/96) |
| Restriction: precision / recall | **88.0 %** (22/25) / **78.6 %** (22/28) |
| Status precision by mention kind | span 96.0 % (48/50) · beyond 69.2 % (9/13) · road 16.2 % (6/37) · upto 0 % (0/6) |
| Status by language | English P 59.4 % / R 67.7 % · Hindi: 0 of 3 expected stretches found |
| UNMAPPED / open-ended / inferred / multi_claim | 20.0 % / 14.0 % / 4.3 % / 0.0 % |
| Misses (listed with evidence in the report) | 57 |

What the numbers say:
- **The checks did their job.** No mention claimed text that isn't in the advisory. Every rejection was
  a real fragment or a renamed place ("Rohtang Pass" where the text says "Rohtang"), except one.
- **Most false positives are "road" mentions.** A whole-road claim maps to every stretch of that road
  (flagged `broad` for the operator), so one loose sentence becomes many wrong stretches.
- **Hindi is not handled yet** by this model: it found nothing in the Hindi stretches.

### Calibration (per-rule rejections; only false rejections fixed)
| Rule | Rejections | Verdict |
|---|---|---|
| partial_sentence | 5 → 4 | 4 correct (the model cut off "It is further ordered that …"). **1 false**: the source line is the whole sentence inside quote marks and the model left out only the quotes. Fixed: an opening quote at a line or sentence start now counts as a start; a quote mid-sentence still does not. Two regression tests. |
| place_not_in_evidence | 2 | Both correct ("Rohtang Pass" vs "Rohtang" in the text). |
After the fix the recovered claim (a bridge "at 15 Mile, Manali") is UNMAPPED, because it isn't in the
network, so precision and recall are unchanged.

Reproduce (Ollama running, `scripts\ollama_serve.ps1`; cached, so no model calls on a rerun):
```powershell
$env:SNOWBOUND_MODEL_ID="ollama:qwen2.5:7b"
.venv\Scripts\python -m src.extract.extract --out out/extract_qwen2.5_7b data/advisories/2*.json
.venv\Scripts\python -m eval.run_eval --labels eval/labels.draft.jsonl --extract-dir out/extract_qwen2.5_7b
```
When Susan's blind labels exist: rerun with `--labels eval/labels.jsonl`, plus `python -m eval.agreement`
for kappa, and replace the headline.

## Bedrock (tier 3)

One call succeeded before the block: Amazon Nova Lite on the synthetic test advisory found both
expected mentions (1,426 input / 136 output tokens, < $0.001). After that every call returned
`ValidationException: Operation not allowed`. Root cause, confirmed in the console: the new account's
Nova Lite quotas are 0, two of them not adjustable. See docs/BEDROCK_STATUS.md.

## Local models (tier 2): Strands Agents + Ollama on the laptop

Hardware: RTX 3050 laptop GPU (4 GB VRAM), 16 GB RAM (about 2–4 GB free), Ryzen 5 5600H.
Test input: the **synthetic** advisory `tests/fixtures/advisory_synthetic.json` (fictional places), which
has two clear mentions: "closed beyond Alpha until further orders" and "Bravo to Charlie open for 4x4
with chains only". Nova Lite found both.

| Attempt | Model (size) | Setting | Time | Outcome |
|---|---|---|---|---|
| 0 (setup check) | qwen3:4b (2.5 GB, fits in VRAM) | thinking off | not recorded | Valid JSON, but **0 mentions**: missed both |
| 1 | qwen3:4b | thinking on, 4,000 output tokens | 592 s | **Empty answer**: the structured-output parse failed on an empty string. Most likely the thinking used up the output budget before any JSON was written. |
| 2 | qwen2.5:7b (4.7 GB, partly on GPU, partly in RAM) | default (no thinking mode) | 35 s | Found **both** mentions with the right kind, status and exact evidence sentence, but left every place field empty (also restriction and duration). The code checks **rejected both** (`shape`: "beyond needs place", "span needs both from and to"). Nothing accepted. |
| 3 (final, approved by Susan) | qwen2.5:7b | Local-only prompt: the Claude prompt plus one worked example with synthetic places (Delta/Echo/Foxtrot/Golf, not the test's). Local-only schema: `from`/`to` required for span, `place` for point/beyond/upto (`src/extract/local_contract.py`). The Claude/Nova prompt and schema are unchanged. | 65 s | **Both mentions accepted, 0 rejected.** beyond Alpha, closed, duration "until further orders"; span Bravo → Charlie, open + `4x4_chains` (the resolver turns this into RESTRICTED). Same as Nova Lite's answer. |

**Verdict (18 Dec, 22:39):** local models tested: qwen3:4b (unusable), qwen2.5:7b (unusable as-is;
**passes the synthetic check with the local worked example and stricter schema**).

Read this carefully: it is **one synthetic advisory with two sentences**, and the worked example has a
similar shape (a "beyond" with a duration, a "span" with a vehicle restriction). It shows the local
path can produce checkable claims. It is **not** an accuracy number. Real numbers need the 13 real
advisories (English and Hindi) against Susan's blind labels.

Done on 18 Dec 23:17, after Susan confirmed all 13 (results at the top of this file). Commands used:
```powershell
.\scripts\ollama_serve.ps1          # in its own window
$env:SNOWBOUND_MODEL_ID="ollama:qwen2.5:7b"
.venv\Scripts\python -m src.extract.extract      # cached; CONFIRMED advisories only (default)
.venv\Scripts\python -m eval.run_eval            # once eval/labels.jsonl has blind labels
```
Then calibration (per-rule rejection rates; fix only false rejections, with tests) and the real
numbers go here. Raw responses are cached in `out/` (not committed).
