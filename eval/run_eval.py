"""Score extraction + resolution against hand-written labels (CLAUDE.md section 13).

Usage:
    python -m eval.run_eval [--labels eval/labels.jsonl] [--extract-dir out/extract]
                            [--network data/network.json] [--aliases data/aliases.json]
                            [--out out/eval/report.json]

labels.jsonl: one line per advisory, written by a human from the raw text before looking at output:
    {"advisory_id": "...", "labelled_by": "...", "notes": "",
     "expected": [{"edge": "<EDGE_ID>", "status": "CLOSED|RESTRICTED|NO_CLOSURE_REPORTED",
                   "restriction": {"vehicle": "4x4"|"4x4_chains"|"emergency_only"|null,
                                   "one_way": true|false|null} | null,
                   "evidence": "<optional: the sentence the label is based on>"}]}

Scoring is per (advisory, edge). Where one advisory gives an edge several claims, stated claims beat
inferred ones, then the claim that warns most is kept. Two variants are reported: "stated" (inferred
claims ignored) and "with_inferred" (what the operator would see before trimming).
A metric with nothing to divide by is reported as null, never as 0 or 100%.
"""

import argparse

from src.common.models import REVIEWED
import json
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Optional

from src.extract.schema import Mention
from src.resolve.aliases import AliasTable, load_alias_table
from src.resolve.network import Network, load_network
from src.resolve.resolve import resolve_mention

STATUSES = {"CLOSED", "RESTRICTED", "NO_CLOSURE_REPORTED"}
WARN_RANK = {"CLOSED": 0, "RESTRICTED": 1, "NO_CLOSURE_REPORTED": 2}
EVIDENCE_REASONS = ("rejected_evidence", "partial_sentence", "place_not_in_evidence")
VARIANTS = ("stated", "with_inferred")


# --- data ------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Label:
    """The expected outcome for one edge in one advisory."""

    edge: str
    status: str
    restriction: Optional[tuple]
    evidence: Optional[str] = None


@dataclass(frozen=True)
class Prediction:
    """The predicted outcome for one edge in one advisory."""

    edge: str
    status: str
    restriction: Optional[tuple]
    inferred: bool
    kind: str
    evidence: str


@dataclass
class AdvisoryPrediction:
    """Everything predicted for one advisory, plus counters for the rates."""

    advisory_id: str
    language: str
    claims: list[Prediction] = field(default_factory=list)
    mentions: int = 0
    unmapped_mentions: int = 0
    open_ended_mentions: int = 0
    multi_claim_mentions: int = 0
    rejected: Counter = field(default_factory=Counter)


def restriction_key(restriction: Optional[dict]) -> Optional[tuple]:
    """Comparable form of a restriction: (vehicle, one_way). Free-text 'other' is not scored."""
    if not restriction:
        return None
    key = (restriction.get("vehicle"), bool(restriction.get("one_way")) or None)
    return None if key == (None, None) else key


def load_labels(path: Path, network: Network) -> dict[str, list[Label]]:
    """Read labels.jsonl; unknown edges or statuses are errors (they are typos). Rows marked blind=false are skipped."""
    labels: dict[str, list[Label]] = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("blind") is False:  # saved with Claude's drafts visible: not a blind label
            print(f"skip {row['advisory_id']}: label not blind (eval uses blind human labels only)")
            continue
        items = []
        for item in row["expected"]:
            if item["edge"] not in network.edges:
                raise ValueError(f"{path}:{number}: unknown edge {item['edge']}")
            if item["status"] not in STATUSES:
                raise ValueError(f"{path}:{number}: unknown status {item['status']}")
            items.append(Label(item["edge"], item["status"], restriction_key(item.get("restriction")), item.get("evidence")))
        if row["advisory_id"] in labels:
            raise ValueError(f"{path}:{number}: advisory {row['advisory_id']} labelled twice")
        labels[row["advisory_id"]] = items
    return labels


def load_extractions(directory: Path) -> dict[str, dict[str, Any]]:
    """Read out/extract/<id>.json files (not raw/ or calls.jsonl). Only human-confirmed advisories count."""
    if not directory.exists():
        return {}
    runs = (json.loads(p.read_text(encoding="utf-8")) for p in sorted(directory.glob("*.json")))
    return {run["advisory_id"]: run for run in runs if run.get("review_status") in REVIEWED}


# --- prediction ------------------------------------------------------------------------------

def predict(run: dict[str, Any], network: Network, aliases: AliasTable) -> AdvisoryPrediction:
    """Resolve every accepted mention of one extraction run into edge predictions."""
    result = AdvisoryPrediction(run["advisory_id"], run.get("language", "unknown"))
    result.rejected = Counter(r["reason"] for r in run.get("rejected", []))
    for item in run.get("accepted", []):
        mention = Mention.model_validate({k: v for k, v in item.items() if k not in ("flags", "highlights")})
        resolution = resolve_mention(mention, network, aliases)
        result.mentions += 1
        result.multi_claim_mentions += "multi_claim" in item.get("flags", [])
        result.unmapped_mentions += "UNMAPPED" in resolution.flags
        result.open_ended_mentions += any("open_ended" in c.flags for c in resolution.claims)
        result.claims += [Prediction(c.edge_id, c.status, restriction_key(c.restriction), c.inferred,
                                     mention.kind, mention.evidence) for c in resolution.claims]
    return result


def collapse(claims: Iterable[Prediction], include_inferred: bool) -> dict[str, Prediction]:
    """One prediction per edge: stated beats inferred, then the most warning status wins."""
    best: dict[str, Prediction] = {}
    for c in claims:
        if c.inferred and not include_inferred:
            continue
        current = best.get(c.edge)
        rank = (c.inferred, WARN_RANK[c.status], c.evidence)
        if current is None or rank < (current.inferred, WARN_RANK[current.status], current.evidence):
            best[c.edge] = c
    return best


# --- scoring ---------------------------------------------------------------------------------

def ratio(numerator: int, denominator: int) -> Optional[float]:
    """numerator / denominator, or None when there is nothing to divide by."""
    return round(numerator / denominator, 4) if denominator else None


@dataclass
class Tally:
    """Counts for precision and recall."""

    tp: int = 0
    predicted: int = 0
    expected: int = 0

    def add(self, other: "Tally") -> None:
        """Accumulate another tally."""
        self.tp += other.tp
        self.predicted += other.predicted
        self.expected += other.expected

    def as_dict(self) -> dict[str, Any]:
        """Counts plus precision and recall."""
        return {"tp": self.tp, "predicted": self.predicted, "expected": self.expected,
                "precision": ratio(self.tp, self.predicted), "recall": ratio(self.tp, self.expected)}


def score_status(expected: dict[str, Label], predicted: dict[str, Prediction]) -> Tally:
    """Edge-level status: a hit needs the right edge and the right status."""
    tp = sum(1 for edge, p in predicted.items() if edge in expected and expected[edge].status == p.status)
    return Tally(tp, len(predicted), len(expected))


def score_restriction(expected: dict[str, Label], predicted: dict[str, Prediction]) -> Tally:
    """Edge-level restriction, over edges where either side has one."""
    exp = {e: l.restriction for e, l in expected.items() if l.restriction}
    pred = {e: p.restriction for e, p in predicted.items() if p.restriction}
    tp = sum(1 for e, r in pred.items() if exp.get(e) == r)
    return Tally(tp, len(pred), len(exp))


def misses(advisory_id: str, expected: dict[str, Label], predicted: dict[str, Prediction]) -> list[dict]:
    """Every wrong or missing edge, with the evidence behind it."""
    out = []
    for edge, label in sorted(expected.items()):
        got = predicted.get(edge)
        if got is None or got.status != label.status:
            out.append({"advisory_id": advisory_id, "edge": edge, "type": "missed" if got is None else "wrong_status",
                        "expected": label.status, "got": got.status if got else None,
                        "evidence": got.evidence if got else label.evidence})
        elif label.restriction != got.restriction:
            out.append({"advisory_id": advisory_id, "edge": edge, "type": "wrong_restriction",
                        "expected": label.restriction, "got": got.restriction, "evidence": got.evidence})
    for edge, got in sorted(predicted.items()):
        if edge not in expected:
            out.append({"advisory_id": advisory_id, "edge": edge, "type": "extra", "expected": None,
                        "got": got.status, "inferred": got.inferred, "evidence": got.evidence})
    return out


def rates(predictions: list[AdvisoryPrediction]) -> dict[str, Any]:
    """Rates that need no labels: rejections, UNMAPPED, inferred, open-ended."""
    rejected = sum((p.rejected for p in predictions), Counter())
    mentions = sum(p.mentions for p in predictions)
    returned = mentions + sum(rejected.values())
    claims = [c for p in predictions for c in p.claims]
    return {
        "advisories": len(predictions),
        "model_mentions": returned,
        "rejections_by_reason": dict(sorted(rejected.items())),
        "evidence_rejection_rate": ratio(rejected["rejected_evidence"], returned),
        "any_evidence_check_rejection_rate": ratio(sum(rejected[r] for r in EVIDENCE_REASONS), returned),
        "unmapped_rate": ratio(sum(p.unmapped_mentions for p in predictions), mentions),
        "open_ended_rate": ratio(sum(p.open_ended_mentions for p in predictions), mentions),
        "multi_claim_rate": ratio(sum(p.multi_claim_mentions for p in predictions), mentions),
        "inferred_claim_rate": ratio(sum(c.inferred for c in claims), len(claims)),
    }


def evaluate(labels: dict[str, list[Label]], runs: dict[str, dict], network: Network,
             aliases: AliasTable) -> dict[str, Any]:
    """The full report as a dict."""
    predictions = {aid: predict(run, network, aliases) for aid, run in runs.items()}
    report: dict[str, Any] = {
        "labelled_advisories": len(labels),
        "labelled_without_extraction": sorted(set(labels) - set(runs)),
        "extracted_without_label": sorted(set(runs) - set(labels)),
        "rates": rates(list(predictions.values())),
    }
    for variant in VARIANTS:
        report[variant] = _score_variant(labels, predictions, include_inferred=variant == "with_inferred")
    return report


def _score_variant(labels: dict[str, list[Label]], predictions: dict[str, AdvisoryPrediction],
                   include_inferred: bool) -> dict[str, Any]:
    """Status/restriction scores, breakdowns and misses for one variant."""
    status, restriction = Tally(), Tally()
    by_language: dict[str, Tally] = defaultdict(Tally)
    by_kind: dict[str, Tally] = defaultdict(Tally)
    all_misses: list[dict] = []
    for advisory_id, items in sorted(labels.items()):
        expected = {l.edge: l for l in items}
        prediction = predictions.get(advisory_id)
        predicted = collapse(prediction.claims, include_inferred) if prediction else {}
        language = prediction.language if prediction else "unknown"
        s = score_status(expected, predicted)
        status.add(s)
        restriction.add(score_restriction(expected, predicted))
        by_language[language].add(s)
        for edge, p in predicted.items():
            hit = edge in expected and expected[edge].status == p.status
            by_kind[p.kind].add(Tally(int(hit), 1, 0))
        all_misses += misses(advisory_id, expected, predicted)
    return {
        "status": status.as_dict(),
        "restriction": restriction.as_dict(),
        "status_by_language": {k: v.as_dict() for k, v in sorted(by_language.items())},
        "status_precision_by_kind": {k: {"predicted": v.predicted, "tp": v.tp, "precision": ratio(v.tp, v.predicted)}
                                     for k, v in sorted(by_kind.items())},
        "misses": all_misses,
    }


# --- CLI -------------------------------------------------------------------------------------

def _pct(value: Optional[float]) -> str:
    """Format a ratio for the console."""
    return "n/a" if value is None else f"{value:.1%}"


def print_report(report: dict[str, Any]) -> None:
    """Short console summary; the JSON file has everything."""
    r = report["rates"]
    print(f"Extractions: {r['advisories']} advisories, {r['model_mentions']} model mentions")
    print(f"  evidence rejection rate: {_pct(r['evidence_rejection_rate'])} "
          f"(all evidence checks: {_pct(r['any_evidence_check_rejection_rate'])})")
    print(f"  UNMAPPED {_pct(r['unmapped_rate'])}  open-ended {_pct(r['open_ended_rate'])}  "
          f"inferred claims {_pct(r['inferred_claim_rate'])}  multi_claim {_pct(r['multi_claim_rate'])}")
    if not report["labelled_advisories"]:
        print("No labels yet: add lines to eval/labels.jsonl to get precision and recall.")
        return
    for variant in VARIANTS:
        v = report[variant]
        print(f"[{variant}] status P={_pct(v['status']['precision'])} R={_pct(v['status']['recall'])}  "
              f"restriction P={_pct(v['restriction']['precision'])} R={_pct(v['restriction']['recall'])}  "
              f"misses={len(v['misses'])}")


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Command-line arguments."""
    p = argparse.ArgumentParser(description="Evaluate extraction + resolution against labels.")
    p.add_argument("--labels", type=Path, default=Path("eval/labels.jsonl"))
    p.add_argument("--extract-dir", type=Path, default=Path("out/extract"))
    p.add_argument("--network", type=Path, default=Path("data/network.json"))
    p.add_argument("--aliases", type=Path, default=Path("data/aliases.json"))
    p.add_argument("--out", type=Path, default=Path("out/eval/report.json"))
    return p.parse_args(argv)


def main(argv: list[str]) -> int:
    """Run the evaluation and write the JSON report."""
    args = parse_args(argv)
    for path, what in ((args.network, "network"), (args.aliases, "aliases")):
        if not path.exists():
            print(f"{path} not found. The real {what} file waits for the human map check "
                  "(CLAUDE.md section 4).", file=sys.stderr)
            return 2
    network = load_network(args.network)
    aliases = load_alias_table(network, args.aliases)
    labels = load_labels(args.labels, network) if args.labels.exists() else {}
    report = evaluate(labels, load_extractions(args.extract_dir), network, aliases)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=list), encoding="utf-8")
    print_report(report)
    print(f"Full report: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
