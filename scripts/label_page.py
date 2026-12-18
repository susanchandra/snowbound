"""Blind labelling tool (Phase E): a human writes the expected edge-level outcome of each advisory.

    python -m scripts.label_page            # blind (default), then open http://127.0.0.1:8765
    python -m scripts.label_page --no-blind # shows Claude's drafts (eval/labels.draft.jsonl); NOT for eval

Shows only the advisory text, its metadata and its page image. It never reads model output
(out/extract) so labels can't be anchored on what the model said. Saving writes one line per
advisory to eval/labels.jsonl (replacing an earlier line for the same advisory).
Blind mode (the default) never reads eval/labels.draft.jsonl either: no prefill, no banner. Each saved
row records "blind": true/false so the eval can refuse non-blind labels.
"""

import argparse
import html
import json
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
STATUSES = ("CLOSED", "RESTRICTED", "NO_CLOSURE_REPORTED")
VEHICLES = ("4x4", "4x4_chains", "emergency_only")
ROAD_ORDER = ("NH3", "ROHTANG_ROAD", "NH505", "DS", "SKTT")


def ordered_edges(network: dict[str, Any]) -> list[dict[str, Any]]:
    """Edges grouped by road (corridor order), then by distance from the origin."""
    adj: dict[str, list[str]] = {}
    for e in network["edges"]:
        adj.setdefault(e["a"], []).append(e["b"])
        adj.setdefault(e["b"], []).append(e["a"])
    dist = {network["origin"]: 0}
    queue = deque([network["origin"]])
    while queue:
        n = queue.popleft()
        for m in adj.get(n, []):
            if m not in dist:
                dist[m] = dist[n] + 1
                queue.append(m)
    def key(e: dict[str, Any]) -> tuple:
        road = e.get("road") or ""
        rank = ROAD_ORDER.index(road) if road in ROAD_ORDER else len(ROAD_ORDER)
        return (rank, min(dist.get(e["a"], 99), dist.get(e["b"], 99)), e["id"])
    return sorted(network["edges"], key=key)


def merge_label(lines: list[str], row: dict[str, Any]) -> list[str]:
    """Replace the line for row's advisory (or append it). Keeps other lines untouched."""
    out = [l for l in lines if l.strip() and json.loads(l)["advisory_id"] != row["advisory_id"]]
    out.append(json.dumps(row, ensure_ascii=False))
    return out


def validate_row(row: dict[str, Any], edge_ids: set[str]) -> dict[str, Any]:
    """Check a label submitted by the page; raises ValueError on anything malformed."""
    if not isinstance(row.get("advisory_id"), str) or not row["advisory_id"]:
        raise ValueError("advisory_id missing")
    clean = []
    for item in row.get("expected", []):
        if item["edge"] not in edge_ids or item["status"] not in STATUSES:
            raise ValueError(f"bad label item {item}")
        r = item.get("restriction") or None
        if r is not None:
            if r.get("vehicle") not in (None, *VEHICLES):
                raise ValueError(f"bad vehicle {r}")
            r = {"vehicle": r.get("vehicle"), "one_way": r.get("one_way") or None}
            if r == {"vehicle": None, "one_way": None}:
                r = None
        clean.append({"edge": item["edge"], "status": item["status"], "restriction": r,
                      "evidence": item.get("evidence") or None})
    return {"advisory_id": row["advisory_id"], "labelled_by": "susan",
            "notes": row.get("notes") or "", "expected": clean}


def draft_changes(draft: list[dict[str, Any]], final: list[dict[str, Any]]) -> int:
    """Edges whose status or restriction differ between the draft and the saved label (incl. added/removed)."""
    def key(items: list[dict[str, Any]]) -> dict[str, tuple]:
        return {i["edge"]: (i["status"], (i.get("restriction") or {}).get("vehicle"), bool((i.get("restriction") or {}).get("one_way")))
                for i in items}
    a, b = key(draft), key(final)
    return sum(1 for e in set(a) | set(b) if a.get(e) != b.get(e))


def load_advisories(directory: Path) -> list[dict[str, Any]]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(directory.glob("[!_]*.json"))]


PAGE = """<!doctype html><meta charset=utf-8><title>Snowbound labelling</title>
<style>
body{font:15px/1.45 system-ui,sans-serif;margin:0;color:#1b2733;background:#f5f7fa}
header{padding:8px 14px;background:#24394f;color:#fff;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
header select{font-size:15px;max-width:60vw}
main{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:12px;padding:12px}
@media(max-width:900px){main{grid-template-columns:1fr}}
section{background:#fff;border:1px solid #d5dde6;border-radius:6px;padding:10px;overflow:auto}
.line{white-space:pre-wrap;padding:2px 4px;border-radius:3px;cursor:pointer}
.line:hover{background:#eef3f8}.line.sel{background:#fff1c2}
table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e3e8ee;padding:3px 4px;text-align:left;font-size:14px}
tr.set{background:#eef6ee}.road{background:#24394f;color:#fff}
img{max-width:100%;border:1px solid #ccc}
.help{font-size:13px;color:#47596b}.done{color:#2e7d32}
button{font-size:15px;padding:6px 14px}
</style>
<header><b>Snowbound — blind labels</b><select id=adv></select><span id=progress></span>
<button id=save>Save label</button><span id=msg></span></header>
<main><section><div class=help>Click a line to use it as evidence for the edges you set next.
Model output is never shown here.</div><div id=meta></div><div id=text></div>
<details><summary>Page image</summary><div id=img></div></details></section>
<section><p class=help>Mark only what <b>this advisory</b> says, edge by edge. Leave “—” for edges it doesn't mention.
“Open” → NO_CLOSURE_REPORTED. Open with a vehicle rule or a time window, or a timed closure → RESTRICTED.
“Beyond X”: mark the stretch along that road from X to its end or the next junction.
“Only up to X”: mark origin…X as stated; do not mark the implied closure past X (that is an inference).
An advisory that names no stretch: save with nothing set.</p>
<div id=draftnote style="display:none;background:#fff1c2;border:1px solid #d9b44a;padding:6px;border-radius:4px;margin:6px 0">
<b>Draft by Claude</b> (from the advisory text only; no model output). Check every row against the text, fix what is wrong, then Save.
Your saved label is what counts.</div>
<label>Notes <input id=notes size=50></label>
<table id=edges></table></section></main>
<script>
const D = __DATA__;
let cur = null, evidence = null;
const sel = document.getElementById('adv');
function refresh(){ sel.innerHTML=''; let n=0;
  D.advisories.forEach(a=>{const o=document.createElement('option'); const done=D.labels[a.id]; if(done)n++;
    o.value=a.id; o.textContent=(done?'✓ ':'· ')+a.id; sel.appendChild(o);});
  document.getElementById('progress').textContent=n+' / '+D.advisories.length+' labelled';
  if(cur) sel.value=cur; }
function show(id){ cur=id; evidence=null; const a=D.advisories.find(x=>x.id===id);
  document.getElementById('meta').innerHTML='<p><b>'+esc(a.publisher)+'</b> · '+esc(a.published_at)+' · '+a.language+' · <a href="'+a.source_url+'" target=_blank>source</a></p>';
  const t=document.getElementById('text'); t.innerHTML='';
  a.raw_text.split('\\n').forEach(l=>{const d=document.createElement('div'); d.className='line'; d.textContent=l;
    d.onclick=()=>{document.querySelectorAll('.line').forEach(x=>x.classList.remove('sel')); d.classList.add('sel'); evidence=l;}; t.appendChild(d);});
  document.getElementById('img').innerHTML=a.image?'<img src="/img/'+a.id+'">':'(none)';
  const draft = !D.labels[id] && D.drafts[id]; const prev = D.labels[id] || D.drafts[id];
  const dn = document.getElementById('draftnote'); if (dn) dn.style.display = draft ? 'block' : 'none';
  document.getElementById('notes').value = prev? (prev.notes||'') : '';
  const byEdge = {}; (prev?prev.expected:[]).forEach(x=>byEdge[x.edge]=x);
  const tb=document.getElementById('edges'); tb.innerHTML='<tr><th>stretch</th><th>status</th><th>vehicle</th><th>one-way</th><th>evidence</th></tr>';
  let road=null;
  D.edges.forEach(e=>{ if(e.road!==road){road=e.road; tb.insertAdjacentHTML('beforeend','<tr class=road><td colspan=5>'+(road||'(no road)')+'</td></tr>');}
    const p=byEdge[e.id]||{}; const r=p.restriction||{};
    const tr=document.createElement('tr'); tr.dataset.edge=e.id;
    tr.innerHTML='<td title="'+e.id+'">'+esc(e.label)+'</td><td><select class=st><option value="">—</option>'+
      ['CLOSED','RESTRICTED','NO_CLOSURE_REPORTED'].map(s=>'<option'+(p.status===s?' selected':'')+'>'+s+'</option>').join('')+
      '</select></td><td><select class=veh><option value="">—</option>'+['4x4','4x4_chains','emergency_only'].map(v=>'<option'+(r.vehicle===v?' selected':'')+'>'+v+'</option>').join('')+
      '</select></td><td><input type=checkbox class=ow'+(r.one_way?' checked':'')+'></td><td class=ev style="font-size:12px;max-width:220px">'+esc(p.evidence||'')+'</td>';
    tr.querySelector('.st').onchange=ev=>{ if(ev.target.value && evidence) tr.querySelector('.ev').textContent=evidence; mark(tr); };
    mark(tr); tb.appendChild(tr); }); }
function mark(tr){ tr.classList.toggle('set', !!tr.querySelector('.st').value); }
function esc(s){return String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));}
sel.onchange=()=>show(sel.value);
document.getElementById('save').onclick=async()=>{
  const expected=[...document.querySelectorAll('#edges tr[data-edge]')].filter(tr=>tr.querySelector('.st').value).map(tr=>({
    edge:tr.dataset.edge, status:tr.querySelector('.st').value,
    restriction:{vehicle:tr.querySelector('.veh').value||null, one_way:tr.querySelector('.ow').checked||null},
    evidence:tr.querySelector('.ev').textContent||null}));
  const row={advisory_id:cur, labelled_by:'susan', notes:document.getElementById('notes').value, expected, from_draft: !D.labels[cur] && !!D.drafts[cur]};
  const res=await fetch('/save',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(row)});
  const m=document.getElementById('msg');
  if(res.ok){ D.labels[cur]=await res.json(); m.textContent='saved ✓'; m.className='done'; refresh();
    const next=D.advisories.find(a=>!D.labels[a.id]); if(next){show(next.id); refresh();} }
  else { m.textContent='error: '+await res.text(); m.className=''; } };
refresh(); show((D.advisories.find(a=>!D.labels[a.id])||D.advisories[0]).id); refresh();
</script>"""


class App:
    """Everything the handler needs; built once at startup."""

    def __init__(self, root: Path, blind: bool = True) -> None:
        self.root = root
        self.blind = blind
        self.labels_path = root / "eval" / "labels.jsonl"
        net = json.loads((root / "data" / "network.json").read_text(encoding="utf-8"))
        names = {n["id"]: n.get("name") or n["id"] for n in net["nodes"]}
        self.edges = [{"id": e["id"], "road": e.get("road"), "label": f"{names[e['a']]} – {names[e['b']]}"}
                      for e in ordered_edges(net)]
        self.edge_ids = {e["id"] for e in self.edges}
        self.advisories = load_advisories(root / "data" / "advisories")

    def labels(self) -> dict[str, Any]:
        if not self.labels_path.exists():
            return {}
        return {json.loads(l)["advisory_id"]: json.loads(l)
                for l in self.labels_path.read_text(encoding="utf-8").splitlines() if l.strip()}

    def drafts(self) -> dict[str, Any]:
        if self.blind:
            return {}
        path = self.root / "eval" / "labels.draft.jsonl"
        if not path.exists():
            return {}
        return {json.loads(l)["advisory_id"]: json.loads(l)
                for l in path.read_text(encoding="utf-8").splitlines() if l.strip()}

    def page(self) -> str:
        data = {"edges": self.edges, "labels": self.labels(), "drafts": self.drafts(),
                "advisories": [{"id": a["id"], "publisher": a["publisher"], "published_at": a["published_at"],
                                "language": a["language"], "source_url": a["source_url"], "raw_text": a["raw_text"],
                                "image": bool(a.get("image_path"))} for a in self.advisories]}
        page = PAGE
        if self.blind:
            start = page.index('<div id=draftnote'); page = page[:start] + page[page.index('</div>', start) + 6:]
        return page.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))

    def save(self, row: dict[str, Any]) -> dict[str, Any]:
        if row.get("advisory_id") not in {a["id"] for a in self.advisories}:
            raise ValueError("unknown advisory")
        clean = validate_row(row, self.edge_ids)
        clean["blind"] = self.blind
        draft = self.drafts().get(row["advisory_id"])
        if row.get("from_draft") and draft:
            clean["labelled_by"] = "susan (checked Claude draft)"
            clean["changed_from_draft"] = draft_changes(draft["expected"], clean["expected"])
        lines = self.labels_path.read_text(encoding="utf-8").splitlines() if self.labels_path.exists() else []
        self.labels_path.write_text("\n".join(merge_label(lines, clean)) + "\n", encoding="utf-8")
        return clean

    def image_png(self, advisory_id: str) -> bytes:
        import pymupdf  # data-prep dependency
        adv = next(a for a in self.advisories if a["id"] == advisory_id)
        doc = pymupdf.open(self.root / adv["image_path"])
        pages = [doc[i].get_pixmap(dpi=110) for i in range(min(len(doc), 2))]
        return pages[0].tobytes("png")


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/":
                self._send(200, app.page().encode("utf-8"), "text/html; charset=utf-8")
            elif self.path.startswith("/img/"):
                try:
                    self._send(200, app.image_png(self.path[5:]), "image/png")
                except Exception as e:  # missing file, unknown id
                    self._send(404, html.escape(str(e)).encode(), "text/plain")
            else:
                self._send(404, b"not found", "text/plain")

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/save":
                return self._send(404, b"not found", "text/plain")
            try:
                row = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                self._send(200, json.dumps(app.save(row), ensure_ascii=False).encode("utf-8"), "application/json")
            except (ValueError, KeyError, TypeError) as e:
                self._send(400, str(e).encode("utf-8"), "text/plain")

        def log_message(self, *args: Any) -> None:
            pass
    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--blind", action=argparse.BooleanOptionalAction, default=True,
                        help="hide Claude's drafts completely (default). --no-blind shows them; not for eval.")
    args = parser.parse_args()
    app = App(ROOT, blind=args.blind)
    print("BLIND mode: drafts hidden" if args.blind else "NOT BLIND: drafts shown; labels will be marked blind=false")
    print(f"Labelling {len(app.advisories)} advisories -> {app.labels_path}")
    print(f"Open http://127.0.0.1:{args.port}  (Ctrl+C to stop)")
    ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(app)).serve_forever()


if __name__ == "__main__":
    main()
