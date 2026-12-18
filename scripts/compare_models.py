"""Compare extraction models on a small set by validation outcomes, to choose the fallback model.

    python -m scripts.compare_models                       # Nova Lite vs Nova Pro (default)
    python -m scripts.compare_models MODEL_A MODEL_B ...   # any Bedrock model IDs

Each model runs alone (no fallback) on the synthetic advisory and three real advisories, into
out/compare/<model>/ with its own cache, so re-runs cost nothing. Reported per model: accepted,
rejected (by reason), evidence-rejection rate, multi_claim rate, tokens. Writes out/compare/REPORT.md.

This is a choice between models on how often their output survives the evidence checks; it is NOT an
accuracy measurement (that needs the blind human labels, eval/run_eval.py). Advisories here are
mostly pending_human, so nothing from this run is used for metrics.
"""

import json
import os
import sys
from collections import Counter
from pathlib import Path

from src.extract import extract

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out" / "compare"
DEFAULT_MODELS = ["apac.amazon.nova-lite-v1:0", "apac.amazon.nova-pro-v1:0"]
SET = [
    "tests/fixtures/advisory_synthetic.json",
    "data/advisories/2026-12-08_lsp_dc_roadstatus_01.json",   # English table: 4x4, chains, time window
    "data/advisories/2026-12-09_lsp_ddma_advisory_01.json",   # Hindi
    "data/advisories/2026-12-09_kullu_dm_order_01.json",      # beyond / upto
]
EVIDENCE_REASONS = {"rejected_evidence", "partial_sentence", "place_not_in_evidence"}


def model_dir(model: str) -> Path:
    """Filesystem-safe output folder for a model ID."""
    return OUT / model.replace(":", "_").replace("/", "_")


def run_model(model: str) -> dict:
    """Extract the set with one model only; return the summary numbers."""
    os.environ["SNOWBOUND_MODEL_ID"] = model
    os.environ["SNOWBOUND_FALLBACK_MODEL_ID"] = ""
    out = model_dir(model)
    code = extract.main(["--include-pending", "--out", str(out), *[str(ROOT / p) for p in SET]])
    accepted = rejected = multi = 0
    reasons: Counter = Counter()
    tokens = Counter()
    done = []
    for p in SET:
        advisory_id = json.loads((ROOT / p).read_text(encoding="utf-8"))["id"]
        f = out / f"{advisory_id}.json"
        if not f.exists():
            continue
        run = json.loads(f.read_text(encoding="utf-8"))
        done.append(run["advisory_id"])
        accepted += len(run["accepted"])
        rejected += len(run["rejected"])
        multi += sum("multi_claim" in a["flags"] for a in run["accepted"])
        reasons.update(r["reason"] for r in run["rejected"])
    calls = out / "calls.jsonl"
    if calls.exists():
        for line in calls.read_text(encoding="utf-8").splitlines():
            e = json.loads(line)
            tokens.update({"input_tokens": e["input_tokens"], "output_tokens": e["output_tokens"]})
    total = accepted + rejected
    evid = sum(n for r, n in reasons.items() if r in EVIDENCE_REASONS)
    return {"model": model, "exit": code, "advisories": done, "accepted": accepted, "rejected": rejected,
            "reasons": dict(reasons), "evidence_rejection_rate": round(evid / total, 3) if total else None,
            "multi_claim_rate": round(multi / accepted, 3) if accepted else None, "tokens": dict(tokens)}


def choose(results: list[dict]) -> str:
    """Lowest evidence-rejection rate, then lowest multi_claim rate, then more accepted mentions.

    Only models that completed every advisory are eligible.
    """
    ok = [r for r in results if r["exit"] == 0 and len(r["advisories"]) == len(SET)]
    if not ok:
        return ""
    best = min(ok, key=lambda r: (r["evidence_rejection_rate"] or 0, r["multi_claim_rate"] or 0, -r["accepted"]))
    return best["model"]


def record_choice(model: str, state: Path = ROOT / "build" / "go_live.state") -> None:
    """Remember the chosen fallback for go_live.ps1 (extraction and the deployed Lambda)."""
    lines = [l for l in (state.read_text(encoding="ascii").splitlines() if state.exists() else [])
             if not l.startswith("extract_fallback=")]
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text("\n".join(sorted(lines + [f"extract_fallback={model}"])) + "\n", encoding="ascii")


def main(argv: list[str]) -> int:
    models = argv or DEFAULT_MODELS
    OUT.mkdir(parents=True, exist_ok=True)
    results = [run_model(m) for m in models]
    winner = choose(results)
    lines = ["# Extraction model comparison", "",
             "Validation outcomes only (not accuracy). Set: " + ", ".join(Path(p).stem for p in SET), "",
             "| Model | Done | Accepted | Rejected | Evidence-rejection rate | multi_claim rate | Tokens in/out | Reasons |",
             "|---|---|---|---|---|---|---|---|"]
    for r in results:
        lines.append(f"| {r['model']} | {len(r['advisories'])}/{len(SET)} | {r['accepted']} | {r['rejected']} | "
                     f"{r['evidence_rejection_rate']} | {r['multi_claim_rate']} | "
                     f"{r['tokens'].get('input_tokens', 0)}/{r['tokens'].get('output_tokens', 0)} | {r['reasons']} |")
    lines += ["", f"Chosen: {winner or 'none (no model completed the set)'}",
              "Rule: lowest evidence-rejection rate, then lowest multi_claim rate, then most accepted mentions."]
    (OUT / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if winner:
        record_choice(winner)
    print("\n".join(lines))
    return 0 if winner else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
