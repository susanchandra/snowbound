# Recording checklist

## Before recording
1. Deployed (`scripts\go_live.ps1`), smoke test passed, `eval/RESULTS.md` written.
2. Publish the real reviewed advisories in publish-time order (operator page), so the slider has a real
   week to replay. Keep the 16 Dec report unpublished: it is the one pasted live in the demo.
3. Open, each in its own tab: the ThePrint article, `docs/evidence/lsp_road_status_page_2026-12-18T0702Z.jpg`,
   `data/raw/2026-12-16_lsp_dc_roadstatus_01.pdf`, the operator page (token entered), the guest URL in
   a phone-sized window (DevTools device mode, 375 × 812), `eval/RESULTS.md`, `docs/architecture.svg`.
4. Copy the 16 Dec advisory text from `data/advisories/2026-12-16_lsp_dc_roadstatus_01.json` (`raw_text`).
5. Browser zoom 125 %. Hide bookmarks and extensions. Close notifications.
6. **Never show the operator token or `.env` on screen.**

## Recording
- OBS or the Windows Game Bar (Win+Alt+R), 1920×1080, 30 fps. Microphone at about 15 cm.
- Record each row of `DEMO_SCRIPT.md` as its own clip, then cut them together. Keep under 3:00.
- If Bedrock is slow during the paste, cut the wait (responses are cached after the first run).

## After
- Upload to YouTube as **Unlisted** or **Public** (the form needs a public link), title
  "Snowbound — sourced, time-aware road status for Manali–Lahaul–Spiti".
- Put the link in `docs/SUBMISSION.md` and README.
