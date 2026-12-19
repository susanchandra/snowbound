"""HTML for the guest view (server-rendered, works without JS) and the operator page.

Guest wording comes only from src/state/display.py (via Service). The only other text on the guest
page is fixed chrome and, in an edge's history, the official sentence shown as a quotation.
"""

import html
import json
from pathlib import Path
from typing import Any, Optional

WEB = Path(__file__).resolve().parent.parent.parent / "web"
STATUS_LABEL = {"CLOSED": "CLOSED", "RESTRICTED": "RESTRICTED",
                "NO_CLOSURE_REPORTED": "NO CLOSURE REPORTED", "UNKNOWN": "NO INFORMATION"}
ROAD_LABEL = {"NH3": "NH-3 Manali – Atal Tunnel – Keylong – Sarchu", "ROHTANG_ROAD": "Rohtang Pass road",
              "NH505": "NH-505 Gramphu – Kunzum – Kaza", "DS": "Darcha – Shinku La", "SKTT": "Tandi – Udaipur (SKTT)"}

e = html.escape


def strip_html(rows: list[dict[str, Any]]) -> str:
    """The corridor strip: one <details> per edge, grouped by road, in corridor order."""
    counts = {k: sum(1 for r in rows if r["status"] == k) for k in STATUS_LABEL}
    old = sum(1 for r in rows if r["stale"])
    parts = [f"{counts['CLOSED']} closed", f"{counts['RESTRICTED']} restricted",
             f"{counts['NO_CLOSURE_REPORTED']} no closure reported", f"{counts['UNKNOWN']} no information"]
    out = [f'<p class="sum"><b>{len(rows)} stretches:</b> {" · ".join(parts)}'
           + (f" · {old} older than their fresh window" if old else "") + "</p>"]
    road = None
    for r in rows:
        if r["road"] != road:
            road = r["road"]
            out.append(f'<h2 class="road">{e(ROAD_LABEL.get(road, road or ""))}</h2>')
        classes = " ".join(c for c in ("e", r["status"], "stale" if r["stale"] else "", "inf" if r["inferred"] else "") if c)
        note = " (inferred from another stretch's report)" if r["inferred"] else ""
        badge = STATUS_LABEL[r["status"]] + (" · OLD" if r["stale"] else "")
        line = "" if r["status"] == "UNKNOWN" else f'<span class="l">{e(r["line"])}{note}</span>'
        out.append(f'<details class="{classes}" data-edge="{e(r["edge_id"])}"><summary>'
                   f'<span class="s">{badge}</span> <span class="n">{e(r["edge"])}</span>{line}</summary></details>')
    return "\n".join(out)


def method_label(method: str) -> str:
    """How the claim was taken from the advisory, in plain words for guests."""
    if method.startswith("manual"):
        if "reference labels" in method:
            return "Entered by the operator from the advisory (prepared from reference labels, checked and approved by the operator)"
        return "Entered by the operator from the advisory" + (" (prepared from human labels)" if "labels" in method else "")
    if method.startswith("model:"):
        return f"Read by a model ({method.split(':', 1)[1]}), checked against the advisory text"
    return ""


def history_html(entries: list[dict[str, Any]]) -> str:
    if not entries:
        return '<div class="h">No reports for this stretch yet.</div>'
    items = []
    for h in entries:
        cls = ' class="x"' if h["retracted"] else ""
        tag = " · retracted" if h["retracted"] else (" · inferred" if h["inferred"] else "")
        items.append(f'<li><span{cls}>{e(h["line"])}</span>{tag}'
                     f'<q lang="und">Source text: {e(h["evidence"])}</q>'
                     f'<small class="m">{e(method_label(h.get("method", "")))}</small></li>')
    return f'<div class="h"><ol>{"".join(items)}</ol></div>'


def guest_page(rows: list[dict[str, Any]], as_of_text: str, time_range: Optional[tuple[str, str]]) -> str:
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in STATUS_LABEL}
    desc = (f"{counts['CLOSED']} stretches closed, {counts['RESTRICTED']} restricted, as officials last published. "
            "Each with source and age.")
    template = (WEB / "guest" / "guest.html").read_text(encoding="utf-8")
    return (template.replace("__ROWS__", strip_html(rows)).replace("__ASOF__", e(as_of_text))
            .replace("__OG_DESC__", e(desc)).replace("__RANGE__", json.dumps(time_range)))


def operator_page() -> str:
    return (WEB / "operator" / "operator.html").read_text(encoding="utf-8")
