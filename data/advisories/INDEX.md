# Advisory index

All advisories are official PDFs (scanned images) saved in data/raw/, transcribed by Claude at 200 dpi.
Status `pending_human` until Susan confirms each one on the check page (`python -m scripts.check_page`).

| id | date (IST) | publisher | lang | hard cases | status |
|---|---|---|---|---|---|
| [2026-12-01_lsp_ddma_order_01](https://cdn.s3waas.gov.in/s37647966b7343c29048673252e490f736/uploads/2026/12/17961193074597.pdf) | 01 Dec (date only) | DDMA Lahaul & Spiti | en | till further orders; Gramphoo/Gramphu/lossar/Lossar | pending |
| [2026-12-01_lsp_dc_roadstatus_01](https://cdn.s3waas.gov.in/s37647966b7343c29048673252e490f736/uploads/2026/12/17961198839292.pdf) | 01 Dec 09:00 | District Admin L&S | en | time windows; window for part of a stretch; timed maintenance closure; ATR North Portal | pending |
| [2026-12-05_lsp_ddma_advisory_01](https://cdn.s3waas.gov.in/s37647966b7343c29048673252e490f736/uploads/2026/12/17964581754841.pdf) | 05 Dec (date only) | DDMA Lahaul & Spiti | hi | Hindi; no stretch named (expect no claims); listing date differs from document date | pending |
| [2026-12-07_lsp_dc_roadstatus_01](https://cdn.s3waas.gov.in/s37647966b7343c29048673252e490f736/uploads/2026/12/17966192732791.pdf) | 07 Dec 08:45 | District Admin L&S | en | status split over two lines; 4×4 vs 4x4; "open from 10:00 AM onwards"; Thirot | pending |
| [2026-12-08_lsp_dc_roadstatus_01](https://cdn.s3waas.gov.in/s37647966b7343c29048673252e490f736/uploads/2026/12/17967124595506.pdf) | 08 Dec 08:30 | District Admin L&S | en | 4x4 & 4x2 with snow chain; time window; run-together words; Kadhu Nullah | pending |
| [2026-12-09_kullu_dm_order_01](https://cdn.s3waas.gov.in/s368d30a9594728bc39aa24be94b319d21/uploads/2026/12/17968872567535.pdf) | 09 Dec (date only) | District Magistrate Kullu | en | beyond Gulaba; only up to Gulaba; till further orders; Gulaba/Marhi not in draft network | pending |
| [2026-12-09_lsp_ddma_advisory_01](https://cdn.s3waas.gov.in/s37647966b7343c29048673252e490f736/uploads/2026/12/17968090984914.pdf) | 09 Dec (date only) | DDMA Lahaul & Spiti | hi | Hindi; 4×4; time window to 11 Dec; ATR | pending |
| [2026-12-16_lsp_dc_roadstatus_01](https://cdn.s3waas.gov.in/s37647966b7343c29048673252e490f736/uploads/2026/12/17973984093554.pdf) | 16 Dec 08:30 | District Admin L&S | en | Officially Closed; 4X4/4x4; 4x4 with snow chain; seasonal "till summer of 2027" | pending |

Counts: 8 pending, 0 confirmed, 2 Hindi.

## Sources checked (18 Dec)

- hplahaulspiti.nic.in notifications (current) and past-notices/notifications (archive, 2 pages): all
  road-related PDFs taken. Weather forecasts and non-road notices skipped.
- hpkullu.nic.in notifications/announcements (8 pages scanned by keyword): one corridor order (Gulaba).
  Other traffic orders are for roads outside the corridor (Bhuntar–Manikaran, Banjar–Jibhi, Sainj–Siund).
- hplahaulspiti.nic.in/road-status/: undated table, used as demo evidence (docs/evidence), not an advisory.
- Not yet reached: Lahaul-Spiti / Kullu police posts (X and Facebook need a login to browse), HP PWD, BRO.
- Earlier winters: neither district site keeps them online; still to try the Wayback Machine for the
  Lahaul-Spiti notifications page.
- News: quotes the same DDMA advisories in fragments only; nothing saved.
