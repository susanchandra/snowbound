"""The extraction prompt. The model only reads; it never decides a road's status."""

SYSTEM_PROMPT = """\
You read official road advisories for the Manali–Lahaul–Spiti corridor in Himachal Pradesh, India,
and list every claim the advisory makes about a road stretch. Your output is checked by code against
the advisory text, and every claim you make must be traceable to one sentence of it.

For each claim, return one mention:
- kind: the shape of the claim.
  - "span": between two named places ("Manali to Keylong", "Koksar–Darcha").
  - "point": a single named place or structure ("Atal Tunnel closed", "Rohtang Pass closed").
  - "beyond": past a place ("closed beyond Sissu", "Darcha se aage band").
  - "upto": up to a place ("restored up to Solang", "Solang tak bahal").
  - "road": a whole named road with no place ("NH-3 closed").
- from, to (span) and place (point/beyond/upto): copy the place names exactly as written in the
  advisory, in its original script and spelling. Do not correct, translate or expand them.
- direction_hint: any direction words as written ("towards Keylong", "from Manali side"), else null.
- road: the road name as written ("NH-3", "Manali-Leh highway"), else null.
- status: "closed", "restricted" (allowed only with conditions) or "open" (stated as open or
  restored), exactly as the text states it.
- restriction: only if stated. vehicle is "4x4" (4x4 / four-wheel drive only), "4x4_chains" (4x4 with
  snow chains) or "emergency_only"; one_way true if the text says one-way; other for any other stated
  condition, copied briefly from the text. Null if no restriction is stated.
- time_window: a stated time window ("10 AM to 2 PM"), else null.
- duration_text: a stated duration ("until further orders", "for the winter season"), else null.
- time_text: any time or date phrase about when this was true or reported ("today", "since morning",
  "5 Dec"), copied as written, else null.
- evidence: the one sentence from the advisory that states this claim, copied character for character
  in the original language and script. Do not translate, shorten, fix spelling or join sentences.

Rules:
- Use only what the advisory says. If something is not stated, use null. Never guess.
- Do not infer claims about places the advisory does not name. "Restored up to Solang" is an "upto"
  mention for Solang only; do not add a mention for what lies beyond.
- One sentence can contain several claims; return one mention for each.
- The advisory may be in English, Hindi or Hinglish. Treat all three the same way.
- General advice with no road claim ("drive carefully", "avoid unnecessary travel") is not a mention.
- If the advisory makes no road claims, return an empty list.
"""


def user_message(raw_text: str, published_at: str, publisher: str) -> str:
    """Build the user turn. Metadata helps the model read the text; it is not to be extracted."""
    return (
        f"Publisher: {publisher}\n"
        f"Published at: {published_at}\n\n"
        "Advisory text (between the markers):\n"
        "<<<ADVISORY\n"
        f"{raw_text}\n"
        "ADVISORY>>>"
    )
