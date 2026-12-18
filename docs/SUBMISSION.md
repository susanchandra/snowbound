# Submission text (WeMakeDevs × AWS Winter Hacks)

Copy each field into the form. Deadline: Sun 20 Dec, 23:59 IST (internal 22:00).
Only one field is still open: **Video**. If eval numbers land in `eval/RESULTS.md` before you submit,
swap the "Evaluation" paragraph for those numbers. Never use a number that isn't in that file.

## Project title
Snowbound

## Tagline
Road status for Manali–Lahaul–Spiti that shows the source and age of every stretch, and marks old
information as old.

## Problem
Road information for the Manali–Lahaul–Spiti corridor exists, but it is scattered and often undated.
On 18 Dec 2026 the district road-status page showed "Keylong to Leh: Open" in a table with no date;
its footer said "Last Updated: 14.05.2024". Two days earlier, the same district reported Darcha–Sarchu,
on that road, "Officially Closed" until summer. A traveller cannot tell which is current. On 5 Dec 2026,
more than 200 vehicles were stuck in snow near the Atal Tunnel (PTI via ThePrint).

## Solution
Snowbound lets one local operator (a taxi operator or homestay owner) turn the official advisories
they already receive into a status for each road stretch, which guests open on a slow phone.
- Every claim carries the exact official sentence, and code checks that this sentence is really in the
  advisory and is a whole sentence (a fragment can drop a "not").
- Status is never edited. Approved claims are appended to an event log, and status at any time is
  computed from it. That gives a history per stretch, a time slider and retractions.
- Statuses past their fresh window are marked OLD with their age, never hidden. The page never says
  "safe" or "open": the most it says is "No closure reported since <time>, per <source>".
- The operator can enter claims by hand (live now), or have a model read the advisory (a local model
  through Strands Agents + Ollama, or Bedrock). Model or human, the same code checks apply.

## How AWS is used
- **AWS Lambda** with a Function URL: one function serves the guest page, the operator page and the API.
- **Amazon DynamoDB** (on-demand): advisories, the append-only event log (conditional writes),
  publishes and learned place-name aliases.
- **Amazon Bedrock**: the extraction path (Claude Haiku 5.5, Amazon Nova Lite as fallback), built and
  tested. The new account's Bedrock quotas are currently 0; an AWS Support case is open.
- **Amazon S3** for deploy artifacts, **CloudWatch** Logs (structured JSON, 3-day retention) and an
  error alarm, **AWS Budgets** zero-spend and $5 alerts. Deployed with CloudFormation (SAM template),
  one-command deploy and teardown, region ap-south-1 (Mumbai).

## Evaluation
13 real official advisories from Lahaul & Spiti and Kullu (two in Hindi), each with its source PDF.
The gold labels are blind human labels, made without seeing any model output. A test suite of 350+
pytest tests covers evidence checking, place resolution, the fold, staleness and time handling.
Model evaluation is pending Bedrock quota approval; the local-model results are in eval/RESULTS.md.

## AI tools used
- Claude Code (Claude Opus 5.5) wrote most of the code, tests and docs under my direction and review.
  It also searched official sites for advisories, transcribed the PDFs, proposed the road network
  with cited sources, and wrote a second set of labels used only to measure agreement.
- Claude Haiku 5.5 / Amazon Nova on Bedrock and local open models (qwen) through Strands Agents +
  Ollama are the runtime extraction models. They only read. Tested code decides every status.

## Links
- **Repo:** https://github.com/susanchandra/snowbound
- **Live app:** https://wafhefxnlxynjjzqyjdjpodcga0kwlyv.lambda-url.ap-south-1.on.aws/
- **Video:** [YouTube link]

## Team
Snowtrace: Susan Chandra Bonkuri (solo).
