# Demo script: 3:00

Simple English, spoken slowly (about 130 words a minute). Every number said comes from
`eval/RESULTS.md`. If a slot says *[only if in RESULTS.md]* and the number isn't there, use the
fallback line. Never say a number that isn't in that file.

**What the video shows working:** the live AWS app, manual entry (tier 1) with the evidence check, the
guest page on a phone, history, OLD badges and the time slider. The model tiers are shown as their
real status, not as a staged demo.

**Before recording:** publish your real confirmed advisories first (docs/RECORDING.md, step 2), so the
guest page and slider show real data. Keep the 16 Dec report unpublished: you enter it live at 0:42.

| # | Time | Show exactly this | Voice-over (read as written) |
|---|---|---|---|
| 1 | 0:00–0:18 | Tab 1: the ThePrint article. Headline, date "05 Dec 2026" and the URL bar visible. Slow scroll to the first paragraph. | "On the fifth of December, more than two hundred vehicles got stuck in snow near the Atal Tunnel, in Himachal Pradesh. Road information for this area exists. The problem is, you often can't tell how old it is." |
| 2 | 0:18–0:42 | Tab 2: `docs/evidence/lsp_road_status_page_2026-12-18T0702Z.jpg`. Zoom on "Keylong to Leh: Open", then on the footer "Last Updated: 14.05.2024". Tab 3: the 16 Dec PDF (`data/raw/2026-12-16_lsp_dc_roadstatus_01.pdf`), zoom on the Darcha–Sarchu line. | "This is the district's road status page, as it looked on the eighteenth of December. It says Keylong to Leh is open. There is no date, and the footer says it was last updated in May 2024. The same district's report from the sixteenth says Darcha to Sarchu, on that same road, is closed until summer. Both are official. Which one is true today?" |
| 3 | 0:42–1:30 | Tab 4: live operator page `<live URL>/operator`, token already entered (never show it). Section 1: paste the 16 Dec text from the advisory JSON, set the publisher and publish time. Section 1b: select the three stretches Darcha–Zingzingbar, Zingzingbar–Baralacha, Baralacha–Sarchu, status closed, paste the whole Darcha–Sarchu line, Add entry. Then add a second entry with only part of that line and click "Check and create draft": the red `partial_sentence` message appears. Remove that entry, click again: the review shows UNKNOWN → CLOSED per stretch. Approve. | "Snowbound is for the person tourists already ask: a taxi operator, or a homestay owner. They take the advisory they already received, choose the road stretches, and paste the exact sentence. The code checks that this sentence really is in the advisory, and that it is a whole sentence. Watch: if I paste only part of the line, it is refused. A piece of a sentence can drop a 'not', and flip the meaning. Then the operator sees the change for each stretch, and publishes." |
| 4 | 1:30–2:05 | Tab 5: the guest URL in a 375 px wide window. Show the summary line and the strip: CLOSED, RESTRICTED (4x4), an OLD badge. Tap "Baralacha – Sarchu": its history shows the source sentence and "Entered by the operator from the advisory". | "Guests get a simple link that works on a slow phone. Every stretch shows its status, who said it, and when. Old information is not hidden. It is marked old, with its age. Tap a stretch to see the official sentence behind it. And it never says safe, or open. The most it will say is: no closure reported since this time, by this source." |
| 5 | 2:05–2:22 | Same phone view. Drag the slider back to the earliest date, then forward to now. | "Every change is an event in a log that is only ever added to. So you can replay what was known at any moment, and nothing is quietly overwritten." |
| 6 | 2:22–2:42 | Tab 6: `eval/RESULTS.md`, the results table. | "A small open model, running on my laptop, read all thirteen real advisories. Compared with reference labels another AI wrote from the text, it got the status right about sixty percent of the time, and 'X to Y' stretches ninety-six percent. Six claims failed the evidence check and were thrown out. None of them quoted text that wasn't in the advisory. Hindi is still a weak spot." *(Do not say "human labels" or "accuracy".)* |
| 7 | 2:42–3:00 | Tab 7: `docs/architecture.svg`. | "It runs on AWS: one Lambda function, DynamoDB for the event log, and Bedrock for reading once the quota is approved. The AI only reads. Tested code decides. Snowbound shows what officials last published, and how old it is." |

The voice-over is about 390 words, a comfortable 3 minutes. If you run long, cut the second sentence of
row 4 first.
