# Demo script (3:00 max)

Voice-over is in quotes. Times are cumulative. Every number in brackets comes from eval/RESULTS.md
after the live run. Do not say a number that isn't in that file.

| Time | Screen | Voice-over |
|---|---|---|
| 0:00–0:20 | The PTI/ThePrint headline (5 Dec 2026, 200+ vehicles stuck near Atal Tunnel), source URL visible | "On the fifth of December, more than two hundred vehicles were stuck in snow near the Atal Tunnel. Road information for this corridor exists, but you often can't tell how old it is." |
| 0:20–0:45 | docs/evidence screenshot: district road-status page "Open", footer "Last Updated: 14.05.2024"; then the 16 Dec report "Darcha to Sarchu – Officially Closed" | "The district road-status table says Keylong to Leh is open. It has no date. The same district's report from the sixteenth says Darcha to Sarchu, on that road, is closed until summer. Both are official. Which one is true now?" |
| 0:45–1:25 | Operator page: paste the 16 Dec report, set publish time, Extract. Show a claim with its evidence sentence, a multi_claim highlight, an UNMAPPED place (Khadu Nallah), Approve. | "Snowbound is for the person tourists already ask: a taxi operator or a homestay owner. They paste the advisory they received. The model only reads: it pulls out each mention with the exact sentence it came from. Code checks that the sentence really is in the advisory, and that it's a whole sentence, so a 'not' can't be dropped. Places we can't map are listed, never guessed. The operator reviews the change per stretch and publishes." |
| 1:25–2:05 | Phone (375 px) guest link: summary line, strip with CLOSED / RESTRICTED (4x4) / OLD badges; tap Atal Tunnel North Portal – Sissu → history with the Hindi source sentence | "Guests get a link that works on a slow phone. Every stretch shows its status, who said it, and when. Old information isn't hidden: it's marked OLD, with its age. Tap a stretch to see the official sentence behind it, in Hindi or English. And it never says 'safe' or 'open'. The best it can say is 'no closure reported since then, per this source'." |
| 2:05–2:25 | Drag the time slider back to 1 Dec, then forward | "Every change is an event in an append-only log, so you can replay the record as it stood at any time, and see what a traveller could have known." |
| 2:25–2:45 | eval/RESULTS.md table | "We hand-labelled [N] official advisories without looking at model output. Status precision [P], recall [R]. [X] percent of extracted mentions were rejected by the evidence check: that's the safety net working." |
| 2:45–3:00 | docs/architecture.svg | "It runs on AWS: Bedrock for reading, one Lambda, DynamoDB for the event log. The AI reads; tested code decides. Snowbound. Shows what officials last published, and how old it is." |
