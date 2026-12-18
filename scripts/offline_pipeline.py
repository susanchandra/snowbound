"""Run the whole pipeline offline on SYNTHETIC responses (tests/fixtures/offline/): no AWS, no cost.

    python -m scripts.offline_pipeline            # extract --dry-run -> validate -> resolve -> publish
                                                   # -> guest page HTML -> smoke checks, all local
    python -m scripts.serve_local --store out/offline/store   # then look at it in a browser

The responses are hand-written test inputs, not model output: they exercise the plumbing (span, beyond,
upto, Hindi, a rejected fragment, an unmapped place) and are never used for metrics.
"""

import json
import shutil
import sys
from pathlib import Path

from src.api.handler import build_service
from src.api.store import LocalStore
from src.extract import extract

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures" / "offline"
OUT = ROOT / "out" / "offline"


def main() -> int:
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "extract" / "raw").mkdir(parents=True)
    ids = sorted(p.stem for p in FIX.glob("*.json"))
    for aid in ids:
        data = json.loads((FIX / f"{aid}.json").read_text(encoding="utf-8"))
        data.pop("_SYNTHETIC", None)
        (OUT / "extract" / "raw" / f"{aid}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    # 1. extraction replay + evidence validation (the same CLI the live run uses)
    code = extract.main(["--dry-run", "--include-pending", "--out", str(OUT / "extract"),
                         *[str(ROOT / "data" / "advisories" / f"{a}.json") for a in ids]])
    if code:
        return code
    # 2. publish in publish-time order, approving the default (stated, no review flag) claims
    service = build_service(LocalStore(OUT / "store"))
    runs = [json.loads((OUT / "extract" / f"{a}.json").read_text(encoding="utf-8")) for a in ids]
    totals = {"accepted": 0, "rejected": 0, "events": 0, "unmapped": set()}
    for run in sorted(runs, key=lambda r: r["published_at"]):
        advisory = extract.load_advisory(ROOT / "data" / "advisories" / f"{run['advisory_id']}.json")
        pub = service.draft(advisory, run=run)
        review = service.review(pub["publish_id"])
        ids_ok = [c["claim_id"] for m in review["mentions"] for c in m["claims"] if c["default_approved"]]
        events = service.approve(pub["publish_id"], ids_ok)
        totals["accepted"] += len(run["accepted"])
        totals["rejected"] += len(run["rejected"])
        totals["events"] += len(events)
        totals["unmapped"] |= set(review["unmapped"])
        print(f"published {run['advisory_id']}: {len(events)} events, unmapped {review['unmapped']}, "
              f"rejected {[r['reason'] for r in run['rejected']]}")
    # 3. guest view
    rows = service.guest_rows()
    from src.api.pages import guest_page
    html = guest_page(rows, "offline run", service.time_range())
    (OUT / "guest.html").write_text(html, encoding="utf-8")
    counts = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print(f"mentions accepted {totals['accepted']}, rejected {totals['rejected']}, events {totals['events']}, "
          f"unmapped {sorted(totals['unmapped'])}")
    print(f"guest strip: {counts}; page {len(html.encode())} bytes -> {OUT / 'guest.html'}")
    assert totals["rejected"] >= 1, "the synthetic fragment should be rejected"
    assert counts.get("CLOSED") and counts.get("RESTRICTED"), "expected closed and restricted stretches"
    print("OFFLINE PIPELINE OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
