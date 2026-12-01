# Round 15, FB3 and the failure map (2026-12-01 to 2026-12-02, Asia/Manila)

- **Main** = the released model, `experimentalmachines/LFM3-VL-2B-MobileAgent` @0a159c96.
- Rules fixed in advance and the dated log: [round 15 preregistration](preregistrations/round-15-verified-own-rollouts.md).
- Previous report: [round15_night3_report.md](round15_night3_report.md). Round 15 as a whole: [rounds.md](rounds.md#round-15-our-own-practice-environment-and-new-apps-2026-11-28-to-12-02).

## Bottom line

- **FB3 does not replace Main.** Like FB1, FB3 was retrained from the base model on Main's data, plus the teacher's
  fixes of Main's mistakes and double-checked demonstrations on 92 new F-Droid apps. It solves a few more tasks but
  declares "done" falsely far more often, and gains nothing on 20 apps it never saw.
- **Most failures are capability, not data volume.** Main and FB3 fail mostly the same tasks. When stuck, Main loops
  until the step limit; FB3 declares "complete" instead.
- **One failure is mechanical and fixable without training:** typing into a field that already holds text merges the
  new text into the old one. A fix exists behind a harness flag; its A/B test was stopped before it finished.

## FB3 vs Main (Mac, Metal, T = 0, paired; F-Droid sets judged blind)

| Set | Solved Main / FB3 | False "done" Main / FB3 | Ended at step limit Main / FB3 |
|---|---|---|---|
| Held-out 2 (69) | 13 / 13 | 14 / 23 | 43 / 33 |
| Catima + openScale (30) | 12 / 12 | 8 / 9 | 10 / 9 |
| 30 held-out F-Droid apps (120) | 29 / 35 | 22 / 41 | 71 / 45 |
| **Decision sets (219)** | **54 / 60** (pooled p = 0.35) | **44 / 73** | 124 / 87 |
| 20-app carve-out (80), untouched set | 15 / 15 (p = 1.0) | 25 / 25 | 40 / 40 |

- A few runs were judged solved even though they hit the step limit, so a row's three columns can add up to slightly
  more than its task count.
- Rule: more solved yes, no set worse by > 2 yes, false "done" not higher **no** -> Main stays.
- Paired outcomes over the 219 tasks: 38 tasks went from "ran out of steps" to false "done", only 14 to solved.
- The carve-out apps come from the same batch as the 92 training apps: no transfer at all.
- An independent review by another AI model (Gemini 4 Hydrogen, through the agy command-line tool) agreed: "decision
  correct". Its findings and our checks: `results/agy/fb3_results_review/`.

## Failure map (episodes of Main and FB3 on all four sets; `results/round15/failure_map/`)

| Finding | Evidence |
|---|---|
| Failed runs that hit the step limit are loops | The same action at least 3 times in the last 10 steps: Main 149 of 161, FB3 100 of 126 (all four sets; failed runs only, so 3 of Main's and 1 of FB3's step-limit runs that were judged solved are not counted) |
| False "done" is mostly a wrong or unsaved value | Of 60 sampled false "done" runs (32 Main, 28 FB3): wrong or unsaved value 34, never reached the right screen 8, stopped part-way through a multi-part task 5, wrong answer 5, unclear 8 |
| The model believes it is done | Its own step-by-step notes claim the missing step in 55 of 60 |
| Typing into a filled field merges text | In 60 sampled runs of both models that typed something, the first typing step hit a filled field 16 times; 15 of those merged ("0.0" + "64.4" -> "0.064.4"); typing into an empty field never did |
| Characters are sometimes dropped while typing | In 4 of those 60 first typing steps ("Expires" -> "Expir"); not addressed |

- Why the merge happens: both the test harness and our Mobile Agent phone app insert text at the cursor without clearing what is
  already there, and Main's training data almost never shows clearing a field first.
- Fix (harness only, `POOL_TYPE_REPLACE=1`, off by default): select all before typing, so typing replaces the text; no
  DEL key (DEL in an empty field removes chips or rows in some apps). Tested on an emulator.
- Typing test (Main with insert vs replace typing, 120 fresh tasks, so 240 runs) stopped after 42 of 240 runs: **no result**. Resume with
  `bash scripts/training/r15/mac_type_ab.sh <server url>`.

## What the data says about next steps

| Option | Expected | Cost |
|---|---|---|
| Finish the typing test; if it wins, make "replace" typing the default (and change the Mobile Agent app's typing the same way) | A real but modest share of tasks | Mac only, about 5 h |
| More fine-tuning data of the same kind (an "FB4") | Not recommended: a dozen fine-tunes changed when the model stops, not what it can do | Colab |
| Learning from its own failed attempts at much larger scale, or a larger model | The only levers aimed at looping and self-checking; uncertain | Large |

## Compute

Everything is off. The cloud machines were deleted on 2026-12-02 ([infrastructure.md](infrastructure.md#cost-controls)).
