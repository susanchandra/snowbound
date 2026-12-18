"""Prepare ONE pending batch of manual drafts from Susan's blind labels, for her to review and approve.

    python -m scripts.prepare_batch                    # dry run: writes out/batch/REPORT.md only
    python -m scripts.prepare_batch --url <app url>    # also creates the drafts (never approves them)

For each labelled stretch, the evidence is found deterministically, never guessed:
- The advisory is split into lines (each line is a whole unit for the evidence check).
- A line supports a labelled stretch if it names two places whose single shortest path contains the
  stretch (or names a feature covering it), and its status words agree with the label:
  CLOSED -> a closure word; NO_CLOSURE_REPORTED -> an "open" word and no closure word;
  RESTRICTED -> a restriction word or a time window.
- If exactly one line qualifies, it is the evidence. If none or several do, the stretch is listed under
  "needs evidence" for Susan.
- If the label carries its own evidence, that is tried first.
- Stretches sharing a line, status and restriction become one manual entry. Each entry still goes
  through build_manual (whole line, places named, normalisation).
- A RESTRICTED label without a vehicle restriction takes its time window verbatim from the line, if the
  line has one; otherwise it needs evidence.

Only blind labels (blind: true) of confirmed or double-verified advisories are used. Drafts are created
oldest advisory first, newest last, and marked "manual (prepared from human labels)". Nothing is published.
"""

import argparse
import json
import os
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any

from src.api.manual import ManualEntryError, build_manual, spellings_in
from src.extract.status_words import status_categories
from src.resolve.aliases import build_alias_table
from src.resolve.network import Network, all_shortest_paths, load_network

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out" / "batch"
REVIEWED = ("confirmed", "double_verified")
TIME_WINDOW = re.compile(r"\(?\d{1,2}(?:[:.]\d{2})?\s*(?:AM|PM|am|pm)\s*(?:to|-|–)\s*\d{1,2}(?:[:.]\d{2})?\s*(?:AM|PM|am|pm)\)?")


def unit_coverage(line: str, network: Network, aliases) -> list[str]:
    """Edges a line names: the unique shortest path between its two named places, or a named feature."""
    named = spellings_in(line, aliases)
    features = [f for f in network.features.values() if f.id in named]
    nodes = sorted(n for n in named if n in network.nodes)
    if len(nodes) == 2:
        paths = all_shortest_paths(network, nodes[0], nodes[1])
        if len(paths) == 1:
            return list(paths[0])  # edge ids
    if len(features) == 1 and len(nodes) < 2:
        return list(features[0].edges)
    return []


def agrees(line: str, status: str) -> bool:
    """Do the line's status words agree with the labelled status?"""
    cats = status_categories(line)
    if status == "CLOSED":
        return "closed" in cats
    if status == "NO_CLOSURE_REPORTED":
        return "open" in cats and "closed" not in cats
    return "restricted" in cats or bool(TIME_WINDOW.search(line))


def prepare(advisory: dict[str, Any], label: dict[str, Any], network: Network, aliases) -> tuple[list, list]:
    """(manual entries, needs-evidence list) for one advisory's label row."""
    lines = [l.strip() for l in advisory["raw_text"].splitlines() if l.strip()]
    cover = [(l, unit_coverage(l, network, aliases)) for l in lines]
    groups: dict[tuple, list[str]] = {}
    needs = []
    for item in label["expected"]:
        edge, status = item["edge"], item["status"]
        r = item.get("restriction") or {}
        candidates = [l for l, edges in cover if edge in edges and agrees(l, status)]
        if item.get("evidence") and any(item["evidence"].strip() == l for l, _ in cover):
            candidates = [item["evidence"].strip()]
        if len(candidates) != 1:
            needs.append({"edge": edge, "status": status,
                          "why": "no supporting line found" if not candidates else f"{len(candidates)} lines could support it"})
            continue
        line = candidates[0]
        vehicle, one_way = r.get("vehicle"), r.get("one_way")
        window = None
        if status == "RESTRICTED" and not vehicle and not one_way:
            m = TIME_WINDOW.search(line)
            if not m:
                needs.append({"edge": edge, "status": status, "why": "RESTRICTED without restriction or time window in the line"})
                continue
            window = m.group(0).strip("()")
        groups.setdefault((line, status, vehicle, one_way, window), []).append(edge)
    entries = []
    for (line, status, vehicle, one_way, window), edges in groups.items():
        restriction = {"vehicle": vehicle, "one_way": one_way} if (vehicle or one_way) else None
        entry = {"edge_ids": [e for e in network.edges if e in edges], "status": status, "evidence": line,
                 "restriction": restriction, "time_window": window}
        try:
            build_manual(entry, advisory["raw_text"], network, aliases)
        except ManualEntryError as exc:
            needs += [{"edge": e, "status": status, "why": f"line found but check failed: {exc}"} for e in edges]
            continue
        entries.append(entry)
    return entries, needs


def post(url: str, path: str, body: dict, token: str) -> dict:
    r = urllib.request.Request(url.rstrip("/") + path, data=json.dumps(body).encode(), method="POST",
                               headers={"Content-Type": "application/json", "X-Operator-Token": token})
    with urllib.request.urlopen(r, timeout=120) as res:
        return json.loads(res.read().decode("utf-8"))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", help="app base URL; without it, a dry run (report only)")
    ap.add_argument("--labels", type=Path, default=ROOT / "eval" / "labels.jsonl")
    args = ap.parse_args(argv)
    network = load_network(ROOT / "data" / "network.json")
    aliases = build_alias_table(network, json.loads((ROOT / "data" / "aliases.json").read_text(encoding="utf-8")))
    labels = [json.loads(l) for l in args.labels.read_text(encoding="utf-8").splitlines() if l.strip()] if args.labels.exists() else []
    labels = [l for l in labels if l.get("blind") is True]
    advisories = {json.loads(p.read_text(encoding="utf-8"))["id"]: json.loads(p.read_text(encoding="utf-8"))
                  for p in (ROOT / "data" / "advisories").glob("[!_]*.json")}
    rows = sorted((advisories[l["advisory_id"]], l) for l in labels if l["advisory_id"] in advisories
                  and advisories[l["advisory_id"]].get("review_status") in REVIEWED) if labels else []
    rows = sorted(rows, key=lambda r: r[0]["published_at"])
    OUT.mkdir(parents=True, exist_ok=True)
    report = ["# Batch prepared from blind human labels", "",
              f"Blind labels: {len(labels)}; usable (advisory confirmed): {len(rows)}. Nothing is published.", ""]
    token = os.environ.get("SNOWBOUND_OPERATOR_TOKEN") or next(
        (l.split("=", 1)[1].strip() for l in (ROOT / ".env").read_text(encoding="utf-8").splitlines()
         if l.startswith("SNOWBOUND_OPERATOR_TOKEN=")), "") if args.url else ""
    for adv, label in rows:
        entries, needs = prepare(adv, label, network, aliases)
        report.append(f"## {adv['id']} ({adv['published_at']}): {len(entries)} entries, {len(needs)} need evidence")
        report += [f"- {e['status']} {', '.join(e['edge_ids'])}: `{e['evidence']}`" for e in entries]
        report += [f"- NEEDS EVIDENCE {n['edge']} ({n['status']}): {n['why']}" for n in needs]
        if args.url and entries:
            review = post(args.url, "/api/manual", {"advisory_id": adv["id"], "entries": entries, "from_labels": True}, token)
            report.append(f"- draft {review['publish_id']} created (pending your approval)")
        report.append("")
    (OUT / "REPORT.md").write_text("\n".join(report), encoding="utf-8")
    print("\n".join(report))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
