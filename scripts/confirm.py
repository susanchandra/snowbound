"""Mark advisories as confirmed by a human: python -m scripts.confirm <id> [<id> ...]

Only the owner runs this, after checking the transcript against the source on the check page.
"""

import json
import sys
from pathlib import Path

ADVISORIES = Path(__file__).resolve().parent.parent / "data" / "advisories"


def confirm(advisory_id: str) -> None:
    """Set review_status to confirmed, keeping every other field and the file's formatting."""
    path = ADVISORIES / f"{advisory_id}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["review_status"] = "confirmed"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for advisory_id in sys.argv[1:]:
        confirm(advisory_id)
        print(f"confirmed {advisory_id}")
