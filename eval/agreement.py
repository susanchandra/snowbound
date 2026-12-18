"""Annotator agreement: Susan's blind labels (eval/labels.jsonl) vs Claude's drafts (eval/labels.draft.jsonl).

    python -m eval.agreement            # prints the section and writes it into eval/RESULTS.md

Unit of comparison: (advisory, edge) for every edge that either annotator labelled; an edge one side left
out counts as "none" for that side. Only blind rows (blind: true) are used; others are listed and skipped.
Fields: status, restriction vehicle, one_way. Cohen's kappa is computed for status (categories include
"none"). Drafts were written from the advisory text before any model run; they are not model output.
"""

import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
LABELS = ROOT / "eval" / "labels.jsonl"
DRAFTS = ROOT / "eval" / "labels.draft.jsonl"
RESULTS = ROOT / "eval" / "RESULTS.md"
START, END = "<!-- agreement:start -->", "<!-- agreement:end -->"


def load(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    return {r["advisory_id"]: r for r in rows}


def fields(item: dict[str, Any] | None) -> dict[str, Any]:
    if item is None:
        return {"status": "none", "vehicle": "none", "one_way": "none"}
    r = item.get("restriction") or {}
    return {"status": item["status"], "vehicle": r.get("vehicle") or "-", "one_way": bool(r.get("one_way"))}


def pairs(labels: dict, drafts: dict) -> list[tuple[str, str, dict, dict]]:
    """(advisory, edge, human fields, draft fields) for every edge either side labelled."""
    out = []
    for aid in sorted(set(labels) & set(drafts)):
        h = {i["edge"]: i for i in labels[aid]["expected"]}
        d = {i["edge"]: i for i in drafts[aid]["expected"]}
        for edge in sorted(set(h) | set(d)):
            out.append((aid, edge, fields(h.get(edge)), fields(d.get(edge))))
    return out


def cohen_kappa(a: list[str], b: list[str]) -> float | None:
    """Cohen's kappa for two raters over the same items; None when undefined (no items or p_e == 1)."""
    n = len(a)
    if n == 0:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return None if pe == 1 else (po - pe) / (1 - pe)


def report(labels: dict, drafts: dict) -> str:
    skipped = sorted(a for a, r in labels.items() if r.get("blind") is not True)
    blind = {a: r for a, r in labels.items() if r.get("blind") is True}
    ps = pairs(blind, drafts)
    lines = ["## Annotator agreement (Susan, blind vs Claude's text-only drafts)", ""]
    lines.append(f"Advisories compared: {len(set(blind) & set(drafts))}. (advisory, edge) items: {len(ps)} "
                 "(every edge either annotator labelled; a missing edge counts as \"none\").")
    if skipped:
        lines.append(f"Not blind, so excluded: {', '.join(skipped)}.")
    if not ps:
        lines += ["", "No blind labels yet."]
        return "\n".join(lines)
    lines += ["", "| Field | Agreement |", "|---|---|"]
    for f in ("status", "vehicle", "one_way"):
        agree = sum(h[f] == d[f] for _, _, h, d in ps)
        lines.append(f"| {f} | {agree}/{len(ps)} ({100 * agree / len(ps):.1f} %) |")
    k = cohen_kappa([h["status"] for *_, h, _ in ps], [d["status"] for *_, d in ps])
    lines += ["", f"Cohen's kappa (status): {'undefined' if k is None else f'{k:.3f}'}"]
    dis = [(a, e, h, d) for a, e, h, d in ps if h != d]
    if dis:
        lines += ["", "Disagreements (human label is the gold standard for the eval):", "",
                  "| Advisory | Edge | Susan | Draft |", "|---|---|---|---|"]
        fmt = lambda x: x["status"] + ("" if x["vehicle"] in ("-", "none") else f" ({x['vehicle']})") + (" one-way" if x["one_way"] is True else "")
        lines += [f"| {a} | {e} | {fmt(h)} | {fmt(d)} |" for a, e, h, d in dis]
    lines += ["", "The eval uses Susan's blind labels only. The drafts are reported here for transparency."]
    return "\n".join(lines)


def write_section(text: str, path: Path = RESULTS) -> None:
    block = f"{START}\n{text}\n{END}"
    old = path.read_text(encoding="utf-8") if path.exists() else "# Results\n"
    if START in old:
        new = old[:old.index(START)] + block + old[old.index(END) + len(END):]
    else:
        new = old.rstrip("\n") + "\n\n" + block + "\n"
    path.write_text(new, encoding="utf-8")


def main() -> int:
    text = report(load(LABELS), load(DRAFTS))
    print(text)
    write_section(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
