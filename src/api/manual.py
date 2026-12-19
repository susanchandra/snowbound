"""Manual entry (tier 1): an operator states a claim by hand when no model is available.

The operator picks contiguous stretches, a status, an optional restriction and time window, and pastes
the exact evidence sentence. That entry goes through THE SAME checks as a model's mention:
  - the stretches must form one contiguous path in the network;
  - the evidence must name both ends of that path, in any spelling known to the alias table (or name
    a feature that covers exactly those stretches);
  - code then builds an ordinary Mention, using the spellings as they appear in the evidence, and runs
    it through validate_mentions: whole sentence or line of the advisory, substring after
    normalisation, places present in the evidence, multi_claim flagging.
Nothing here is decided by a model, and nothing is guessed: a failed check is an error for the operator.
"""

import unicodedata
from dataclasses import dataclass
from typing import Any, Optional

from src.common.normalise import normalise
from src.extract.schema import Mention, Restriction
from src.common.normalise import normalise_keep_breaks
from src.extract.validate import MIN_EVIDENCE_CHARS, ValidatedMention, is_whole_unit, validate_mentions
from src.resolve.aliases import AliasTable
from src.resolve.network import Network
from src.resolve.resolve import resolve_mention

STATUS_TO_MENTION = {"CLOSED": "closed", "RESTRICTED": "restricted", "NO_CLOSURE_REPORTED": "open"}


class ManualEntryError(ValueError):
    """The entry failed a check; the message says which, in operator terms."""


@dataclass(frozen=True)
class ManualClaim:
    """A validated manual entry: the mention it became and the stretches it covers."""

    validated: ValidatedMention
    edge_ids: tuple[str, ...]
    status: str  # CLOSED | RESTRICTED | NO_CLOSURE_REPORTED
    restriction: Optional[dict]
    time_window: Optional[str]


def path_ends(network: Network, edge_ids: list[str]) -> tuple[str, str]:
    """The two end nodes of a contiguous, non-branching path made of edge_ids; raises otherwise."""
    if not edge_ids:
        raise ManualEntryError("choose at least one stretch")
    unknown = [e for e in edge_ids if e not in network.edges]
    if unknown:
        raise ManualEntryError(f"unknown stretch(es): {', '.join(unknown)}")
    if len(set(edge_ids)) != len(edge_ids):
        raise ManualEntryError("a stretch is chosen twice")
    degree: dict[str, int] = {}
    for e in edge_ids:
        for n in (network.edges[e].a, network.edges[e].b):
            degree[n] = degree.get(n, 0) + 1
    ends = sorted(n for n, d in degree.items() if d == 1)
    if len(ends) != 2 or any(d > 2 for d in degree.values()):
        raise ManualEntryError("the chosen stretches must form one continuous route (no gaps, no branches)")
    # Connected? Walk from one end over the chosen edges only.
    chosen, seen, frontier = set(edge_ids), {ends[0]}, [ends[0]]
    while frontier:
        n = frontier.pop()
        for m, e in network.adjacency.get(n, []):
            if e in chosen and m not in seen:
                seen.add(m)
                frontier.append(m)
    if ends[1] not in seen:
        raise ManualEntryError("the chosen stretches must form one continuous route (no gaps, no branches)")
    return ends[0], ends[1]


def spellings_in(evidence: str, aliases: AliasTable) -> dict[str, str]:
    """place/feature id -> the longest spelling of it found in the evidence, exactly as written there.

    Matching uses the alias keys (case, space, hyphen and punctuation ignored, like every alias lookup),
    then maps the hit back to the original characters, whole words only: "Tandi" never matches inside
    "Tandikot".
    """
    text = normalise(evidence)
    folded = text.casefold() if len(text.casefold()) == len(text) else text.lower()
    keep = [i for i, ch in enumerate(folded) if unicodedata.category(ch)[0] in "LMN"]
    keystr = "".join(folded[i] for i in keep)
    found: dict[str, str] = {}
    for key, target in aliases.places.items():
        if len(key) < 3:
            continue
        j = keystr.find(key)
        while j >= 0:
            start, end = keep[j], keep[j + len(key) - 1] + 1
            before = text[start - 1] if start > 0 else " "
            after = text[end] if end < len(text) else " "
            if not ((before.isascii() and before.isalnum()) or (after.isascii() and after.isalnum())):
                spelled = text[start:end]
                if len(spelled) > len(found.get(target, "")):
                    found[target] = spelled
            j = keystr.find(key, j + 1)
    return found


def _beyond_match(evidence: str, named: dict[str, str], ends: tuple[str, str], chosen: set[str],
                  network: Network, aliases: AliasTable) -> Optional[str]:
    """For "closed beyond X": the evidence names one end X, says "beyond" (or Hindi "aage"/"आगे"), and the
    chosen stretches are exactly what the resolver gives for "beyond X". Returns X as written, else None."""
    low = evidence.casefold()
    if not any(w in low for w in ("beyond", "aage", "आगे")):
        return None
    for node in ends:
        if node not in named:
            continue
        probe = Mention.model_validate({"kind": "beyond", "place": named[node], "status": "closed", "evidence": evidence})
        if {c.edge_id for c in resolve_mention(probe, network, aliases).claims} == chosen:
            return named[node]
    return None


def build_manual(entry: dict[str, Any], advisory_text: str, network: Network,
                 aliases: AliasTable) -> ManualClaim:
    """Validate one manual entry against its advisory. Raises ManualEntryError with the reason."""
    status = entry.get("status")
    if status not in STATUS_TO_MENTION:
        raise ManualEntryError("status must be CLOSED, RESTRICTED or NO_CLOSURE_REPORTED")
    restriction = Restriction.model_validate(entry.get("restriction") or {})
    time_window = (entry.get("time_window") or "").strip() or None
    if status == "RESTRICTED" and restriction.is_empty() and not time_window:
        raise ManualEntryError("RESTRICTED needs a restriction or a time window")
    if status != "RESTRICTED" and not restriction.is_empty():
        raise ManualEntryError("a restriction only goes with RESTRICTED")
    evidence = (entry.get("evidence") or "").strip()
    if not evidence:
        raise ManualEntryError("paste the exact evidence sentence from the advisory")
    # Evidence first, with the same functions validate_mentions uses (they run again below on the mention).
    ev = normalise(evidence)
    if len(ev) < MIN_EVIDENCE_CHARS or ev not in normalise(advisory_text):
        raise ManualEntryError("rejected_evidence: this sentence is not in the advisory text")
    if not is_whole_unit(ev, normalise(advisory_text), normalise_keep_breaks(advisory_text)):
        raise ManualEntryError("partial_sentence: paste the whole sentence or line, not a fragment")
    edge_ids = list(entry.get("edge_ids") or [])
    a, b = path_ends(network, edge_ids)

    named = spellings_in(evidence, aliases)
    covering = [f for f in network.features.values() if f.id in named and set(f.edges) == set(edge_ids)]
    if covering:
        mention_fields: dict[str, Any] = {"kind": "point", "place": named[covering[0].id]}
    else:
        missing = [network.nodes[n] for n in (a, b) if n not in named]
        beyond = _beyond_match(evidence, named, (a, b), set(edge_ids), network, aliases) if missing else None
        if beyond:
            mention_fields = {"kind": "beyond", "place": beyond}
        elif missing:
            raise ManualEntryError("place_not_in_evidence: the evidence does not name "
                                   + " or ".join(missing) + " (the ends of the chosen stretches)")
        else:
            mention_fields = {"kind": "span", "from": named[a], "to": named[b]}

    mention = Mention.model_validate({
        **mention_fields, "status": STATUS_TO_MENTION[status],
        "restriction": None if restriction.is_empty() else restriction.model_dump(),
        "time_window": time_window, "time_text": (entry.get("time_text") or "").strip() or None,
        "duration_text": (entry.get("duration_text") or "").strip() or None, "evidence": evidence})
    accepted, rejected = validate_mentions(advisory_text, [mention])
    if rejected:
        raise ManualEntryError(f"{rejected[0].reason}: {rejected[0].detail}")
    return ManualClaim(accepted[0], tuple(edge_ids), status,
                       None if restriction.is_empty() else restriction.model_dump(exclude_none=True), time_window)
