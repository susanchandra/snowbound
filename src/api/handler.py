"""One Lambda behind a Function URL. Routes:

  GET  /                      guest page (server-rendered)        GET /operator   operator page
  GET  /api/strip?as_of=ISO   strip HTML fragment (time slider)   GET /api/history?edge=ID
  GET  /api/state?as_of=ISO   JSON rows
  operator (header X-Operator-Token must equal env OPERATOR_TOKEN):
  POST /api/draft {advisory:{...}} | {advisory_id}   GET /api/review?publish_id=
  POST /api/alias {spelling,target_id,publish_id}    POST /api/approve {publish_id,claim_ids}
  POST /api/retract {publish_id,reason}              GET  /api/publishes
"""

import base64
import hashlib
import hmac
import json
import os
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import parse_qs

from src.api.pages import guest_page, history_html, operator_page, strip_html
from src.api.service import SMOKE_PREFIX, Service, edge_label
from src.common.models import Advisory
from src.extract.parse import ExtractionError
from src.resolve.network import load_network
from src.state.display import fmt_time
from src.state.staleness import load_staleness

ROOT = Path(__file__).resolve().parent.parent.parent
DATA = ROOT / "data"


class HttpError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def lambda_extractor(cache_dir: Path) -> Callable[[Advisory], dict[str, Any]]:
    """Extraction through the same code as the CLI, cached on disk (bundled cache copied to /tmp)."""
    from src.extract.extract import call_model, run_from_text, run_to_json

    def extract(advisory: Advisory) -> dict[str, Any]:
        call = call_model(advisory, cache_dir=cache_dir)
        if not call.cached:
            print(json.dumps({"bedrock_call": advisory.id, "model": call.model, "usage": call.usage}))
        return run_to_json(run_from_text(advisory, call, dry_run=False))
    return extract


def build_service(store: Any, extractor: Optional[Callable] = None) -> Service:
    network = load_network(DATA / "network.json")
    alias_data = json.loads((DATA / "aliases.json").read_text(encoding="utf-8"))
    return Service(store, network, alias_data, load_staleness(DATA / "staleness.json"), extractor)


def advisory_from_paste(body: dict[str, Any]) -> Advisory:
    """Build an Advisory from the operator form. The id is derived from the text, so re-pasting is stable."""
    a = dict(body)
    if not (a.get("raw_text") or "").strip():
        raise HttpError(400, "paste the advisory text")
    if not a.get("published_at"):
        raise HttpError(400, "set the published time (IST)")
    if not (a.get("publisher") or "").strip():
        raise HttpError(400, "set the publisher")
    digest = hashlib.sha256(a["raw_text"].encode("utf-8")).hexdigest()[:8]
    a.setdefault("id", f"op_{a['published_at'][:10]}_{digest}")
    a.setdefault("source_url", a.get("source_url") or "")
    a.update(image_path=None, collected_by="operator", notes="", review_status="confirmed")
    try:
        return Advisory.model_validate(a)
    except Exception as e:
        raise HttpError(400, f"invalid advisory: {e}")


def parse_as_of(query: dict[str, str]) -> Optional[datetime]:
    if not query.get("as_of"):
        return None
    try:
        moment = datetime.fromisoformat(query["as_of"].replace("Z", "+00:00"))
    except ValueError:
        raise HttpError(400, "as_of must be ISO 8601")
    if moment.tzinfo is None:
        raise HttpError(400, "as_of needs a timezone")
    return moment


def route(service: Service, method: str, path: str, query: dict[str, str], headers: dict[str, str],
          body: dict[str, Any], token: str) -> tuple[int, str, Any]:
    """Returns (status, content_type, payload). Pure apart from the service."""
    path = "/" + path.strip("/")
    if method == "GET" and path == "/":
        as_of = parse_as_of(query)
        when = as_of or service.clock()
        return 200, "text/html", guest_page(service.guest_rows(as_of), f"As of {fmt_time(when)} IST.", service.time_range())
    if method == "GET" and path == "/operator":
        return 200, "text/html", operator_page()
    if method == "GET" and path == "/api/strip":
        return 200, "text/html", strip_html(service.guest_rows(parse_as_of(query)))
    test = query.get("test") == "1"  # smoke-test events: a separate set, never in the guest page itself
    if method == "GET" and path == "/api/state":
        return 200, "application/json", service.guest_rows(parse_as_of(query), test)
    if method == "GET" and path == "/api/network":
        return 200, "application/json", [{"edge_id": i, "edge": edge_label(service.network, i),
                                          "road": service.network.edges[i].road} for i in service.order]
    if method == "GET" and path == "/api/history":
        try:
            return 200, "text/html", history_html(service.edge_history(query.get("edge", ""), test))
        except KeyError:
            raise HttpError(404, "unknown edge")
    if not path.startswith("/api/"):
        raise HttpError(404, "not found")
    # Everything below changes or reveals operator data.
    given = headers.get("x-operator-token", "")
    if not token or not hmac.compare_digest(given.encode(), token.encode()):
        raise HttpError(401, "operator token required")
    try:
        if method == "POST" and path == "/api/draft":
            if body.get("advisory_id"):
                advisory = load_known_advisory(service, body["advisory_id"])
            else:
                advisory = advisory_from_paste(body.get("advisory") or {})
            try:
                draft = service.draft(advisory)
            except ExtractionError as e:
                # Contingency A: Bedrock unavailable -> a clear message, nothing saved, guest page unaffected.
                raise HttpError(503, "Model unavailable, so this advisory could not be read. Nothing was saved, and "
                                     f"the guest page is unchanged. Try again later. ({e})")
            return 200, "application/json", service.review(draft["publish_id"])
        if method == "POST" and path == "/api/manual":
            # Tier 1: no model. Same evidence checks; ValueError -> 400 with the failed check.
            if body.get("advisory_id"):
                advisory = load_known_advisory(service, body["advisory_id"])
                if advisory.review_status not in ("confirmed", "double_verified") and not advisory.id.startswith(SMOKE_PREFIX):
                    raise HttpError(400, f"advisory {advisory.id} is not confirmed yet ({advisory.review_status})")
            else:
                advisory = advisory_from_paste(body.get("advisory") or {})
            prepared = body.get("prepared_from") or ("human_labels" if body.get("from_labels") else None)
            method_name = {None: "manual", "human_labels": "manual (prepared from human labels)",
                           "reference_labels": "manual (prepared from reference labels, approved by Susan)"}.get(prepared)
            if method_name is None:
                raise HttpError(400, "prepared_from must be human_labels or reference_labels")
            draft = service.draft_manual(advisory, body.get("entries") or [], method_name)
            return 200, "application/json", service.review(draft["publish_id"])
        if method == "GET" and path == "/api/review":
            return 200, "application/json", service.review(query.get("publish_id", ""))
        if method == "POST" and path == "/api/alias":
            service.add_alias(body["spelling"], body["target_id"])
            return 200, "application/json", service.review(body["publish_id"])
        if method == "POST" and path == "/api/approve":
            events = service.approve(body["publish_id"], body.get("claim_ids", []))
            return 200, "application/json", {"publish_id": body["publish_id"], "events": len(events)}
        if method == "POST" and path == "/api/retract":
            r = service.retract(body["publish_id"], body.get("reason", ""))
            return 200, "application/json", {"publish_id": r.publish_id, "retracted_at": r.recorded_at.isoformat()}
        if method == "GET" and path == "/api/publishes":
            return 200, "application/json", service.publishes()
    except KeyError as e:
        raise HttpError(404, f"not found: {e}")
    except ValueError as e:
        raise HttpError(400, str(e))
    raise HttpError(404, "not found")


def load_known_advisory(service: Service, advisory_id: str) -> Advisory:
    """An advisory already in the store, else one of the collected files shipped with the app."""
    stored = service.store.get_advisory(advisory_id)
    if stored:
        return Advisory.model_validate(stored)
    path = DATA / "advisories" / f"{Path(advisory_id).name}.json"
    if not path.exists() or path.name.startswith("_"):
        raise HttpError(404, "unknown advisory id")
    return Advisory.model_validate(json.loads(path.read_text(encoding="utf-8")))


# --- Lambda entry -------------------------------------------------------------------------------

_SERVICE: Optional[Service] = None


def _service() -> Service:
    global _SERVICE
    if _SERVICE is None:
        from src.api.store import DynamoStore
        cache = Path("/tmp/extract-cache")
        bundled = ROOT / "extract_cache"
        if bundled.exists() and not cache.exists():
            shutil.copytree(bundled, cache)
        store = DynamoStore(os.environ["TABLE_ADVISORIES"], os.environ["TABLE_EVENTS"],
                            os.environ["TABLE_PUBLISHES"], os.environ["TABLE_ALIASES"])
        _SERVICE = build_service(store, lambda_extractor(cache))
    return _SERVICE


def respond(code: int, ctype: str, payload: Any) -> dict[str, Any]:
    body = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    cache = "public, max-age=60" if ctype == "text/html" and code == 200 else "no-store"
    return {"statusCode": code, "headers": {"Content-Type": f"{ctype}; charset=utf-8", "Cache-Control": cache,
                                            "X-Content-Type-Options": "nosniff"}, "body": body}


def log_json(**fields: Any) -> None:
    """One structured log line (CloudWatch Logs Insights can query the fields). Never logs bodies or tokens."""
    print(json.dumps({"ts": datetime.now(timezone.utc).isoformat(), **fields}, ensure_ascii=False), file=sys.stdout, flush=True)


def handle(event: dict[str, Any], service: Service, token: str) -> dict[str, Any]:
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    path = event.get("rawPath", "/")
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    query = {k: v[0] for k, v in parse_qs(event.get("rawQueryString", "")).items()}
    raw = event.get("body") or ""
    started = time.perf_counter()
    status, error = 500, None
    try:
        if event.get("isBase64Encoded"):
            raw = base64.b64decode(raw).decode("utf-8")
        body = json.loads(raw) if raw else {}
        code, ctype, payload = route(service, method, path, query, headers, body, token)
        status = code
        return respond(code, ctype, payload)
    except HttpError as e:
        status, error = e.code, str(e)[:300]
        return respond(e.code, "text/plain", str(e))
    except json.JSONDecodeError:
        status, error = 400, "body must be JSON"
        return respond(400, "text/plain", "body must be JSON")
    except Exception as e:  # unexpected: log, then re-raise so the Lambda Errors metric (and alarm) sees it
        error = f"{type(e).__name__}: {e}"[:300]
        raise
    finally:
        log_json(level="error" if status >= 500 else "warn" if status >= 400 else "info", method=method,
                 path=path, status=status, ms=round((time.perf_counter() - started) * 1000, 1),
                 request_id=event.get("requestContext", {}).get("requestId"), error=error)


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    return handle(event, _service(), os.environ.get("OPERATOR_TOKEN", ""))
