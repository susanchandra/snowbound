"""Text normalisation used when comparing model evidence with the source advisory.

Two variants with identical length and character positions:
- normalise(): every whitespace run becomes one space (used for substring matching).
- normalise_keep_breaks(): a whitespace run that contains a line break becomes "\\n" instead
  (used to check that evidence starts and ends on a sentence or line boundary).
"""

import re
import unicodedata

# Curly/typographic quotes -> plain ASCII quotes.
_QUOTES = {
    "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'", "`": "'",
    "“": '"', "”": '"', "„": '"', "‟": '"', "″": '"',
}
# Dash variants -> hyphen-minus ("Manali–Leh" vs "Manali-Leh").
_DASHES = {"‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "−": "-"}
# Invisible characters that copy-paste from social media often carries.
# Zero-width joiner/non-joiner (U+200C/U+200D) are kept: they change Devanagari rendering.
_INVISIBLE = {"​": "", "﻿": "", "­": ""}
# Devanagari digits -> ASCII digits ("४x४" == "4x4").
_DIGITS = {chr(0x0966 + i): str(i) for i in range(10)}

_TRANSLATE = str.maketrans({**_QUOTES, **_DASHES, **_INVISIBLE, **_DIGITS})
_FOUR_BY_FOUR = re.compile(r"(?<![\w])4\s*[xX×✕]\s*4(?![\w])")
_WHITESPACE = re.compile(r"\s+")


def _canonical(text: str) -> str:
    """Apply every normalisation except whitespace collapsing."""
    text = unicodedata.normalize("NFC", text)
    text = text.translate(_TRANSLATE)
    return _FOUR_BY_FOUR.sub("4x4", text)


def normalise(text: str) -> str:
    """Return text in a canonical form for substring comparison.

    NFC (so composed and decomposed Devanagari compare equal), quote/dash/digit variants mapped to
    ASCII, "4X4"/"4×4"/"4 x 4" written as "4x4", zero-width characters removed, and whitespace
    collapsed to single spaces. Case is otherwise preserved: evidence must match the source as written.
    """
    return _WHITESPACE.sub(" ", _canonical(text)).strip()


def normalise_keep_breaks(text: str) -> str:
    """Like normalise(), but a whitespace run containing a line break becomes a single "\\n"."""
    return _WHITESPACE.sub(lambda m: "\n" if "\n" in m.group() else " ", _canonical(text)).strip()


def name_key(text: str) -> str:
    """Key for looking up place and road names: case-, space-, hyphen- and punctuation-insensitive.

    Script is not converted: a Devanagari spelling and a Latin spelling are different keys, and both
    must be listed in aliases.json. Automatic transliteration would be a guess.
    """
    text = normalise(text).casefold()
    return "".join(ch for ch in text if unicodedata.category(ch)[0] in "LMN")
