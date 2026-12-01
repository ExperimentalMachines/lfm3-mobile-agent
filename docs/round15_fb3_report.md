# Round 15, FB3 and the failure map (2026-12-01 to 2026-12-02, Asia/Manila)

Main = `experimentalmachines/LFM3-VL-2B-MobileAgent` @0a159c96. Pre-registration: `docs/preregistrations/round-15-verified-own-rollouts.md`
(entries 2026-12-01 14:38 to 2026-12-02 05:43). Previous report: `docs/round15_night3_report.md`.

## Bottom line

- **FB3 does not replace Main.** It was trained from base on Main's data plus demonstrations on 92 new F-Droid apps
  and corrections. It solves a few more tasks but declares "done" falsely far more often, and gains nothing on 20 apps it
  never saw.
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

- Rule: more solved yes, no set worse by > 2 yes, false "done" not higher **no** -> Main stays.
- Paired outcomes over the 219 tasks: 38 tasks went from "ran out of steps" to false "done", only 14 to solved.
- The carve-out apps come from the same batch as the 92 training apps: no transfer at all.
- Independent review (agy, Gemini 4 Hydrogen High): "decision correct"; findings and our checks in
  `results/agy/fb3_results_review/`.

## Failure map (free, on existing episodes; `results/round15/failure_map/`)

| Finding | Evidence |
|---|---|
| Runs that hit the step limit are loops | Same action >= 3 times in the last 10 steps: Main 149 / 161, FB3 100 / 126 |
| False "done" is mostly a wrong or unsaved value | 60 sampled: wrong/unsaved value 34, never reached the feature 8, part-way through a multi-part task 5, wrong answer 5, unclear 8 |
| The model believes it is done | Its own intents claim the missing step in 55 / 60 |
| Typing into a filled field merges text | 16 of 60 first typing steps hit a filled field; 15 merged ("0.0" + "64.4" -> "0.064.4"); never into an empty field |
| Characters sometimes dropped while typing | 4 / 60 ("Expires" -> "Expir"); not addressed |

- Why the merge happens: the harness and the phone app both type at the cursor (like android_world without
  `clear_text`), and Main's data almost never shows clearing a field.
- Fix (harness only, `POOL_TYPE_REPLACE=1`, off by default): select all before typing, so typing replaces the text; no
  DEL key (DEL in an empty field removes chips or rows in some apps). Tested on an emulator.
- A/B (Main, insert vs replace, 120 fresh tasks) stopped at 42 / 240 episodes: **no result**. Resume with
  `bash scripts/training/r15/mac_type_ab.sh <server url>`.

## What the data says about next steps

| Option | Expected | Cost |
|---|---|---|
| Finish the typing A/B; if it wins, make replace typing the default (and decide on the phone app's `typeText`) | A real but modest slice of tasks | Mac only (~5 h) |
| More SFT data of the same kind (FB4) | Not recommended: ten variants moved stop behaviour, not competence | Colab |
| Learning from its own failed attempts at much larger scale, or a larger model | The only levers aimed at looping and self-checking; uncertain | Large |

## Compute

All off: Colab sessions stopped (account A ~50 units left), Azure deallocated, EC2 stopped, Mac model server and
runners stopped.
