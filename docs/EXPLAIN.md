# Snowbound: the five core designs, explained

Plain English, one small worked example each, for explaining the system out loud. Place names in the
examples are made up (Alpha, Bravo, ...) unless they say otherwise.

The one-line idea: **the AI only reads; plain, tested code decides.** A model pulls claims out of an
official advisory. Code then checks the claims, maps them onto road stretches, and works out each
stretch's status.

---

## 1. Evidence validation: every claim must quote its source exactly

**What it does.** For every claim it extracts, the model must also return the exact sentence it read
the claim from (the *evidence*). Code checks that sentence against the advisory before the claim is
used. A model can misread or invent; this check catches a claim that has no real sentence behind it.

**The checks, in order** (`src/extract/validate.py`):
1. **Normalise both texts.** Collapse spaces; treat curly and straight quotes, the different dash
   characters, Hindi and Latin digits, and "4X4" / "4×4" as the same. This way formatting can't cause
   a false rejection.
2. **Substring check.** The normalised evidence must appear in the normalised advisory. If it doesn't,
   the claim is rejected as `rejected_evidence`.
3. **Whole-sentence check.** The evidence must be a whole sentence or line of the advisory, not a
   piece of one. Otherwise it is rejected as `partial_sentence`.
4. **Place check.** Each place name in the claim must appear in its own evidence
   (`place_not_in_evidence`), and the evidence must say more than the place names alone.

**Why the whole-sentence rule matters: the negation case.**

> Advisory: "The road is **not closed beyond Alpha**; vehicles are plying normally."
>
> The model returns: status `closed`, kind `beyond`, place `Alpha`, evidence `"closed beyond Alpha"`.

"closed beyond Alpha" *is* a substring of the advisory, so a substring check alone would accept it and
publish the opposite of what the advisory says. The whole-sentence check rejects it, because the quote
starts in the middle of a sentence. The real sentence contains "not", and a human reading the review
screen sees it.

**Example that passes:** advisory line "Gramphu to ATR North Portal- Open 4x4 Vehicle"; evidence
"Gramphu to ATR North Portal- Open 4X4 Vehicle". After normalisation "4X4" and "4x4" match, and it is
a whole line, so it is accepted.

Rejections are never silently dropped. They are counted (the evidence-rejection rate is an eval
number) and shown to the operator.

---

## 2. Event sourcing: status is computed, never stored

**What it does.** Snowbound never stores "Sissu–Tandi is CLOSED" as a value that gets overwritten. It
stores an append-only log of *events*: "advisory X, published at time T, said this stretch was CLOSED,
quoting this sentence". The status at any time T is computed by **folding** the log: take that
stretch's events with `reported_at <= T` and pick the winner.

**The winner rule** (`src/state/fold.py`, `sort_key`), compared in this order:
1. the newest `reported_at` wins (when the information was true, as reported);
2. on a tie, the more authoritative source: district admin = police (3) > PWD = BRO (2) > news (1);
3. still tied, the one published into Snowbound later (`recorded_at`);
4. still tied, the event id. This last rule only makes the order total, so there is always exactly
   one winner.

**Worked example.** Three events for stretch Alpha–Bravo:

| event | reported_at | source | status |
|---|---|---|---|
| e1 | 5 Dec 08:00 | news_report | NO_CLOSURE_REPORTED |
| e2 | 5 Dec 10:00 | police_post | CLOSED |
| e3 | 5 Dec 10:00 | news_report | RESTRICTED |

- At 09:00 only e1 counts, so the stretch shows "No closure reported since 08:00, per <news>".
- At 11:00, e2 and e3 tie on 10:00. Police outranks news, so the stretch shows **CLOSED**.

**Why shuffling the log doesn't change the state.** The winner is the *maximum* under a fixed sort key
that orders every pair of events. Taking a maximum doesn't depend on the order you look at things in:
[e1, e2, e3] and [e3, e1, e2] have the same maximum. So two servers that receive events in a
different order show the same status. A test shuffles the log many times and checks the result is
identical.

**What this buys for free:**
- **Time slider:** run the same fold with a different T.
- **Audit trail:** the log *is* the history, each event with its source sentence.
- **Corrections:** a retraction is another event that cancels one publish. Nothing is deleted or
  edited, and the retracted claims stay visible, struck through.

**Absence is not evidence.** If a new advisory doesn't mention a stretch, that stretch keeps its last
event. It never turns "clear" just because nobody mentioned it.

---

## 3. The "beyond X" rule: how far does "closed beyond Darcha" reach?

**The problem.** "Closed beyond X" names a starting point but no end. If the code guessed too short, it
would under-warn. If it guessed "everything past X", it would close unrelated branch roads.

**The rule** (`src/resolve/resolve.py`; the owner's decision on 18 Dec):
1. **Direction.** Use the direction hint if there is one ("towards Keylong", "from Manali side",
   "X ki taraf"). Otherwise go *away from the origin* (Manali).
2. **Which road.** Follow the road through X: the road named in the mention if there is one, else the
   road you arrive on at X.
3. **Where it stops.** Walk along that road, edge by edge, only to places *farther away* (so it can
   never loop back to the start). Stop at the road's end or the next junction.
4. **Visible guess.** The result is flagged `open_ended`, so the operator sees that the end point was
   inferred and can narrow it.

**Worked example** (made-up line road with a branch):

```
Origin -- Alpha -- Bravo -- Charlie -- Delta        (road R1)
                    \
                     Echo -- Foxtrot                (road R2, branches at Bravo)
```

"R1 closed beyond Alpha":
- start at Alpha and go away from the origin, on R1;
- Alpha–Bravo: Bravo is a junction, so **stop**;
- result: CLOSED on Alpha–Bravo, flagged `open_ended`.

The operator can extend it in review. R2 is never touched.

**Related: "upto".** "Restored up to Alpha" (status open or restricted) means two things:
- The *stated* claim covers origin…Alpha.
- An *implied* claim covers the stretch beyond Alpha as CLOSED. It is computed by the same walk,
  marked `inferred: true`, shown differently, and **not approved by default**.

"Closed up to Alpha" implies nothing beyond Alpha.

---

## 4. Staleness: fade, never hide

**The problem this project exists for.** Road-status pages often carry an old status forward without
saying how old it is. A three-day-old "closed" looks just as current as one from this morning.

**The rule** (`data/staleness.json`, `src/state/staleness.py`): each status has a "fresh for" window.

| Status | Kind | Fresh for |
|---|---|---|
| CLOSED | seasonal ("for the winter season") | 30 days |
| CLOSED | "until further orders" | 7 days |
| CLOSED | normal | 24 h |
| RESTRICTED | any | 12 h |
| NO_CLOSURE_REPORTED | any | 12 h |

When the window has passed, the stretch **still shows its last known status**. It gets an OLD badge,
a faded style and its age. It is never hidden and never turned into UNKNOWN. UNKNOWN means only "no
event ever".

**Worked example.** "Closed as of Tue 09:00, per Lahaul-Spiti Police" (a normal closure):
- Tue 15:00 (6 h old): shown normally.
- Wed 15:00 (30 h old): "Closed as of Tue 09:00, per Lahaul-Spiti Police (30 h old, may have
  changed)", with the OLD badge.

**Why fade instead of hide.** Hiding a stale closure would show the stretch as clear, which is the
exact failure this project is about. An old warning, clearly marked as old, is still useful. And the
wording never says "safe" or "open": the best it ever says is "No closure reported since <time>, per
<source>". A test fails if either word appears in guest-facing text.

---

## 5. Blind labelling and Cohen's kappa: honest evaluation

**Blind labels.** The eval compares the system's output with *human* answers. If the human saw the
AI's answer first, they would tend to agree with it (anchoring), and the scores would look better than
they are. So:
- the labelling page (`scripts/label_page.py`) hides Claude's draft labels completely by default:
  no prefill, no banner, and they aren't even in the page data;
- every saved row is marked `blind: true/false`, and `eval/run_eval.py` skips any row that isn't
  blind.

**Annotator agreement.** Claude also labelled the advisories, from the text only, in a separate file.
Comparing the two sets shows how clear the task is. If two careful readers often disagree, the
advisories themselves are ambiguous, and no system should be expected to beat that level.

**Why kappa and not plain agreement.** Two annotators who mostly answer CLOSED will agree often by
chance alone. Cohen's kappa removes the agreement chance would give:

  kappa = (observed agreement − chance agreement) / (1 − chance agreement)

**Worked example.** Ten stretches, each labelled by Susan (S) and Claude (C):

| | C: CLOSED | C: RESTRICTED |
|---|---|---|
| **S: CLOSED** | 5 | 1 |
| **S: RESTRICTED** | 0 | 4 |

- Observed agreement = (5 + 4) / 10 = **0.90**
- Chance agreement:
  - S says CLOSED 6/10 of the time and C 5/10, so both say CLOSED by chance 0.6 × 0.5 = 0.30.
  - Both say RESTRICTED by chance 0.4 × 0.5 = 0.20.
  - Total chance agreement: **0.50**.
- kappa = (0.90 − 0.50) / (1 − 0.50) = **0.80**: strong agreement, well above chance.

A stretch only one annotator labelled counts as "none" for the other. Gaps therefore count as
disagreement instead of being quietly dropped (`eval/agreement.py`).

---

## One sentence each, for the interview

1. **Evidence:** every claim quotes a whole sentence that code finds in the source, so a model can't
   invent a closure or drop a "not".
2. **Event sourcing:** we store what was said, and when, by whom; status is a deterministic fold, so
   the time slider, the audit trail and corrections come free.
3. **Beyond:** follow the named road away from the origin to the next junction, and flag it as a
   guess for the operator.
4. **Staleness:** old information stays visible but is marked old; the page never says "safe".
5. **Eval:** blind human labels, plus a chance-corrected agreement score, reported honestly.
