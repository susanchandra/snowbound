# Advisory index

All advisories are official PDFs (scanned images) saved in data/raw/ (one 10 MB file kept local only), transcribed by Claude from the page images.
Status `pending_human` until Susan confirms each one on the check page (`python -m scripts.check_page`).

| id | date (IST) | publisher | lang | hard cases | status |
|---|---|---|---|---|---|
| [2024-02-01_kullu_adm_order_01](https://cdn.s3waas.gov.in/s368d30a9594728bc39aa24be94b319d21/uploads/2024/02/2024020254.pdf) | 01 Feb 2024 (date only) | Additional District Magistrate Kullu | en | old report; Kothi to Rohtang Pass; till further orders; recital of an older state | pending |
| [2024-02-09_lsp_dm_order_01](https://cdn.s3waas.gov.in/s37647966b7343c29048673252e490f736/uploads/2024/02/2024021373.pdf) | 09 Feb 2024 (date only) | District Magistrate Lahaul & Spiti | en | old report; table rows; future dates + 9AM–3PM window; emergency only; places not in network | pending |
| [2024-03-28_kullu_dm_order_01](https://cdn.s3waas.gov.in/s368d30a9594728bc39aa24be94b319d21/uploads/2024/03/2024033075.pdf) | 28 Mar 2024 (date only) | District Magistrate Kullu | en | point closure of a bridge not in the network (15 Mile) → UNMAPPED | pending |
| [2025-12-19_kullu_dm_order_01](https://cdn.s3waas.gov.in/s368d30a9594728bc39aa24be94b319d21/uploads/2025/12/17661428445353.pdf) | 19 Dec 2025 (date only) | District Magistrate Kullu | en | 4x4 in a different sentence; 09:30 AM–12:00 Noon window; extension | pending |
| [2026-01-02_kullu_dm_order_01](https://cdn.s3waas.gov.in/s368d30a9594728bc39aa24be94b319d21/uploads/2026/01/17676864856061.pdf) | 02 Jan 2026 (date only) | District Magistrate Kullu | en | beyond Gulaba + only up to Gulaba; recital recommendation; PDF not committed (10 MB) | pending |
| [2026-12-01_lsp_ddma_order_01](https://cdn.s3waas.gov.in/s37647966b7343c29048673252e490f736/uploads/2026/12/17961193074597.pdf) | 01 Dec (date only) | DDMA Lahaul & Spiti | en | till further orders; Gramphoo/Gramphu/lossar/Lossar | pending |
| [2026-12-01_lsp_dc_roadstatus_01](https://cdn.s3waas.gov.in/s37647966b7343c29048673252e490f736/uploads/2026/12/17961198839292.pdf) | 01 Dec 09:00 | District Admin L&S | en | time windows; window for part of a stretch; timed maintenance closure; ATR North Portal | pending |
| [2026-12-05_lsp_ddma_advisory_01](https://cdn.s3waas.gov.in/s37647966b7343c29048673252e490f736/uploads/2026/12/17964581754841.pdf) | 05 Dec (date only) | DDMA Lahaul & Spiti | hi | Hindi; no stretch named (expect no claims); listing date differs from document date | pending |
| [2026-12-07_lsp_dc_roadstatus_01](https://cdn.s3waas.gov.in/s37647966b7343c29048673252e490f736/uploads/2026/12/17966192732791.pdf) | 07 Dec 08:45 | District Admin L&S | en | status split over two lines; 4×4 vs 4x4; "open from 10:00 AM onwards"; Thirot | pending |
| [2026-12-08_lsp_dc_roadstatus_01](https://cdn.s3waas.gov.in/s37647966b7343c29048673252e490f736/uploads/2026/12/17967124595506.pdf) | 08 Dec 08:30 | District Admin L&S | en | 4x4 & 4x2 with snow chain; time window; run-together words; Kadhu Nullah | pending |
| [2026-12-09_kullu_dm_order_01](https://cdn.s3waas.gov.in/s368d30a9594728bc39aa24be94b319d21/uploads/2026/12/17968872567535.pdf) | 09 Dec (date only) | District Magistrate Kullu | en | beyond Gulaba; only up to Gulaba; till further orders; Gulaba/Marhi not in draft network | pending |
| [2026-12-09_lsp_ddma_advisory_01](https://cdn.s3waas.gov.in/s37647966b7343c29048673252e490f736/uploads/2026/12/17968090984914.pdf) | 09 Dec (date only) | DDMA Lahaul & Spiti | hi | Hindi; 4×4; time window to 11 Dec; ATR | pending |
| [2026-12-16_lsp_dc_roadstatus_01](https://cdn.s3waas.gov.in/s37647966b7343c29048673252e490f736/uploads/2026/12/17973984093554.pdf) | 16 Dec 08:30 | District Admin L&S | en | Officially Closed; 4X4/4x4; 4x4 with snow chain; seasonal "till summer of 2027" | pending |

Counts: 13 pending, 0 confirmed, 2 Hindi (target was 5 Hindi: no Hindi road orders found in the archives).

## Sources checked (18 Dec)

- hplahaulspiti.nic.in notifications (current) and past-notices/notifications (archive, 2 pages): all
  road-related PDFs taken. Weather forecasts and non-road notices skipped.
- hpkullu.nic.in notifications/announcements (8 pages scanned by keyword): one corridor order (Gulaba).
  Other traffic orders are for roads outside the corridor (Bhuntar–Manikaran, Banjar–Jibhi, Sainj–Siund).
- hplahaulspiti.nic.in/road-status/: undated table, used as demo evidence (docs/evidence), not an advisory.
- Not yet reached: Lahaul-Spiti / Kullu police posts (X and Facebook need a login to browse), HP PWD, BRO.
- Earlier winters (Wayback Machine, 18 Dec): CDX index of both district CDNs; downloaded the winter-month
  PDFs under 800 KB (7 L&S, 26 Kullu) and checked each. Road orders kept: 5 (above, 2024–2026). The rest were
  tenders, holidays, electoral rolls, recruitment and roads outside the corridor (Jalori, Larji–Sainj).
- News: quotes the same DDMA advisories in fragments only; nothing saved.
