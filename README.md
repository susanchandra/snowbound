# Snowbound

Sourced, time-aware road status for the Manali–Lahaul–Spiti corridor, built from official advisories.
Every stretch shows its source and age, and old information is marked as old.

Built by team Snowtrace for WeMakeDevs × AWS Winter Hacks (Dec 17–20, 2026).

> Work in progress. See `CLAUDE.md` for the full design.

## Run locally (step 1: extraction)

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m pytest
```

Extract mentions from one advisory (needs AWS credentials with Bedrock access, region ap-south-1):

```powershell
$env:AWS_REGION = "ap-south-1"
.venv\Scripts\python -m src.extract.extract data/advisories/<id>.json
```

Output goes to `out/extract/<id>.json` with accepted and rejected mentions. Each live call also
saves the raw response to `out/extract/raw/<id>.json` and logs tokens to `out/extract/calls.jsonl`.

Replay a saved response without AWS:

```powershell
.venv\Scripts\python -m src.extract.extract --dry-run data/advisories/<id>.json
```

## Evaluate

Needs the human-verified `data/network.json` and `data/aliases.json`. Labels go in
`eval/labels.jsonl` (format in `eval/run_eval.py`), written from the raw text before looking at output.

```powershell
.venv\Scripts\python -m eval.run_eval
```

## AI tools used

- **Claude Code (Claude Opus 5.5)**: design review of the brief, project scaffolding, extraction prompt,
  evidence validation, resolver, event fold, staleness, time resolution, eval harness, and their
  tests (on synthetic data only). All advisory data, geography and labels are collected and checked
  by the team.
- **Claude on Amazon Bedrock**: at runtime, extracts road mentions from advisory text. It never decides
  a status; deterministic code does.
