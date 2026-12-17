# Advisory index

All saved advisories are `review_status: pending_human` until Susan confirms them. Every one was
transcribed by Claude from an official PDF rendered on screen, so check each word against the PDF.

| id | date | publisher | lang | hard cases | URL |
|---|---|---|---|---|---|
| 2026-12-01_lsp_ddma_order_01 | 01 Dec 2026 | DDMA Lahaul & Spiti | en | until further orders; Gramphoo/Gramphu/lossar spellings | [PDF](https://cdn.s3waas.gov.in/s37647966b7343c29048673252e490f736/uploads/2026/12/17961193074597.pdf) |
| 2026-12-01_lsp_dc_roadstatus_01 | 01 Dec 2026 09:00 | District Admin Lahaul & Spiti | en | time windows, partial-stretch window, timed maintenance closure, ATR North Portal | [PDF](https://cdn.s3waas.gov.in/s37647966b7343c29048673252e490f736/uploads/2026/12/17961198839292.pdf) |
| 2026-12-09_lsp_ddma_advisory_01 | 09 Dec 2026 | DDMA Lahaul & Spiti | hi | Hindi, 4×4, time window to 11 Dec, ATR | [PDF](https://cdn.s3waas.gov.in/s37647966b7343c29048673252e490f736/uploads/2026/12/17968090984914.pdf) |
| 2026-12-16_lsp_dc_roadstatus_01 | 16 Dec 2026 08:30 | District Admin Lahaul & Spiti | en | Officially Closed, 4X4/4x4, 4x4 with snow chain, seasonal "till summer of 2027" | [PDF](https://cdn.s3waas.gov.in/s37647966b7343c29048673252e490f736/uploads/2026/12/17973984093554.pdf) |

## Sources tried

- hplahaulspiti.nic.in/notice_category/notifications/: works, official PDFs (source of all four above).
  Pages 2-3 and the archive returned no extra rows through the page script; not yet checked by hand.
- hplahaulspiti.nic.in/road-status/: a static table with no date. Not usable as an advisory.
- News (ThePrint/PTI 9 Dec, ETV Bharat, AajTak, Tribune): they quote the same DDMA advisories, but only
  in fragments. Nothing saved from them; quoted text would go to data/advisories_local/ (gitignored).
- Not yet tried: Kullu district site (Solang Nallah orders), HP Police / Kullu Police social posts, BRO.
