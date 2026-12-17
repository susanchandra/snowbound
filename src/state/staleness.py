"""Duration classes and staleness windows (CLAUDE.md section 9). Fixed rules, no AI.

The keyword lists are language data (English, Hindi, Hinglish), not geography. A native speaker should
review the Hindi entries against real advisories.
"""

import json
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Literal, Optional

from src.common.normalise import normalise

DurationClass = Literal["until_further_orders", "seasonal", "normal"]

UNTIL_FURTHER_ORDERS = (
    "until further orders", "till further orders", "until further order", "till further order",
    "until further notice", "till further notice", "until further instructions",
    "agle aadesh tak", "agle adesh tak", "agle aadeshon tak",
    "अगले आदेश", "अग्रिम आदेश", "आगामी आदेश", "आगामी आदेशों",
)
SEASONAL = (
    "winter season", "for the winter", "for the season", "entire winter", "whole winter",
    "शीतकाल", "सर्दियों", "पूरी सर्दी", "सर्दी के मौसम",
)


def duration_class(duration_text: Optional[str]) -> DurationClass:
    """Classify a stated duration by fixed keywords; anything else is "normal"."""
    if not duration_text:
        return "normal"
    text = normalise(duration_text).casefold()
    if any(k in text for k in UNTIL_FURTHER_ORDERS):
        return "until_further_orders"
    if any(k in text for k in SEASONAL):
        return "seasonal"
    return "normal"


@dataclass(frozen=True)
class StalenessRules:
    """(status, duration_class or "*") -> how long a status stays fresh."""

    windows: dict[tuple[str, str], timedelta]

    def fresh_for(self, status: str, duration: str) -> timedelta:
        """Window for an exact (status, class) row, else the (status, "*") row."""
        for key in ((status, duration), (status, "*")):
            if key in self.windows:
                return self.windows[key]
        raise ValueError(f"staleness config has no row for {status}/{duration}")


def staleness_from_dict(data: dict) -> StalenessRules:
    """Build rules from {"rules": [{"status", "duration_class", "fresh_hours"}, ...]}."""
    windows: dict[tuple[str, str], timedelta] = {}
    for row in data["rules"]:
        key = (row["status"], row["duration_class"])
        if key in windows:
            raise ValueError(f"duplicate staleness row {key}")
        windows[key] = timedelta(hours=row["fresh_hours"])
    return StalenessRules(windows)


def load_staleness(path: Path) -> StalenessRules:
    """Load data/staleness.json."""
    return staleness_from_dict(json.loads(path.read_text(encoding="utf-8")))
