"""Smoke test against a running app (deployed URL or scripts.serve_local):
ingest -> extract (cached) -> review -> publish -> state -> history -> retract -> state.

    python -m scripts.smoke <base_url> <advisory_id>      (token from env SNOWBOUND_OPERATOR_TOKEN or .env)
Exits non-zero on the first failed check; exit 3 = all checks before the model call passed and the
model is unavailable (the app answered 503 "Model unavailable").
"""

import json
import os
import sys
import urllib.request
from pathlib import Path


def token() -> str:
    if os.environ.get("SNOWBOUND_OPERATOR_TOKEN"):
        return os.environ["SNOWBOUND_OPERATOR_TOKEN"]
    for line in Path(".env").read_text(encoding="utf-8").splitlines():
        if line.startswith("SNOWBOUND_OPERATOR_TOKEN="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("no operator token")


def req(base: str, path: str, body=None, tok: str = "", raw: bool = False):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(base.rstrip("/") + path, data=data, method="POST" if data else "GET",
                               headers={"Content-Type": "application/json", "X-Operator-Token": tok})
    with urllib.request.urlopen(r, timeout=150) as res:
        text = res.read().decode("utf-8")
        return text if raw else json.loads(text)


def check(ok: bool, what: str) -> None:
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        raise SystemExit(1)


def main(base: str, advisory_id: str) -> None:
    tok = token()
    page = req(base, "/", raw=True)
    check("Not a safety guarantee" in page and len(page.encode()) < 100_000, f"guest page ({len(page.encode())} bytes)")
    try:
        req(base, "/api/publishes", tok="wrong")
        check(False, "operator route refuses a wrong token")
    except urllib.error.HTTPError as e:
        check(e.code == 401, "operator route refuses a wrong token")
    try:
        review = req(base, "/api/draft", {"advisory_id": advisory_id}, tok)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        if e.code == 503 and "Model unavailable" in body:
            print("PASS draft refused gracefully while the model is unavailable (503, nothing saved)")
            print("SMOKE OK UP TO BEDROCK: the remaining checks need a working model")
            raise SystemExit(3)
        raise
    claims = [c for m in review["mentions"] for c in m["claims"]]
    check(bool(claims), f"draft {review['publish_id']}: {len(review['mentions'])} mentions, {len(claims)} claims, "
                        f"{len(review['rejected'])} rejected")
    ids = [c["claim_id"] for c in claims if c["default_approved"]] or [claims[0]["claim_id"]]
    res = req(base, "/api/approve", {"publish_id": review["publish_id"], "claim_ids": ids}, tok)
    check(res["events"] == len(ids), f"published {res['events']} events")
    edge = next(c["edge_id"] for c in claims if c["claim_id"] in ids)
    state = {r["edge_id"]: r for r in req(base, "/api/state")}
    check(state[edge]["status"] != "UNKNOWN", f"state of {edge}: {state[edge]['line']}")
    hist = req(base, f"/api/history?edge={edge}", raw=True)
    check("Source text:" in hist, "history shows the source sentence")
    req(base, "/api/retract", {"publish_id": review["publish_id"], "reason": "smoke test"}, tok)
    after = {r["edge_id"]: r for r in req(base, "/api/state")}
    check(after[edge]["line"] != state[edge]["line"] or after[edge]["status"] == "UNKNOWN",
          f"after retract {edge}: {after[edge]['line']}")
    check("retracted" in req(base, f"/api/history?edge={edge}", raw=True), "retracted event kept in history")
    print("SMOKE OK")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
