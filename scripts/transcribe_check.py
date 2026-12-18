"""Second, independent transcription of each advisory's page images by a Bedrock multimodal model,
compared line by line with the saved transcript (which was made by hand from the same images).

    python -m scripts.transcribe_check [ids...]          # transcribe (cached) + compare -> out/transcribe/REPORT.md
    python -m scripts.transcribe_check --mark [ids...]   # also set review_status "double_verified" where
                                                         # every saved line is found word for word
The saved transcript is often an excerpt (copy lists omitted), so the check is one-way: every saved
line must appear in the model's transcription. Disagreements are listed for a human (or Claude, by
zooming the image) to resolve; nothing is changed automatically except the status on --mark.
Responses are cached by a hash of (model, prompt, images): re-runs cost nothing.
"""

import argparse
import base64
import difflib
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

from src.common.normalise import normalise

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out" / "transcribe"
MODEL = os.environ.get("SNOWBOUND_VISION_MODEL_ID", "anthropic.claude-haiku-5-5")
PROMPT = ("Transcribe all text on these page images exactly as printed, in the same language and script. "
          "Do not translate, correct spelling or grammar, expand abbreviations, or summarise. Keep the line "
          "order; put each paragraph, list item or table row on its own line (table cells separated by ' | '). "
          "Transcribe handwritten numbers and dates as written; write [illegible] for anything you cannot read. "
          "Skip stamps and signatures. Output only the transcription.")


def page_images(pdf: Path, dpi: int = 150, max_pages: int = 2) -> list[bytes]:
    import pymupdf
    doc = pymupdf.open(pdf)
    return [doc[i].get_pixmap(dpi=dpi).tobytes("png") for i in range(min(len(doc), max_pages))]


def cache_key(images: list[bytes]) -> str:
    h = hashlib.sha256(f"{MODEL}|{PROMPT}".encode())
    for img in images:
        h.update(hashlib.sha256(img).digest())
    return h.hexdigest()


def transcribe(images: list[bytes], region: str) -> tuple[str, dict[str, int]]:
    from anthropic import AnthropicBedrockMantle
    client = AnthropicBedrockMantle(aws_region=region, timeout=120, max_retries=1)
    content: list[dict[str, Any]] = [{"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                                  "data": base64.b64encode(i).decode()}} for i in images]
    content.append({"type": "text", "text": PROMPT})
    msg = client.messages.create(model=MODEL, max_tokens=6000, messages=[{"role": "user", "content": content}])
    text = "".join(b.text for b in msg.content if b.type == "text")
    return text, {"input_tokens": msg.usage.input_tokens, "output_tokens": msg.usage.output_tokens}


def tokens(text: str) -> list[str]:
    return normalise(text).split()


def line_diffs(saved: str, model: str) -> list[dict[str, str]]:
    """For each saved line, the closest stretch of the model text and the word differences (empty = agrees)."""
    model_words = tokens(model)
    out = []
    for line in saved.splitlines():
        words = tokens(line)
        if not words:
            continue
        sm = difflib.SequenceMatcher(None, model_words, words, autojunk=False)
        blocks = [b for b in sm.get_matching_blocks() if b.size]
        if not blocks:
            out.append({"line": line, "model": "", "diff": "not found"})
            continue
        # Window of the model text around the best match, about the length of the saved line.
        best = max(blocks, key=lambda b: b.size)
        start = max(0, best.a - best.b)
        window = model_words[start:start + len(words) + 3]
        ops = difflib.SequenceMatcher(None, window, words, autojunk=False).get_opcodes()
        diffs = [f"model '{' '.join(window[i1:i2])}' vs saved '{' '.join(words[j1:j2])}'"
                 for tag, i1, i2, j1, j2 in ops if tag != "equal" and not (tag == "delete" and i1 >= len(window) - 3)]
        # Trailing extra model words beyond the saved line are not a disagreement.
        diffs = [d for d in diffs if not d.endswith("vs saved ''") or ops[-1][0] != "delete"]
        if diffs:
            out.append({"line": line, "model": " ".join(window), "diff": "; ".join(diffs)})
    return out


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--mark", action="store_true")
    args = ap.parse_args(argv)
    region = os.environ.get("AWS_REGION", "ap-south-1")
    (OUT / "cache").mkdir(parents=True, exist_ok=True)
    paths = sorted((ROOT / "data" / "advisories").glob("[!_]*.json"))
    if args.ids:
        paths = [p for p in paths if p.stem in args.ids]
    report, usage_total = ["# Second transcription check", "", f"Model: {MODEL}", ""], {"input_tokens": 0, "output_tokens": 0}
    for p in paths:
        adv = json.loads(p.read_text(encoding="utf-8"))
        pdf = ROOT / (adv.get("image_path") or "")
        if not adv.get("image_path") or not pdf.exists():
            report.append(f"## {adv['id']}\nno page image available; skipped\n")
            continue
        images = page_images(pdf)
        key = cache_key(images)
        cached = OUT / "cache" / f"{key}.json"
        if cached.exists():
            text = json.loads(cached.read_text(encoding="utf-8"))["text"]
        else:
            text, usage = transcribe(images, region)
            cached.write_text(json.dumps({"model": MODEL, "text": text, "usage": usage}, ensure_ascii=False), encoding="utf-8")
            for k in usage_total:
                usage_total[k] += usage[k]
            print(f"{adv['id']}: {usage}")
        (OUT / f"{adv['id']}.txt").write_text(text, encoding="utf-8")
        diffs = line_diffs(adv["raw_text"], text)
        report.append(f"## {adv['id']} — {'AGREES' if not diffs else f'{len(diffs)} line(s) differ'}")
        for d in diffs:
            report.append(f"- saved: `{d['line']}`\n  - {d['diff']}")
        report.append("")
        if args.mark and not diffs and adv.get("review_status") == "pending_human":
            adv["review_status"] = "double_verified"
            p.write_text(json.dumps(adv, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report.append(f"New tokens this run: {usage_total}")
    (OUT / "REPORT.md").write_text("\n".join(report), encoding="utf-8")
    print(f"wrote {OUT / 'REPORT.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
