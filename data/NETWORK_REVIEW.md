# Network review (about 10 minutes, Google Maps)

Check `data/network.proposed.json` and `data/aliases.proposed.json`. For each item, open Google Maps,
look, and mark ✅ / ❌ (with the fix). Low-confidence items first. When done, say **"network confirmed"**
(with any fixes) and the files get promoted to network.json / aliases.json.

Sources: OpenStreetMap (Nominatim place search and Overpass road geometry for refs NH3 / NH505, fetched
18 Dec 2026) and the official district reports in data/raw/. Coordinates are in the proposal file.

## A. Low confidence: check these first

1. **Koksar position.** Driving from the Atal Tunnel north portal (ATNP) towards Rohtang/Gramphu, is
   the order **ATNP → Koksar → Gramphu**? (Edges `KOKSAR__ATNP`, `GRAMPHU__KOKSAR`.)
2. **Kuthbihal.** Not found in OpenStreetMap and not named in any advisory so far. Is it on the
   ATNP–Koksar road? If yes, where in the order? If it doesn't matter for advisories, it can stay out.
3. **ATNP to Sissu.** From the north portal, does the road go **ATNP → Sissu** directly (no Koksar in
   between)? The 7 and 8 Dec reports use "ATR North Portal to Sissu".
4. **Gramphu junction.** Is Gramphu the place where the Rohtang road (from the pass) meets the road to
   Koksar *and* the NH-505 road to Chhatru/Batal? (Edges `ROHTANG__GRAMPHU`, `GRAMPHU__KOKSAR`,
   `GRAMPHU__CHHATRU`.)
5. **Road number of Gramphu–Koksar–ATNP.** OSM tags it NH505; the district reports list
   "Koksar to Darcha" under "Rohtang Pass to Sarchu (NH-003)". Proposed: NH505. Which should it be?
6. **Rohtang road start.** Does the Rohtang road leave the Manali–Solang road at/near **Palchan**, then
   pass **Kothi → Gulaba → Marhi → Rohtang Pass**? (Kothi is 1 km off NH3 in OSM.)
7. **Darcha → Shinku La** branch: is the OSM "Shingo La" point the pass the reports call "Shinkula"?
8. **Tandi → Thirot → Udaipur** (SKTT road): right order? Where is **Khadu/Kadhu Nallah** (and
   Kurched bridge) on it? Neither is in OSM; they appear in 4 reports.

## B. Medium confidence

9. Main line order: **Manali → Palchan → Solang Nallah → Dhundi → Atal Tunnel South Portal**.
10. **Sissu → Tandi → Keylong** (the road goes down to Tandi, then up to Keylong).
11. **Keylong → Jispa → Darcha → Zingzingbar → Baralacha La → Sarchu**.
12. **Gramphu → Chhatru → Batal → Kunzum Pass → Losar → Kaza → Sumdo** (NH-505). Places between Kaza
    and Sumdo are left out on purpose.
13. **Gulaba before Marhi** coming from Manali (the Kullu order moves the police barrier from Marhi to Gulaba).

## C. Aliases (spellings seen in the advisories)

14. "Gramphoo" = Gramphu, "Lossar" = Losar, "ATR North Portal" = Atal Tunnel north portal,
    "ATR" / "अटल टनल रोहतांग" = Atal Tunnel, "कोकसर" = Koksar, "सिस्सू" = Sissu, "Shinkula" = Shinku La.
15. Roads: "NH-003" / "NH-03" = NH3, "NH-505" = NH505, "Rohtang Road" = the Rohtang pass road,
    "SKTT road" = Sansari-Killar-Tindi-Tandi road, "D-S" = Darcha–Shinkula road.

## D. A design question (not geography)

16. "Vehicular movement **beyond Gulaba** is strictly prohibited" currently marks everything farther
    from Manali past Gulaba as closed: Marhi → Rohtang → Gramphu **and on along NH-505 to Sumdo**
    (flagged `open_ended` for you to trim). Should "beyond X" stop where the named road ends (here the
    Rohtang road ends at Gramphu) when the advisory names a road? Recommended: yes, still flagged for
    review.
