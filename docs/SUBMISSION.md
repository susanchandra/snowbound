# Submission draft (WeMakeDevs × AWS Winter Hacks)

Fill the bracketed fields, then paste into the form. Deadline: Sun 20 Dec, 23:59 IST (internal 22:00).

- **Project name:** Snowbound
- **Team:** Snowtrace (Susan Chandra Bonkuri)
- **Repo:** https://github.com/susanchandra/snowbound
- **Live app:** [GuestUrl from go_live.ps1]
- **Video:** [YouTube link]

## One-liner
Sourced, time-aware road status for the Manali–Lahaul–Spiti corridor: every stretch shows its official
source and its age, and old information is marked as old.

## Writeup
Road information for the Manali–Lahaul–Spiti corridor exists, but it is often undated. On 18 Dec 2026 the
district road-status page showed "Keylong to Leh: Open" in an undated table (footer: last updated
May 2024). Two days earlier, the same district had reported Darcha–Sarchu, on that road, closed until
summer. On 5 Dec, more than 200 vehicles were stuck in snow near the Atal Tunnel (PTI).

Snowbound lets one local operator turn the official advisories they already receive into a per-stretch
status that guests can open on a slow phone. Claude Haiku 5.5 on Amazon Bedrock only reads: it
extracts each mention with its exact source sentence. Plain, tested code does the rest. It checks that
the sentence really is in the advisory, maps places to 29 road stretches (English and Hindi names),
and appends approved claims to an event log in DynamoDB. Status at any time is computed from that log,
and statuses past their fresh window are marked OLD, never hidden. The page never says "safe" or "open".

We evaluated it on [N] real official advisories (Hindi included) with blind human labels:
status precision [P], recall [R], evidence rejection rate [X] %. A second annotator's labels agree with
them at Cohen's kappa [K] for status.

**AWS:** Amazon Bedrock (Claude Haiku 5.5), AWS Lambda with a Function URL, Amazon DynamoDB
(on-demand), Amazon S3 (deploy artifacts), CloudWatch Logs. One-command deploy and teardown.

**AI tools used:** Claude Code (Claude Opus 5.5) for most code, tests, data collection, transcription,
a second set of labels for the agreement check, and docs, under human direction and review. Details in the README.
