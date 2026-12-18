"""Build out/check/index.html: each advisory's source image (left) beside its transcript (right).

For the human check before an advisory is marked "confirmed". Pages are rendered from the PDF in
data/raw/ at 200 dpi. Once a model transcript exists (out/transcribe/<id>.txt), the right side shows
a word-level diff between the saved raw_text and the model transcript, so disagreements stand out.

Usage:  python -m scripts.check_page            then open out/check/index.html
        python -m scripts.confirm <id> [<id>...]  to mark advisories confirmed
"""

import difflib
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ADVISORIES = ROOT / "data" / "advisories"
OUT = ROOT / "out" / "check"
MODEL_TRANSCRIPTS = ROOT / "out" / "transcribe"

CSS = """
body{font:15px/1.5 system-ui,sans-serif;margin:0;background:#f4f7fa;color:#1b2733}
header{padding:12px 20px;background:#1b2733;color:#fff}header p{margin:4px 0 0;opacity:.8;font-size:13px}
section{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px;padding:16px 20px;border-bottom:4px solid #dbe4ec}
.img{max-height:85vh;overflow:auto;background:#fff;border:1px solid #c9d4de}
.img img{width:100%;display:block;cursor:zoom-in}.img img.big{width:220%;cursor:zoom-out}
.meta div{overflow-wrap:anywhere}
@media(max-width:800px){section{grid-template-columns:1fr}}
.meta{font-size:13px;background:#fff;border:1px solid #c9d4de;padding:8px 10px;margin-bottom:8px}
.meta b{display:inline-block;min-width:110px}
ol{background:#fff;border:1px solid #c9d4de;margin:0;padding:8px 8px 8px 44px;font-family:ui-monospace,monospace;font-size:14px}
li{white-space:pre-wrap;padding:2px 0;border-bottom:1px dotted #e3e9ef}
ins{background:#c8f0d2;text-decoration:none}del{background:#f8c9c9}
.status{font-weight:700}.pending_human{color:#a15c00}.confirmed,.double_verified{color:#1b7a3a}
code{background:#e8eef3;padding:1px 4px}
"""


def render_png(pdf: Path, png: Path) -> None:
    """Render page 1 of the PDF at 200 dpi (cached)."""
    import pymupdf
    if not png.exists():
        pymupdf.open(pdf)[0].get_pixmap(dpi=200).save(png)


def word_diff(saved: str, model: str) -> str:
    """HTML of saved text with model differences marked (<del> saved-only, <ins> model-only)."""
    a, b = re.split(r"(\s+)", saved), re.split(r"(\s+)", model)
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op in ("delete", "replace"):
            out.append(f"<del>{html.escape(''.join(a[i1:i2]))}</del>")
        if op in ("insert", "replace"):
            out.append(f"<ins>{html.escape(''.join(b[j1:j2]))}</ins>")
        if op == "equal":
            out.append(html.escape("".join(a[i1:i2])))
    return "".join(out)


def section(adv: dict) -> str:
    """One advisory: image left, metadata + numbered transcript lines right."""
    img = ""
    if adv.get("image_path"):
        png = OUT / f"{adv['id']}.png"
        render_png(ROOT / adv["image_path"], png)
        img = f'<div class="img"><img src="{png.name}" alt="source page" onclick="this.classList.toggle(&quot;big&quot;)"></div>'
    model = MODEL_TRANSCRIPTS / f"{adv['id']}.txt"
    lines = (word_diff(adv["raw_text"], model.read_text(encoding="utf-8")) if model.exists()
             else html.escape(adv["raw_text"])).split("\n")
    meta = "".join(f"<div><b>{k}</b>{html.escape(str(adv.get(k)))}</div>"
                   for k in ("id", "publisher", "published_at", "language", "source_url"))
    status = adv.get("review_status", "pending_human")
    return (f'<section>{img}<div><div class="meta">{meta}<div><b>review_status</b>'
            f'<span class="status {status}">{status}</span></div>'
            f'<div><b>notes</b>{html.escape(adv.get("notes", ""))}</div></div>'
            f'<ol>{"".join(f"<li>{line}</li>" for line in lines)}</ol></div></section>')


def build() -> Path:
    """Write out/check/index.html and return its path."""
    OUT.mkdir(parents=True, exist_ok=True)
    advisories = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(ADVISORIES.glob("[!_]*.json"))]
    body = "".join(section(a) for a in advisories)
    page = (f'<!doctype html><meta charset="utf-8"><title>Snowbound: advisory check</title><style>{CSS}</style>'
            f'<header><b>Advisory check</b> ({len(advisories)} advisories)<p>Compare each line with the page on '
            f'the left (click the page to zoom). When it matches, run <code>python -m scripts.confirm &lt;id&gt;</code>. Highlighted '
            f'words (once model transcripts exist): red = only in saved text, green = only in model.</p></header>{body}')
    index = OUT / "index.html"
    index.write_text(page, encoding="utf-8")
    return index


if __name__ == "__main__":
    print(build())
    sys.exit(0)
