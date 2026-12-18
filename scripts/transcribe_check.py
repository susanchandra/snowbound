"""Second, independent transcription of each advisory's page images by a Bedrock multimodal model,
compared line by line with the saved transcript (which was made by hand from the same images).

    python -m scripts.transcribe_check [ids...]          # transcribe (cached) + compare -> out/transcribe/REPORT.md
    python -m scripts.transcribe_check --mark [ids...]   # also set review_status "double_verified" where
                                                         # every saved line is found word for word
The saved transcript is often an excerpt (copy lists omitted), so the check is one-way: every saved
line must appear in the model's transcription. Disagreements are listed for a human (or Claude, by
zooming the image) to resolve; nothing is changed automatically except the status on --mark.
Responses are cached by a hash of (model, prompt, images): re-runs cost nothing, and a cached answer
from any model in the chain is reused before anything is called.

Models, in order (SNOWBOUND_VISION_MODEL_ID puts one model first): Claude Haiku 5.5 (Mantle), then
Amazon Nova Pro, then Nova Lite, both via the Bedrock Converse API with image input. A model the
account cannot use (access refused, not found, "Operation not allowed") is skipped for the rest of the run.
"""

import argparse
import base64
import difflib
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Optional

from src.common.normalise import normalise

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out" / "transcribe"
DEFAULT_CHAIN = ["anthropic.claude-haiku-5-5", "apac.amazon.nova-pro-v1:0", "apac.amazon.nova-lite-v1:0"]


def model_chain() -> list[str]:
    """Models to try, best first; SNOWBOUND_VISION_MODEL_ID (if set) goes first."""
    first = os.environ.get("SNOWBOUND_VISION_MODEL_ID")
    return ([first] if first else []) + [m for m in DEFAULT_CHAIN if m != first]


class ModelUnavailable(Exception):
    """The account cannot use this model (access refused, unknown ID, operation not allowed)."""


def is_nova(model: str) -> bool:
    """Nova models go through the Converse API."""
    return model.startswith("amazon.nova") or ".amazon.nova" in model
PROMPT = ("Transcribe all text on these page images exactly as printed, in the same language and script. "
          "Do not translate, correct spelling or grammar, expand abbreviations, or summarise. Keep the line "
          "order; put each paragraph, list item or table row on its own line (table cells separated by ' | '). "
          "Transcribe handwritten numbers and dates as written; write [illegible] for anything you cannot read. "
          "Skip stamps and signatures. Output only the transcription.")


def page_images(pdf: Path, dpi: int = 150, max_pages: int = 2) -> list[bytes]:
    import pymupdf
    doc = pymupdf.open(pdf)
    return [doc[i].get_pixmap(dpi=dpi).tobytes("png") for i in range(min(len(doc), max_pages))]


def cache_key(images: list[bytes], model: str) -> str:
    h = hashlib.sha256(f"{model}|{PROMPT}".encode())
    for img in images:
        h.update(hashlib.sha256(img).digest())
    return h.hexdigest()


def transcribe_claude(images: list[bytes], model: str, region: str) -> tuple[str, dict[str, int]]:
    """Claude on Bedrock (Mantle), images as base64 blocks."""
    import anthropic
    from anthropic import AnthropicBedrockMantle
    client = AnthropicBedrockMantle(aws_region=region, timeout=120, max_retries=1)
    content: list[dict[str, Any]] = [{"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                                  "data": base64.b64encode(i).decode()}} for i in images]
    content.append({"type": "text", "text": PROMPT})
    try:
        msg = client.messages.create(model=model, max_tokens=6000, messages=[{"role": "user", "content": content}])
    except (anthropic.PermissionDeniedError, anthropic.NotFoundError) as exc:
        raise ModelUnavailable(f"{model}: {type(exc).__name__}") from exc
    text = "".join(b.text for b in msg.content if b.type == "text")
    return text, {"input_tokens": msg.usage.input_tokens, "output_tokens": msg.usage.output_tokens}


def unavailable_error(code: str, message: str) -> bool:
    """Bedrock errors that mean "this account cannot use this model", not "this request was bad"."""
    return code in ("AccessDeniedException", "ResourceNotFoundException") or (
        code == "ValidationException" and ("not allowed" in message.lower() or "access" in message.lower()))


def transcribe_nova(images: list[bytes], model: str, region: str) -> tuple[str, dict[str, int]]:
    """Amazon Nova via the Bedrock Converse API with image input (PNG bytes)."""
    import boto3
    from botocore.config import Config
    from botocore.exceptions import ClientError
    client = boto3.client("bedrock-runtime", region_name=region,
                          config=Config(read_timeout=120, retries={"max_attempts": 2, "mode": "standard"}))
    content: list[dict[str, Any]] = [{"image": {"format": "png", "source": {"bytes": i}}} for i in images]
    content.append({"text": PROMPT})
    try:
        r = client.converse(modelId=model, messages=[{"role": "user", "content": content}],
                            inferenceConfig={"maxTokens": 6000})
    except ClientError as exc:
        err = exc.response.get("Error", {})
        if unavailable_error(err.get("Code", ""), err.get("Message", "")):
            raise ModelUnavailable(f"{model}: {err.get('Code')} {err.get('Message')}") from exc
        raise
    text = "".join(part.get("text", "") for part in r["output"]["message"]["content"])
    usage = r.get("usage", {})
    return text, {"input_tokens": usage.get("inputTokens", 0), "output_tokens": usage.get("outputTokens", 0)}


def transcribe(images: list[bytes], model: str, region: str) -> tuple[str, dict[str, int]]:
    """One transcription by the given model."""
    return (transcribe_nova if is_nova(model) else transcribe_claude)(images, model, region)


def cached_or_call(images: list[bytes], chain: list[str], dead: set[str], region: str,
                   cache_dir: Path) -> tuple[str, str, Optional[dict[str, int]]]:
    """(text, model, usage or None if cached). Any model's cached answer wins; else call down the chain."""
    for model in chain:
        f = cache_dir / f"{cache_key(images, model)}.json"
        if f.exists():
            return json.loads(f.read_text(encoding="utf-8"))["text"], model, None
    for model in chain:
        if model in dead:
            continue
        try:
            text, usage = transcribe(images, model, region)
        except ModelUnavailable as exc:
            print(f"!! {exc}; skipping this model", file=sys.stderr)
            dead.add(model)
            continue
        (cache_dir / f"{cache_key(images, model)}.json").write_text(
            json.dumps({"model": model, "text": text, "usage": usage}, ensure_ascii=False), encoding="utf-8")
        return text, model, usage
    raise ModelUnavailable("no vision model is available to this account: " + ", ".join(chain))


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
    chain, dead = model_chain(), set()
    report, usage_total = ["# Second transcription check", "", f"Models, in order: {', '.join(chain)}", ""], {"input_tokens": 0, "output_tokens": 0}
    for p in paths:
        adv = json.loads(p.read_text(encoding="utf-8"))
        pdf = ROOT / (adv.get("image_path") or "")
        if not adv.get("image_path") or not pdf.exists():
            report.append(f"## {adv['id']}\nno page image available; skipped\n")
            continue
        images = page_images(pdf)
        try:
            text, model, usage = cached_or_call(images, chain, dead, region, OUT / "cache")
        except ModelUnavailable as exc:
            print(f"!! {exc}", file=sys.stderr)
            report.append(f"## {adv['id']}\nNOT CHECKED: {exc}\n")
            (OUT / "REPORT.md").write_text("\n".join(report), encoding="utf-8")
            return 2
        if usage:
            for k in usage_total:
                usage_total[k] += usage[k]
            print(f"{adv['id']}: {model} {usage}")
        (OUT / f"{adv['id']}.txt").write_text(text, encoding="utf-8")
        diffs = line_diffs(adv["raw_text"], text)
        report.append(f"## {adv['id']} — {'AGREES' if not diffs else f'{len(diffs)} line(s) differ'} ({model})")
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
