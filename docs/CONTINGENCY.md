# Contingency if Bedrock is still blocked at Sat 19 Dec, 10:00 IST

Decision is Susan's. Option A is already live. Option B is written down here and runs **only** on
Susan's "go B".

## Option A: stay fully on AWS (already in place)
- **Operator flow:** if Bedrock refuses, the draft request returns HTTP 503 "Model unavailable, so this
  advisory could not be read. Nothing was saved, and the guest page is unchanged." It never crashes
  (`src/api/handler.py`, tested in `tests/test_api.py`).
- **Guest page, history, time slider:** unaffected. They read the event log, not the model.
- **Eval:** runs as soon as Bedrock answers:
  - `go_live.ps1` (resumes at transcribe, then extract);
  - `python -m scripts.compare_models`;
  - `python -m eval.run_eval`.
- **Video:**
  - Show the operator flow on the offline pipeline (synthetic responses, labelled as such).
  - Show the deployed guest page.
  - Report the eval as "pending Bedrock access".
  - The agreement numbers (Susan vs Claude labels) don't need Bedrock and can still be shown.
- **Cost:** $0 extra.

## Option B: local open-source model for extraction (PREPARED, not run)

Prepared on 18 Dec; nothing has been extracted:
- **Machine:** 16 GB RAM (about 1.6 GB free while other programs run), RTX 3050 Laptop with 4 GB VRAM,
  Ryzen 5 5600H, D: 173 GB free, C: 11 GB free.
- **Model: `qwen3:4b`, 2.5 GB** (Ollama registry). It fits entirely in the 4 GB of VRAM with room for
  an 8K context. It is the strongest multilingual model of the candidates that fit (Hindi matters
  here). Rejected:
  - qwen2.5:7b (4.68 GB): spills out of VRAM into the scarce free RAM.
  - qwen2.5:3b (1.93 GB) and llama3.2:3b (2.02 GB): smaller and weaker.
  - gemma3:4b (3.35 GB): bigger, and carries a vision projector we don't need.
- **Ollama v0.40.24:** official portable Windows zip, 1.78 GB with CUDA, unpacked in D:\tools\ollama.
  Models go in D:\tools\ollama-models. `scripts\ollama_serve.ps1` starts the server on 127.0.0.1 only.
- **strands-agents 1.70.0 + ollama 0.6.5** are in the venv. They are not in requirements.txt: CI and
  Lambda don't need them, and the tests use a fake.
- **Call path:** `call_local` in src/extract/extract.py, model ID `ollama:qwen3:4b`.
  - It uses the non-deprecated `OllamaModel.structured_output`. Our JSON schema becomes Ollama's
    `format` (constrained decoding), with the same system prompt and thinking off.
  - The answer is re-serialised and goes through the same parse + validation as every other model.
  - Ollama down, model not pulled, or Strands missing (Lambda) all count as model access errors, so
    the app shows the graceful 503.
  - Tested in tests/test_local_model.py (7 tests, fake Strands).

On "go B" (about 10 minutes plus run time):
```powershell
powershell -ExecutionPolicy Bypass -File scripts\ollama_serve.ps1 -Pull
```
```powershell
powershell -ExecutionPolicy Bypass -File scripts\ollama_serve.ps1
```
Leave the second one running. Then, in another terminal:
```powershell
.venv\Scripts\python -m scripts.compare_models ollama:qwen3:4b
```
After that, the steps below.

### Original plan (steps after "go B")
Strands Agents (AWS's open-source agent SDK) with a local model through Ollama. Free, runs on this laptop.

Steps after "go B":
1. Install Ollama and pull a small instruction model (a multi-GB download; I'll say which model and
   its size before downloading). `pip install strands-agents` in the venv.
2. **Write the call path (~40 lines).** Add `call_local` in `src/extract/extract.py`, routed by a model
   ID prefix such as `ollama:`.
   - Same system prompt, same JSON schema, same parsing and validation.
   - The evidence check doesn't care which model answered, so nothing downstream changes.
   - I'll check the Strands Ollama provider API against its documentation before writing this, not
     from memory.
3. **Estimate quality honestly:**
   - Run `python -m scripts.compare_models ollama:<model> apac.amazon.nova-lite-v1:0` on the synthetic
     set. Nova Lite has one cached answer (the synthetic advisory, from go_live), so that row is free.
   - Compare evidence-rejection rate, multi_claim rate and accepted mentions.
   - Expected direction, not a number: small local models are usually weaker at strict JSON and
     Hindi, so expect more `schema` and `rejected_evidence` rejections. We report whatever it measures.
4. **Extract and evaluate.** Run extraction on the reviewed advisories with the local model (cached),
   then `python -m eval.run_eval`. RESULTS.md names the model.
5. **Deploy:**
   - `scripts\deploy.ps1` with `SNOWBOUND_FALLBACK_MODEL_ID=ollama:<model>`.
   - The Lambda then finds the bundled cached extractions under that model's cache key and never
     calls a model for them.
   - New pastes on the live operator page still need Bedrock (Option A message).
6. **Labelling.** README, RESULTS.md and the video all say:
   *"Extraction by a local open-source model (Strands Agents + Ollama) while Bedrock access was
   pending."*

Risks:
- The download and the runs take laptop time.
- A weaker model gives lower eval numbers. That is honest, and still better than none.
- The deployed operator page still can't read new pastes until Bedrock works.
