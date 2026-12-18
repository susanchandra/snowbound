# Results

**Headline (18 Dec 2026, honest):** model evaluation is pending AWS Bedrock quota approval.
Human–AI label agreement: pending, because Susan's blind labels are not saved yet (0 of 13 advisories).
No precision, recall or kappa number exists yet, and none is quoted anywhere.

## What exists now

| Item | State |
|---|---|
| Official advisories collected | 13 (Lahaul & Spiti, Kullu; 2 in Hindi), each with its source |
| Advisories confirmed by a human (`confirmed` / `double_verified`) | 0: all `pending_human` |
| Blind human labels (`eval/labels.jsonl`) | 0 rows |
| AI draft labels (`eval/labels.draft.jsonl`, for the agreement check only) | 13 rows |
| Model extractions on real advisories | 0: Bedrock blocked (quota 0), local model see below |
| Tests (pytest) | all passing; count in STATUS.md |

How to produce the numbers once labels exist:
```powershell
.venv\Scripts\python -m eval.agreement      # per-field agreement + Cohen's kappa (Susan vs AI drafts)
.venv\Scripts\python -m eval.run_eval       # precision/recall etc., once model output exists
```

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

**Verdict: local models tested: qwen3:4b, qwen2.5:7b. Neither is usable as-is: 0 accepted mentions
on the synthetic test.** The second attempt is close (right sentences, wrong fields), and the evidence
and shape checks did their job: they refused incomplete claims rather than letting them through.
That was the two-attempt limit, so no extraction was run on real advisories. None are confirmed
yet in any case. No calibration change was made: both rejections were correct, not false rejections.
Raw responses are cached in `out/` (not committed). The tier stays in the code and tests
(`ollama:` model IDs) for a bigger machine or a later model.
