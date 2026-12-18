"""Tests for normalisation and evidence validation.

All texts and place names here (Alpha, Bravo, Charlie, अल्फा, ब्रावो) are synthetic test strings.
They are not real advisories or places and must never be used as data.
"""

import unicodedata

from src.common.normalise import name_key, normalise, normalise_keep_breaks
from src.extract.schema import ExtractionResult, Mention
from src.extract.validate import validate_mentions

SOURCE_EN = (
    "SYNTHETIC TEST TEXT. Traffic is closed beyond  Alpha   due to snowfall.\n"
    "Only 4X4 vehicles with chains are allowed from Bravo–Charlie today.\n"
    "Road is not closed beyond Charlie.\n"
    "- Delta road blocked\n"
    "Bravo - Echo open for all vehicles."
)
SOURCE_HI = "परीक्षण पाठ। अल्फा से आगे यातायात बंद है। ब्रावो तक ४x४ वाहन चल सकते हैं।"
SOURCE_MIXED = "SYNTHETIC. Alpha se aage rasta band hai. अल्फा से आगे यातायात बंद है।"


def mention(**kw) -> Mention:
    """Build a mention with defaults for the fields a test doesn't care about."""
    base = {"kind": "point", "status": "closed", "evidence": ""}
    base.update(kw)
    return Mention.model_validate(base)


def accepted_mentions(source: str, mentions: list[Mention]) -> list[Mention]:
    """Return only the accepted mentions."""
    return [v.mention for v in validate_mentions(source, mentions)[0]]


def reasons(source: str, mentions: list[Mention]) -> list[str]:
    """Return the rejection reasons, in order."""
    return [r.reason for r in validate_mentions(source, mentions)[1]]


BEYOND_ALPHA = "Traffic is closed beyond Alpha due to snowfall."


# --- normalise -----------------------------------------------------------------------------

def test_normalise_collapses_whitespace_and_newlines():
    assert normalise("a  b\n\tc ") == "a b c"


def test_normalise_quotes_and_dashes():
    assert normalise("“Alpha–Bravo” it’s") == "\"Alpha-Bravo\" it's"


def test_normalise_nfc_makes_decomposed_devanagari_equal():
    word = "क़"
    assert normalise(unicodedata.normalize("NFD", word)) == normalise(word)


def test_normalise_strips_zero_width_space():
    assert normalise("Al​pha") == "Alpha"


def test_normalise_devanagari_digits_and_4x4_variants():
    for variant in ("4x4", "4X4", "4×4", "4 x 4", "४x४", "४×४"):
        assert normalise(variant) == "4x4", variant
    assert normalise("Box4X4") == "Box4X4"  # not a standalone 4x4


def test_keep_breaks_has_same_length_and_positions():
    text = "a  b\n\n c\t4 X 4 “q”"
    flat, breaks = normalise(text), normalise_keep_breaks(text)
    assert len(flat) == len(breaks)
    assert breaks == "a b\nc 4x4 \"q\""


def test_name_key_ignores_case_space_hyphen_punctuation_not_script():
    assert name_key("Bravo-Charlie") == name_key("bravo charlie") == name_key("BRAVO  CHARLIE.")
    assert name_key("अल्फा") != name_key("Alpha")


# --- evidence must be real ------------------------------------------------------------------

def test_accepts_exact_sentence_despite_whitespace_differences():
    m = mention(kind="beyond", place="Alpha", evidence=BEYOND_ALPHA)
    assert accepted_mentions(SOURCE_EN, [m]) == [m]


def test_accepts_dash_and_4x4_variants_in_evidence():
    m = mention(kind="span", **{"from": "Bravo"}, to="Charlie", status="restricted",
                evidence="Only 4x4 vehicles with chains are allowed from Bravo-Charlie today.")
    assert accepted_mentions(SOURCE_EN, [m]) == [m]


def test_rejects_paraphrased_evidence():
    m = mention(kind="beyond", place="Alpha", evidence="Road closed beyond Alpha because of snow.")
    assert reasons(SOURCE_EN, [m]) == ["rejected_evidence"]


def test_rejects_evidence_under_10_chars_even_if_real():
    source = "SYNTHETIC.\nAlpha cut\n"
    m = mention(kind="point", place="Alpha", evidence="Alpha cut")  # 9 chars, really in the source
    _, rejected = validate_mentions(source, [m])
    assert rejected[0].reason == "rejected_evidence" and "shorter" in rejected[0].detail


def test_rejects_evidence_that_is_only_a_place_name():
    source = "SYNTHETIC.\nBravo-Charlie\nBravo-Charlie closed."
    m = mention(kind="span", **{"from": "Bravo"}, to="Charlie", evidence="Bravo-Charlie")
    assert reasons(source, [m]) == ["rejected_evidence"]


# --- evidence must be a whole sentence ------------------------------------------------------

def test_rejects_fragment_that_drops_a_negation():
    m = mention(kind="beyond", place="Charlie", evidence="closed beyond Charlie.")
    assert reasons(SOURCE_EN, [m]) == ["partial_sentence"]


def test_rejects_fragment_cut_mid_sentence():
    m = mention(kind="beyond", place="Alpha", evidence="Traffic is closed beyond Alpha")
    assert reasons(SOURCE_EN, [m]) == ["partial_sentence"]


def test_accepts_line_without_punctuation_and_bullet_line():
    m = mention(kind="point", place="Delta", evidence="Delta road blocked")
    assert accepted_mentions(SOURCE_EN, [m]) == [m]


def test_accepts_a_quoted_line_without_its_quote_marks():
    """Calibration 18 Dec (qwen2.5:7b on a Kullu order): the order's line is the whole sentence in quotes.
    Leaving out only the quote marks drops nothing, so it is not a fragment. Curly quotes normalise to "."""
    for q1, q2 in (('"', '"'), ("\u201c", "\u201d"), ("'", "'")):
        source = f"SYNTHETIC ORDER.\ndo hereby order:\n{q1}No vehicles shall move beyond Alpha till 10/04/2024.{q2}\nIssued."
        m = mention(kind="beyond", place="Alpha", evidence="No vehicles shall move beyond Alpha till 10/04/2024.")
        assert accepted_mentions(source, [m]) == [m]


def test_a_quote_mid_sentence_is_still_not_a_start():
    source = 'SYNTHETIC ORDER.\nIt is ordered that "no vehicles shall move beyond Alpha" today.'
    m = mention(kind="beyond", place="Alpha", evidence='no vehicles shall move beyond Alpha" today.')
    assert reasons(source, [m]) == ["partial_sentence"]
    m2 = mention(kind="beyond", place="Alpha", evidence="no vehicles shall move beyond Alpha")
    assert reasons(source, [m2]) == ["partial_sentence"]


def test_rejects_fragment_after_inline_hyphen():
    m = mention(kind="point", place="Echo", status="open", evidence="Echo open for all vehicles.")
    assert reasons(SOURCE_EN, [m]) == ["partial_sentence"]


# --- evidence must be about this stretch ----------------------------------------------------

def test_rejects_real_sentence_about_a_different_stretch():
    m = mention(kind="beyond", place="Bravo", evidence=BEYOND_ALPHA)
    assert reasons(SOURCE_EN, [m]) == ["place_not_in_evidence"]


def test_known_limit_two_stretches_in_one_sentence_passes():
    """Code cannot tell which status belongs to which stretch in one sentence.

    This documents the limit: the wrong pairing is accepted, so operator review and eval must catch it.
    """
    source = "SYNTHETIC. Alpha-Bravo open, Bravo-Charlie closed."
    wrong = mention(kind="span", **{"from": "Alpha"}, to="Bravo", status="closed",
                    evidence="Alpha-Bravo open, Bravo-Charlie closed.")
    assert accepted_mentions(source, [wrong]) == [wrong]


# --- duplicates and contradictions ----------------------------------------------------------

def test_exact_duplicate_is_dropped():
    m = mention(kind="beyond", place="Alpha", evidence=BEYOND_ALPHA)
    accepted, rejected = validate_mentions(SOURCE_EN, [m, m.model_copy()])
    assert len(accepted) == 1 and [r.reason for r in rejected] == ["duplicate"]


def test_same_evidence_conflicting_status_keeps_the_warning_and_flags_it():
    open_ = mention(kind="beyond", place="Alpha", status="open", evidence=BEYOND_ALPHA)
    closed = mention(kind="beyond", place="Alpha", status="closed", evidence=BEYOND_ALPHA)
    accepted, rejected = validate_mentions(SOURCE_EN, [open_, closed])
    assert [v.mention.status for v in accepted] == ["closed"]
    assert accepted[0].flags == ("conflicting_duplicate",)
    assert [r.reason for r in rejected] == ["conflicting_duplicate"]


def test_same_evidence_different_places_are_both_kept():
    source = "SYNTHETIC. Alpha-Bravo open, Bravo-Charlie closed."
    ev = "Alpha-Bravo open, Bravo-Charlie closed."
    a = mention(kind="span", **{"from": "Alpha"}, to="Bravo", status="open", evidence=ev)
    b = mention(kind="span", **{"from": "Bravo"}, to="Charlie", status="closed", evidence=ev)
    assert accepted_mentions(source, [a, b]) == [a, b]


# --- Hindi and mixed scripts ----------------------------------------------------------------

def test_accepts_hindi_evidence_and_place():
    m = mention(kind="beyond", place="अल्फा", evidence="अल्फा से आगे यातायात बंद है।")
    assert accepted_mentions(SOURCE_HI, [m]) == [m]


def test_rejects_translated_evidence_for_hindi_source():
    m = mention(kind="beyond", place="Alpha", evidence="Traffic is closed beyond Alpha.")
    assert reasons(SOURCE_HI, [m]) == ["rejected_evidence"]


def test_hindi_decomposed_source_still_matches():
    m = mention(kind="beyond", place="अल्फा", evidence="अल्फा से आगे यातायात बंद है।")
    assert accepted_mentions(unicodedata.normalize("NFD", SOURCE_HI), [m]) == [m]


def test_devanagari_digits_match_ascii_digits_in_evidence():
    m = mention(kind="upto", place="ब्रावो", status="restricted", evidence="ब्रावो तक 4x4 वाहन चल सकते हैं।")
    assert accepted_mentions(SOURCE_HI, [m]) == [m]


def test_mixed_script_place_must_match_the_script_of_its_evidence():
    latin_ok = mention(kind="beyond", place="Alpha", evidence="Alpha se aage rasta band hai.")
    deva_ok = mention(kind="beyond", place="अल्फा", evidence="अल्फा से आगे यातायात बंद है।")
    transliterated = mention(kind="beyond", place="Alpha", evidence="अल्फा से आगे यातायात बंद है।")
    accepted, rejected = validate_mentions(SOURCE_MIXED, [latin_ok, deva_ok, transliterated])
    assert [v.mention for v in accepted] == [latin_ok, deva_ok]
    assert [r.reason for r in rejected] == ["place_not_in_evidence"]


# --- shape checks ---------------------------------------------------------------------------

def test_rejects_span_without_to():
    m = mention(kind="span", **{"from": "Alpha"}, evidence=BEYOND_ALPHA)
    assert reasons(SOURCE_EN, [m]) == ["shape"]


def test_rejects_point_without_place():
    assert reasons(SOURCE_EN, [mention(kind="point", evidence=BEYOND_ALPHA)]) == ["shape"]


def test_rejects_beyond_with_from_to():
    m = mention(kind="beyond", place="Alpha", **{"from": "Alpha"}, to="Alpha", evidence=BEYOND_ALPHA)
    assert reasons(SOURCE_EN, [m]) == ["shape"]


def test_rejects_road_without_road_name_or_with_place():
    assert reasons(SOURCE_EN, [mention(kind="road", evidence=BEYOND_ALPHA)]) == ["shape"]
    m = mention(kind="road", road="NH-X", place="Alpha", evidence=BEYOND_ALPHA)
    assert reasons(SOURCE_EN, [m]) == ["shape"]


def test_order_is_preserved_and_mixed_results_split():
    good = mention(kind="beyond", place="Alpha", evidence=BEYOND_ALPHA)
    bad = mention(kind="beyond", place="Alpha", evidence="Invented sentence about Alpha.")
    accepted, rejected = validate_mentions(SOURCE_EN, [bad, good, bad])
    assert [v.mention for v in accepted] == [good]
    assert len(rejected) == 2


# --- schema ---------------------------------------------------------------------------------

def test_schema_uses_from_not_from_underscore_and_forbids_extras():
    schema = ExtractionResult.model_json_schema()
    mention_schema = schema["$defs"]["Mention"]
    assert "from" in mention_schema["properties"] and "from_" not in mention_schema["properties"]
    assert mention_schema["additionalProperties"] is False


def test_mention_parses_contract_json():
    m = Mention.model_validate_json(
        '{"kind":"span","from":"Alpha","to":"Bravo","status":"restricted",'
        '"restriction":{"vehicle":"4x4_chains","one_way":null,"other":null},'
        '"evidence":"Alpha to Bravo open for 4x4 with chains."}'
    )
    assert m.from_ == "Alpha" and m.restriction.vehicle == "4x4_chains"
    assert m.model_dump(by_alias=True)["from"] == "Alpha"
