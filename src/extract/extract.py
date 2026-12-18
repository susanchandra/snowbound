"""Extract road mentions from advisories with Claude on Amazon Bedrock, then validate them.

Usage:
    python -m src.extract.extract data/advisories/<id>.json [more.json ...]
    python -m src.extract.extract --dry-run [--response saved.json] data/advisories/<id>.json

--dry-run never calls Bedrock. It replays a saved raw model response: the file given with --response,
or out/extract/raw/<id>.json, which every live run saves.

Environment:
    AWS_REGION                     default ap-south-1
    SNOWBOUND_MODEL_ID             default anthropic.claude-haiku-5-5
    SNOWBOUND_FALLBACK_MODEL_ID    default apac.amazon.nova-lite-v1:0; used only if Bedrock refuses
    (a model ID starting "ollama:" runs locally via Strands Agents + Ollama: contingency B only)
                                   the main model (access not granted). Set to "" to disable.
    SNOWBOUND_EFFORT               default medium (low | medium | high)
    SNOWBOUND_PRICE_INPUT_PER_MTOK, SNOWBOUND_PRICE_OUTPUT_PER_MTOK
                                   USD per million tokens from the Bedrock pricing page; if unset the
                                   call log records tokens only and cost_usd is null.
AWS credentials come from the normal AWS chain (profile, env vars) or AWS_BEARER_TOKEN_BEDROCK.

Every response is cached in out/extract/cache/<sha256 of model+prompt+text>.json; the same input is
never sent twice (delete the cache file to force a new call).

No temperature is sent: Claude Haiku 5.5 rejects non-default sampling values with a 400.
Repeatability comes from structured outputs plus the deterministic validation that follows.
"""

import argparse
import hashlib
import json
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from src.common.models import REVIEWED, Advisory
from src.extract.parse import ExtractionError, parse_model_output
from src.extract.prompt import SYSTEM_PROMPT, user_message
from src.extract.schema import ExtractionResult, Mention
from src.extract.validate import Rejection, ValidatedMention, validate_mentions

DEFAULT_REGION = "ap-south-1"
DEFAULT_MODEL = "anthropic.claude-haiku-5-5"
DEFAULT_FALLBACK_MODEL = "apac.amazon.nova-lite-v1:0"
TIMEOUT_SECONDS = 60.0
MAX_RETRIES = 1  # the SDK retries once with exponential backoff on timeouts, 429 and 5xx
OUT_DIR = Path("out/extract")


@dataclass
class ModelCall:
    """What one model call returned."""

    raw_text: str
    model: str
    usage: dict[str, int] = field(default_factory=dict)
    cached: bool = False


@dataclass
class ExtractionRun:
    """Result of extracting one advisory."""

    advisory: Advisory
    model: str
    accepted: list[ValidatedMention]
    rejected: list[Rejection]
    usage: dict[str, int]
    dry_run: bool


# --- loading -------------------------------------------------------------------------------

def load_advisory(path: Path) -> Advisory:
    """Load and validate an advisory file."""
    return Advisory.model_validate_json(path.read_text(encoding="utf-8"))


def advisory_paths(args: list[str]) -> list[Path]:
    """Expand the given paths, skipping template files whose name starts with '_'."""
    return [Path(a) for a in args if not Path(a).name.startswith("_")]


# --- model call ----------------------------------------------------------------------------

def access_error_message(exc: Exception, model: str, region: str) -> Optional[str]:
    """Turn common setup failures into an actionable message; None if not a setup failure."""
    import anthropic

    if isinstance(exc, (anthropic.PermissionDeniedError, anthropic.NotFoundError)):
        return (f"Bedrock refused model '{model}' in {region} ({type(exc).__name__}). "
                "Check that model access is granted in the Bedrock console (Model access) for this "
                "region, and that SNOWBOUND_MODEL_ID is correct.")
    if isinstance(exc, anthropic.AuthenticationError):
        return "AWS credentials were rejected. Run `aws configure` or refresh your session."
    if type(exc).__name__ in ("NoCredentialsError", "CredentialsError"):
        return "No AWS credentials found. Run `aws configure` (region ap-south-1) first."
    if isinstance(exc, anthropic.APITimeoutError):
        return f"Bedrock did not answer within {TIMEOUT_SECONDS:.0f}s (after {MAX_RETRIES} retry)."
    return None


def response_text(response: Any) -> str:
    """Join the text blocks of a response (thinking blocks are skipped)."""
    return "".join(block.text for block in response.content if block.type == "text")


class ModelAccessError(ExtractionError):
    """Bedrock refused the model itself (access not granted, wrong ID), as opposed to a bad answer."""


def advisory_message(advisory: Advisory) -> str:
    """The user turn for this advisory."""
    return user_message(advisory.raw_text, advisory.published_at.isoformat(), advisory.publisher)


def request_key(model: str, advisory: Advisory) -> str:
    """Hash of everything that determines the model's input; the cache key."""
    if model.startswith(LOCAL_PREFIX):  # local models get their own prompt and schema (local_contract.py)
        from src.extract.local_contract import LOCAL_SYSTEM_PROMPT, LocalExtraction
        prompt, schema = LOCAL_SYSTEM_PROMPT, LocalExtraction.model_json_schema()
    else:
        prompt, schema = SYSTEM_PROMPT, ExtractionResult.model_json_schema()
    payload = json.dumps([model, prompt, advisory_message(advisory), schema], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def call_claude(advisory: Advisory, model: str, region: str) -> ModelCall:
    """Claude on Bedrock with structured output. Raises ExtractionError with a clear message."""
    import anthropic
    from anthropic import AnthropicBedrockMantle  # imported here so tests and dry runs need no AWS

    try:
        client = AnthropicBedrockMantle(aws_region=region, timeout=TIMEOUT_SECONDS, max_retries=MAX_RETRIES)
        response = client.messages.parse(
            model=model,
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": advisory_message(advisory)}],
            output_config={"effort": os.environ.get("SNOWBOUND_EFFORT", "medium")},
            output_format=ExtractionResult,
        )
    except Exception as exc:
        message = access_error_message(exc, model, region)
        if message and isinstance(exc, (anthropic.PermissionDeniedError, anthropic.NotFoundError)):
            raise ModelAccessError(message) from exc
        if message:
            raise ExtractionError(message) from exc
        raise
    if response.stop_reason == "refusal":
        raise ExtractionError(f"model refused: {response.stop_details}")
    if response.stop_reason == "max_tokens":
        raise ExtractionError("model output was cut off at max_tokens")
    usage = {"input_tokens": response.usage.input_tokens, "output_tokens": response.usage.output_tokens}
    return ModelCall(response_text(response), model, usage)


def nova_system_prompt() -> str:
    """Nova has no structured-output helper here: append the JSON schema and ask for JSON only."""
    schema = json.dumps(ExtractionResult.model_json_schema(by_alias=True), ensure_ascii=False)
    return (f"{SYSTEM_PROMPT}\n\nReply with one JSON object and nothing else, matching this JSON "
            f"schema exactly:\n{schema}")


def call_nova(advisory: Advisory, model: str, region: str) -> ModelCall:
    """Amazon Nova via the Bedrock Converse API. Its JSON is parsed and validated like Claude's."""
    import boto3
    from botocore.config import Config
    from botocore.exceptions import BotoCoreError, ClientError

    client = boto3.client("bedrock-runtime", region_name=region, config=Config(
        read_timeout=TIMEOUT_SECONDS, retries={"max_attempts": MAX_RETRIES + 1, "mode": "standard"}))
    try:
        response = client.converse(
            modelId=model,
            system=[{"text": nova_system_prompt()}],
            messages=[{"role": "user", "content": [{"text": advisory_message(advisory)}]}],
            inferenceConfig={"maxTokens": 8000},
        )
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        raise ExtractionError(f"Bedrock refused '{model}' in {region}: {code}. Check Model access.") from exc
    except BotoCoreError as exc:
        raise ExtractionError(f"Bedrock call to '{model}' failed: {exc}") from exc
    if response.get("stopReason") == "max_tokens":
        raise ExtractionError("model output was cut off at max_tokens")
    text = "".join(part.get("text", "") for part in response["output"]["message"]["content"])
    usage = response.get("usage", {})
    return ModelCall(strip_code_fence(text), model,
                     {"input_tokens": usage.get("inputTokens", 0), "output_tokens": usage.get("outputTokens", 0)})


def strip_code_fence(text: str) -> str:
    """Remove a ```json ... ``` wrapper if the model added one."""
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = t.rsplit("```", 1)[0]
    return t.strip()


LOCAL_PREFIX = "ollama:"  # contingency B: e.g. "ollama:qwen3:4b" (docs/CONTINGENCY.md); never the default


def call_local(advisory: Advisory, model: str, region: str) -> ModelCall:
    """A local open-source model through Strands Agents + Ollama (contingency B, only on Susan's "go B").

    The Claude prompt plus one synthetic worked example, and a stricter schema (place fields required
    per kind), both in local_contract.py and used only here; the schema is sent as Ollama's `format`, so
    decoding is constrained to it. The answer is converted back to the normal contract. The answer is re-serialised to JSON and then parsed and validated exactly
    like every other model's (evidence check, whole sentence, places, multi_claim). Local calls cost
    nothing, so usage is logged as 0 tokens.
    """
    import asyncio

    try:
        from strands.models.ollama import OllamaModel
    except ImportError as exc:  # e.g. on Lambda: local models run only on the operator's laptop
        raise ModelAccessError(f"local model '{model}' is not available here (strands-agents not installed)") from exc

    host = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
    local = OllamaModel(host, model_id=model.removeprefix(LOCAL_PREFIX), keep_alive="10m", max_tokens=4000,
                        options={"num_ctx": 8192},
                        additional_args={"think": os.environ.get("SNOWBOUND_LOCAL_THINK", "0") == "1"})
    prompt = [{"role": "user", "content": [{"text": advisory_message(advisory)}]}]

    from src.extract.local_contract import LOCAL_SYSTEM_PROMPT, LocalExtraction, to_contract

    async def run() -> ExtractionResult:
        result = None
        async for event in local.structured_output(LocalExtraction, prompt, system_prompt=LOCAL_SYSTEM_PROMPT):
            result = event.get("output", result)
        if result is None:
            raise ExtractionError(f"local model '{model}' returned no output")
        return to_contract(result)

    try:
        result = asyncio.run(run())
    except ExtractionError:
        raise
    except (ConnectionError, OSError) as exc:
        raise ModelAccessError(f"Ollama is not reachable at {host} for '{model}' ({exc}). Start it: ollama serve") from exc
    except Exception as exc:
        if "not found" in str(exc).lower():
            raise ModelAccessError(f"local model '{model}' is not pulled: ollama pull {model.removeprefix(LOCAL_PREFIX)}") from exc
        raise ExtractionError(f"local model '{model}' failed: {exc}") from exc
    raw = json.dumps(result.model_dump(by_alias=True), ensure_ascii=False)
    return ModelCall(raw, model, {"input_tokens": 0, "output_tokens": 0})


def call_one(advisory: Advisory, model: str, region: str) -> ModelCall:
    """Route to the right API for the model ID."""
    if model.startswith(LOCAL_PREFIX):
        return call_local(advisory, model, region)
    if model.startswith("amazon.nova") or ".amazon.nova" in model:
        return call_nova(advisory, model, region)
    return call_claude(advisory, model, region)


def call_model(advisory: Advisory, cache_dir: Optional[Path] = None) -> ModelCall:
    """Main model, or the fallback if Bedrock refuses the main model. Cached by request hash."""
    region = os.environ.get("AWS_REGION", DEFAULT_REGION)
    models = [os.environ.get("SNOWBOUND_MODEL_ID", DEFAULT_MODEL)]
    fallback = os.environ.get("SNOWBOUND_FALLBACK_MODEL_ID", DEFAULT_FALLBACK_MODEL)
    if fallback:
        models.append(fallback)
    for model in models:
        cached = read_cache(cache_dir, request_key(model, advisory))
        if cached:
            return cached
    for i, model in enumerate(models):
        try:
            call = call_one(advisory, model, region)
        except ModelAccessError as exc:
            if i + 1 < len(models):
                print(f"!! {exc}\n   falling back to {models[i + 1]}", file=sys.stderr)
                continue
            raise
        write_cache(cache_dir, request_key(model, advisory), call)
        return call
    raise ExtractionError("no model configured")


def read_cache(cache_dir: Optional[Path], key: str) -> Optional[ModelCall]:
    """A cached response for this request, if any."""
    path = cache_dir / f"{key}.json" if cache_dir else None
    if not path or not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return ModelCall(data["raw_text"], data["model"], data["usage"], cached=True)


def write_cache(cache_dir: Optional[Path], key: str, call: ModelCall) -> None:
    """Store a response so the same request is never sent again."""
    if cache_dir:
        cache_dir.mkdir(parents=True, exist_ok=True)
        (cache_dir / f"{key}.json").write_text(json.dumps(
            {"model": call.model, "usage": call.usage, "raw_text": call.raw_text}, ensure_ascii=False), encoding="utf-8")


# --- cost log ------------------------------------------------------------------------------

def cost_usd(usage: dict[str, int]) -> Optional[float]:
    """Cost from prices set in the environment; None if prices are not configured."""
    price_in = os.environ.get("SNOWBOUND_PRICE_INPUT_PER_MTOK")
    price_out = os.environ.get("SNOWBOUND_PRICE_OUTPUT_PER_MTOK")
    if not price_in or not price_out:
        return None
    return (usage["input_tokens"] * float(price_in) + usage["output_tokens"] * float(price_out)) / 1_000_000


def log_call(advisory_id: str, call: ModelCall, out_dir: Path) -> None:
    """Append one line per live call to out_dir/calls.jsonl."""
    entry = {
        "at": datetime.now(timezone.utc).isoformat(),
        "advisory_id": advisory_id,
        "model": call.model,
        **call.usage,
        "cost_usd": cost_usd(call.usage),
    }
    with (out_dir / "calls.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


# --- pipeline ------------------------------------------------------------------------------

def run_from_text(advisory: Advisory, call: ModelCall, dry_run: bool) -> ExtractionRun:
    """Parse and validate a raw model response for one advisory."""
    mentions, schema_rejections = parse_model_output(call.raw_text)
    accepted, rejected = validate_mentions(advisory.raw_text, mentions)
    return ExtractionRun(advisory, call.model, accepted, schema_rejections + rejected, call.usage, dry_run)


def extract_live(advisory: Advisory, out_dir: Path) -> ExtractionRun:
    """Call the model, save the raw response for replay, log tokens, validate."""
    call = call_model(advisory, cache_dir=out_dir / "cache")
    raw_dir = out_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / f"{advisory.id}.json").write_text(call.raw_text, encoding="utf-8")
    if not call.cached:
        log_call(advisory.id, call, out_dir)
    return run_from_text(advisory, call, dry_run=False)


def extract_dry(advisory: Advisory, response_path: Path) -> ExtractionRun:
    """Validate a saved model response without calling Bedrock."""
    if not response_path.exists():
        raise ExtractionError(f"no saved response at {response_path}")
    call = ModelCall(response_path.read_text(encoding="utf-8"), model="dry-run")
    return run_from_text(advisory, call, dry_run=True)


# --- output --------------------------------------------------------------------------------

def mention_json(m: Mention) -> dict[str, Any]:
    """Serialise a mention using the contract's field names ("from", not "from_")."""
    return m.model_dump(by_alias=True)


def rejection_json(r: Rejection) -> dict[str, Any]:
    """Serialise a rejection, with the mention if it parsed, else the raw item."""
    return {"reason": r.reason, "detail": r.detail,
            "mention": mention_json(r.mention) if r.mention else None, "raw": r.raw}


def run_to_json(run: ExtractionRun) -> dict[str, Any]:
    """Serialise a run for out/extract/<id>.json. Advisory metadata is copied for eval and events."""
    a = run.advisory
    return {
        "advisory_id": a.id,
        "source_type": a.source_type,
        "language": a.language,
        "review_status": a.review_status,
        "published_at": a.published_at.isoformat(),
        "model": run.model,
        "dry_run": run.dry_run,
        "usage": run.usage,
        "accepted": [{"flags": list(v.flags), "highlights": [list(h) for h in v.highlights],
                      **mention_json(v.mention)} for v in run.accepted],
        "rejected": [rejection_json(r) for r in run.rejected],
    }


def print_summary(run: ExtractionRun) -> None:
    """Print a short human-readable summary, including every rejection."""
    print(f"\n== {run.advisory.id}  ({run.model}, {run.usage or 'no usage'})")
    print(f"   accepted: {len(run.accepted)}   rejected: {len(run.rejected)}")
    for v in run.accepted:
        m = v.mention
        where = f"{m.from_} -> {m.to}" if m.kind == "span" else (m.place or m.road)
        flags = f" [{', '.join(v.flags)}]" if v.flags else ""
        print(f"   + {m.kind:<6} {where!s:<30} {m.status:<10}{flags} | {m.evidence}")
    for r in run.rejected:
        shown = r.mention.evidence if r.mention else r.raw
        print(f"   - [{r.reason}] {r.detail} | {shown}")


def write_run(run: ExtractionRun, out_dir: Path) -> Path:
    """Write the run JSON and return its path."""
    path = out_dir / f"{run.advisory.id}.json"
    path.write_text(json.dumps(run_to_json(run), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Command-line arguments."""
    p = argparse.ArgumentParser(description="Extract and validate road mentions from advisories.")
    p.add_argument("advisories", nargs="+", help="advisory JSON files")
    p.add_argument("--dry-run", action="store_true", help="replay a saved response; do not call Bedrock")
    p.add_argument("--response", type=Path, help="saved raw response (dry run, single advisory only)")
    p.add_argument("--out", type=Path, default=OUT_DIR, help="output directory")
    p.add_argument("--include-pending", action="store_true",
                   help="also extract advisories not yet confirmed by a human (never used for eval)")
    args = p.parse_args(argv)
    if args.response and (not args.dry_run or len(args.advisories) != 1):
        p.error("--response needs --dry-run and exactly one advisory")
    return args


def main(argv: list[str]) -> int:
    """Extract every advisory given on the command line. Returns a process exit code."""
    args = parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    failures = 0
    for path in advisory_paths(args.advisories):
        advisory = load_advisory(path)
        if advisory.review_status not in REVIEWED and not args.include_pending:
            print(f"skip {advisory.id}: review_status={advisory.review_status}")
            continue
        try:
            if args.dry_run:
                run = extract_dry(advisory, args.response or args.out / "raw" / f"{advisory.id}.json")
            else:
                run = extract_live(advisory, args.out)
        except ExtractionError as exc:
            print(f"\n!! {advisory.id}: {exc}", file=sys.stderr)
            failures += 1
            continue
        write_run(run, args.out)
        print_summary(run)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
