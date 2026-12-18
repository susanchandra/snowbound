# Recording the 3-minute video

## Before recording (about 20 minutes)
1. The live app is up: open the guest URL (README, "Live") and check the strip loads.
2. Publish your real **confirmed** advisories in publish-time order on the operator page (section 1b,
   manual entry; or run `python -m scripts.prepare_batch --url <live URL>` once your blind labels are
   saved, then review and approve each prepared draft yourself). This gives the slider a real week to
   replay. **Keep the 16 Dec report unpublished**: you enter it live in row 3 of DEMO_SCRIPT.md.
3. Open these, each in its own browser tab, in this order:
   1. ThePrint article (README, "The problem")
   2. `docs/evidence/lsp_road_status_page_2026-12-18T0702Z.jpg`
   3. `data/raw/2026-12-16_lsp_dc_roadstatus_01.pdf`
   4. `<live URL>/operator`, with the token typed in. **Never show the token or `.env` on screen.**
   5. The guest URL in a **separate narrow window** for the phone view (below)
   6. `eval/RESULTS.md` on GitHub (it renders nicely)
   7. `docs/architecture.svg` on GitHub
4. Copy the 16 Dec advisory text from `data/advisories/2026-12-16_lsp_dc_roadstatus_01.json`
   (the `raw_text` field) into Notepad, ready to paste.
5. Browser zoom 125 % for tabs 1–4 and 6–7. Hide bookmarks and extensions. Turn on Windows
   "Do not disturb" (Focus).

## Phone view in a narrow browser window
- Chrome: F12 → device toolbar (Ctrl+Shift+M) → "Dimensions: Responsive", 375 × 812. Then close
  the DevTools side panel by docking it to a separate window, so only the phone frame is on screen.
- Or, simpler: a separate Chrome window resized to about 400 px wide. The page is built for 375 px.

## OBS settings (free: obsproject.com)
- Settings → Video: Base and Output resolution **1920×1080**, FPS **30**.
- Settings → Output: Recording format **mp4**, encoder "Hardware (NVENC)" if listed, else x264;
  quality "High Quality, Medium File Size".
- Sources: one **Display Capture** (or Window Capture of the browser) plus **Audio Input Capture**
  (your microphone). Mute "Desktop Audio".
- Microphone about 15 cm away. Do a 10-second test recording and play it back once.
- Record each row of DEMO_SCRIPT.md as its own clip (Start/Stop Recording). Retake any row freely.

## Editing in Clipchamp (built into Windows 11)
1. Open Clipchamp → Create a new video → drag in all clips in row order.
2. Trim the start and end of each clip (drag the clip edges). Cut any waiting (select, S to split,
   Delete).
3. Check the total length at the top right: **at most 3:00**.
4. Optional: Text → a small title "Snowbound" for the first 3 seconds.
5. Export → **1080p**.

## Upload
- YouTube → Create → Upload video. Title: "Snowbound — sourced, time-aware road status for
  Manali–Lahaul–Spiti". Audience: "No, it's not made for kids". Visibility: **Unlisted**, unless the
  form requires Public.
- Copy the link into `docs/SUBMISSION.md` (Video) and the README.
