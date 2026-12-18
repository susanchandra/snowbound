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


SMOKE_TEXT = "SYNTHETIC SMOKE TEST, NOT A REAL ADVISORY.\nSissu to Tandi closed due to snowfall (smoke test)."


def manual_path(base: str, tok: str) -> None:
    """Tier 1 end to end on the live app with a SYNTHETIC smoke_ advisory: its events are a separate set
    (folded only with ?test=1), so the guest page never shows them; retracted at the end."""
    from datetime import datetime, timezone
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    guest_before = req(base, "/api/state")
    adv = {"id": f"smoke_{stamp}", "publisher": "Snowbound smoke test", "source_type": "district_admin",
           "published_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "language": "en",
           "raw_text": SMOKE_TEXT}
    entry = {"edge_ids": ["SISSU__TANDI"], "status": "CLOSED", "evidence": "Sissu to Tandi closed due to snowfall (smoke test)."}
    try:
        req(base, "/api/manual", {"advisory": adv, "entries": [dict(entry, evidence="closed due to snowfall")]}, tok)
        check(False, "manual entry refuses a fragment")
    except urllib.error.HTTPError as e:
        check(e.code == 400 and "partial_sentence" in e.read().decode(), "manual entry refuses a fragment (400 partial_sentence)")
    review = req(base, "/api/manual", {"advisory": adv, "entries": [entry]}, tok)
    ids = [c["claim_id"] for m in review["mentions"] for c in m["claims"]]
    check(review["method"] == "manual" and len(ids) == 1, f"manual draft {review['publish_id']}")
    check(req(base, "/api/approve", {"publish_id": review["publish_id"], "claim_ids": ids}, tok)["events"] == 1,
          "manual publish wrote 1 event")
    test_state = {r["edge_id"]: r for r in req(base, "/api/state?test=1")}
    check(test_state["SISSU__TANDI"]["status"] == "CLOSED", f"test state: {test_state['SISSU__TANDI']['line']}")
    check(req(base, "/api/state") == guest_before, "guest state unchanged by the smoke entry")
    check("Entered by the operator" in req(base, "/api/history?edge=SISSU__TANDI&test=1", raw=True), "history shows the method")
    req(base, "/api/retract", {"publish_id": review["publish_id"], "reason": "smoke test"}, tok)
    after = {r["edge_id"]: r for r in req(base, "/api/state?test=1")}
    check(after["SISSU__TANDI"]["status"] == "UNKNOWN", "smoke entry retracted")
    print("MANUAL PATH OK")


def main(base: str, advisory_id: str) -> None:
    tok = token()
    page = req(base, "/", raw=True)
    check("Not a safety guarantee" in page and len(page.encode()) < 100_000, f"guest page ({len(page.encode())} bytes)")
    try:
        req(base, "/api/publishes", tok="wrong")
        check(False, "operator route refuses a wrong token")
    except urllib.error.HTTPError as e:
        check(e.code == 401, "operator route refuses a wrong token")
    manual_path(base, tok)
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
