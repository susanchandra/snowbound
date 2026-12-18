"""multi_claim flag tests. All sentences and places are synthetic."""

import pytest

from src.extract.schema import Mention
from src.extract.status_words import status_categories, status_keywords
from src.extract.validate import validate_mentions


def mention(**kw) -> Mention:
    """A mention with defaults."""
    base = {"kind": "point", "status": "closed", "evidence": ""}
    base.update(kw)
    return Mention.model_validate(base)


def accepted(source: str, mentions: list[Mention]):
    """Accepted ValidatedMentions."""
    return validate_mentions(source, mentions)[0]


@pytest.mark.parametrize("sentence, expected", [
    ("Road closed beyond Alpha.", {"closed"}),
    ("Traffic restored up to Bravo.", {"open"}),
    ("Only 4x4 vehicles with chains allowed.", {"restricted"}),
    ("Alpha-Bravo open, Bravo-Charlie closed.", {"open", "closed"}),
    ("Road reopened for 4X4 vehicles.", {"open", "restricted"}),
    ("अल्फा से आगे यातायात बंद है।", {"closed"}),
    ("ब्रावो तक सड़क बहाल, आगे बंद।", {"open", "closed"}),
    ("Alpha rasta band, Bravo tak bahal.", {"closed", "open"}),
    ("Alpha is close to Bravo in Charlie block.", set()),  # "close" and "block" are not status words
])
def test_status_categories(sentence, expected):
    assert status_categories(sentence) == expected


def test_keyword_positions_point_at_the_words():
    text = "Alpha open, Bravo closed."
    hits = status_keywords(text)
    assert [(text[h.start:h.end], h.category) for h in hits] == [("open", "open"), ("closed", "closed")]


def test_single_claim_sentence_is_not_flagged():
    source = "SYNTHETIC.\nTraffic is closed beyond Alpha due to snowfall."
    m = mention(kind="beyond", place="Alpha", evidence="Traffic is closed beyond Alpha due to snowfall.")
    assert accepted(source, [m])[0].flags == ()


def test_two_status_kinds_in_one_sentence_flags_but_keeps():
    source = "SYNTHETIC.\nAlpha-Bravo open, Bravo-Charlie closed."
    m = mention(kind="span", **{"from": "Alpha"}, to="Bravo", status="open",
                evidence="Alpha-Bravo open, Bravo-Charlie closed.")
    result = accepted(source, [m])
    assert len(result) == 1 and "multi_claim" in result[0].flags
    assert {c for _, _, c in result[0].highlights} == {"open", "closed"}


def test_same_sentence_two_stretches_different_statuses_flags_both():
    source = "SYNTHETIC.\nAlpha-Bravo and Bravo-Charlie: first passable, second not."
    ev = "Alpha-Bravo and Bravo-Charlie: first passable, second not."
    a = mention(kind="span", **{"from": "Alpha"}, to="Bravo", status="open", evidence=ev)
    b = mention(kind="span", **{"from": "Bravo"}, to="Charlie", status="closed", evidence=ev)
    result = accepted(source, [a, b])
    assert [v.flags for v in result] == [("multi_claim",), ("multi_claim",)]
    assert result[0].highlights == ()  # flagged by the shared evidence, no keywords to highlight


def test_same_sentence_two_stretches_same_status_not_flagged():
    source = "SYNTHETIC.\nAlpha-Bravo and Bravo-Charlie closed."
    ev = "Alpha-Bravo and Bravo-Charlie closed."
    a = mention(kind="span", **{"from": "Alpha"}, to="Bravo", evidence=ev)
    b = mention(kind="span", **{"from": "Bravo"}, to="Charlie", evidence=ev)
    assert [v.flags for v in accepted(source, [a, b])] == [(), ()]


def test_hindi_multi_claim():
    source = "परीक्षण। ब्रावो तक सड़क बहाल, आगे बंद।"
    m = mention(kind="upto", place="ब्रावो", status="open", evidence="ब्रावो तक सड़क बहाल, आगे बंद।")
    assert "multi_claim" in accepted(source, [m])[0].flags


def test_multi_claim_never_rejects():
    source = "SYNTHETIC.\nAlpha open, Bravo closed, Charlie 4x4 only."
    ms = [mention(kind="point", place=p, status=s, evidence="Alpha open, Bravo closed, Charlie 4x4 only.")
          for p, s in (("Alpha", "open"), ("Bravo", "closed"), ("Charlie", "restricted"))]
    result, rejected = validate_mentions(source, ms)
    assert len(result) == 3 and rejected == []
    assert all("multi_claim" in v.flags for v in result)


def test_conflicting_duplicate_keeps_both_flags():
    source = "SYNTHETIC.\nAlpha open, Bravo closed."
    ev = "Alpha open, Bravo closed."
    a = mention(kind="point", place="Alpha", status="open", evidence=ev)
    b = mention(kind="point", place="Alpha", status="closed", evidence=ev)
    result = accepted(source, [a, b])
    assert len(result) == 1 and result[0].flags == ("conflicting_duplicate", "multi_claim")


# --- calibration: "open" + a restriction carried by the mention is one RESTRICTED claim ----------

@pytest.mark.parametrize("evidence, status, restriction, time_window", [
    ("Alpha to Bravo open for 4x4 with chains only.", "restricted", {"vehicle": "4x4_chains"}, None),
    ("Alpha to Bravo open for 4x4 with chains only.", "open", {"vehicle": "4x4_chains"}, None),
    ("Alpha to Bravo- Open 4X4 Vehicle", "open", {"vehicle": "4x4"}, None),
    ("Alpha to Bravo open for emergency vehicles only.", "restricted", {"vehicle": "emergency_only"}, None),
    ("Alpha to Bravo: Open from 10:00 AM onwards for 4×4 vehicles", "open", {"vehicle": "4x4"}, "from 10:00 AM"),
    ("अल्फा से ब्रावो तक सड़क केवल 4x4 वाहनों के लिए बहाल।", "restricted", {"vehicle": "4x4"}, None),
])
def test_open_with_its_own_restriction_is_not_multi_claim(evidence, status, restriction, time_window):
    place_from, place_to = ("अल्फा", "ब्रावो") if "अल्फा" in evidence else ("Alpha", "Bravo")
    m = mention(kind="span", **{"from": place_from}, to=place_to, status=status,
                restriction=restriction, time_window=time_window, evidence=evidence)
    assert accepted("SYNTHETIC.\n" + evidence, [m])[0].flags == ()


def test_open_with_restriction_words_but_no_restriction_on_mention_stays_flagged():
    # The model said plain "open" and dropped the 4x4 condition: a human must look.
    ev = "Alpha to Bravo open for 4x4 with chains only."
    m = mention(kind="span", **{"from": "Alpha"}, to="Bravo", status="open", evidence=ev)
    assert "multi_claim" in accepted("SYNTHETIC.\n" + ev, [m])[0].flags


def test_two_open_words_with_restriction_stays_flagged():
    # Two "open"s may be two stretches with different conditions.
    ev = "Alpha to Bravo open, Bravo to Charlie open for 4x4 only."
    m = mention(kind="span", **{"from": "Bravo"}, to="Charlie", status="restricted",
                restriction={"vehicle": "4x4"}, evidence=ev)
    assert "multi_claim" in accepted("SYNTHETIC.\n" + ev, [m])[0].flags


def test_open_restriction_and_closed_stays_flagged():
    ev = "Alpha to Bravo open for 4x4 only, beyond Bravo closed."
    m = mention(kind="span", **{"from": "Alpha"}, to="Bravo", status="restricted",
                restriction={"vehicle": "4x4"}, evidence=ev)
    assert "multi_claim" in accepted("SYNTHETIC.\n" + ev, [m])[0].flags


def test_open_and_restricted_mentions_sharing_evidence_still_flagged():
    # The shared-evidence rule is unchanged: two statuses from one sentence go to review.
    ev = "Alpha to Bravo open for 4x4 only."
    a = mention(kind="span", **{"from": "Alpha"}, to="Bravo", status="restricted",
                restriction={"vehicle": "4x4"}, evidence=ev)
    b = mention(kind="point", place="Alpha", status="open", evidence=ev)
    assert [("multi_claim" in v.flags) for v in accepted("SYNTHETIC.\n" + ev, [a, b])] == [True, True]
