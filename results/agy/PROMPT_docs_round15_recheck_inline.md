# Re-check: readability of the revised documentation (read-only; answer from the material below)

Owner's rule: documentation **must be readable by humans and not dense**: tables and bullets first, short sentences,
plain words, every number easy to place, no unexplained jargon. Readers: engineers who know ML but not this project.

Your previous review is below, then the revised sections. Say which findings are now fixed, which are not, and list any
NEW readability problem (only real ones; do not re-suggest deleting the dated records or the compute note, which the
owner keeps on purpose).

## Your previous review
VERDICT: needs changes — The overall structure uses tables and bullets well, but several numerical/factual inconsistencies, unexplained model acronyms, and a few dense blocks will trip up an ML engineer new to the project.

| # | file / section | problem | exact current text (short quote) | suggested rewrite |
|---|---|---|---|---|
| 1 | `docs/rounds.md` / How candidates were judged & Candidates and results | inconsistent | `Main and each candidate ran the same tasks on the Mac (temperature 0, paired):` vs `each comparison served both models on the same hardware (Colab GPU or the Mac)` | State upfront where runs actually happened: `Each comparison ran both models on the same hardware (a Colab GPU for early runs, the Mac for later runs), paired at temperature 0.` Also note why Main's 219-task score differs between FB1 (53) and FB3 (54). |
| 2 | `docs/round15_fb3_report.md` / FB3 vs Main | inconsistent | `Held-out 2 (69) \| 13 / 13 \| 14 / 23 \| 43 / 33` and `Decision sets (219) \| **54 / 60** (pooled p = 0.35) \| **44 / 73** \| 124 / 87` | Main's counts sum to 70 on 69 tasks, 122 on 120 tasks, and 222 on 219 tasks (FB3 sums to 121 and 220). Fix the numbers if mutually exclusive, or add a note explaining how "False 'done'" and "Ended at step limit" overlap. |
| 3 | `docs/round15_fb3_report.md` / Failure map | inconsistent | `Same action >= 3 times in the last 10 steps: Main 149 / 161, FB3 100 / 126` | The table above totals `124 + 40 = 164` step-limit runs for Main and `87 + 40 = 127` for FB3. Clarify the mismatch: `Main 149 / 161 usable step-limit runs (of 164 total), FB3 100 / 126 (of 127)`. |
| 4 | `docs/rounds.md` / All rounds table | inconsistent, unclear | `\| own held-out apps (below) \| — \| — \|` | Round 15 used live emulators (not an offline gate), and `—` under `False "done"` hides the main failure mode. Rewrite as: `\| none (live emulators, below) \| — \| worse on all candidates (e.g., FB3: 73 vs 44 of 219) \|`. |
| 5 | `docs/rounds.md` / Candidates and results | jargon, unclear | `Pool rounds 1–3 (round 1, variants A, B, C) and controls R0, R0b` ... `FD1` ... `FB1` (`with 9 % new, more varied rows`, `4x more "fix the mistake" rows`) | Define the acronyms and baselines (and `AndroidWorld`): e.g., `FD1 (F-Droid demos)`, `FB1 (retrained from base, replacing 9% of Main's data with varied practice examples)`, `FB2 (FB1 + 4x more teacher-recovery examples than FB1)`, `AndroidWorld (116-task standard benchmark)`. |
| 6 | `docs/rounds.md` / Candidates and results | unclear | `58 vs 53 of 219 \| 60 vs 46` and `carve-out 15 vs 15` | Show `Total decision sets: 219` in the earlier test-set table, write `carve-out 15 vs 15 of 80`, and add denominators to the `False "done"` column (`39 vs 25 of 69`, `60 vs 46 of 219`). |
| 7 | `eval/README.md` / changed row | dense, too long | `` `pool/` \| Round 15 practice pool on read-only emulators: `registry.py` / `tasks.py` `` (100-word single cell) | Summarize in one line (`Round 15 practice pool: 146 checked tasks, 283 F-Droid apps, teacher/recovery runners, and emulator harness; see eval/pool/README.md`) and list the files in a table inside `eval/pool/README.md`. |
| 8 | `README.md` / What we tried after the main model | unclear | `Demonstrations on 92 new apps gave no gain on 20 similar apps held back (15 vs 15 of 80 tasks).` | Name the two sides of `15 vs 15`: `Training on demonstrations from 92 new apps gave no gain on 20 held-back apps (both Main and the best candidate solved 15 of 80 tasks).` |
| 9 | `docs/round15_fb3_report.md` / Bottom line | inconsistent, jargon | `It was trained from base on Main's data plus demonstrations on 92 new F-Droid apps and corrections.` | Align with `docs/rounds.md` (`Retrained from scratch` / `FB1 + ...`): `Like FB1, FB3 was retrained from the pretrained base model using Main's data, teacher corrections, and double-checked demonstrations on 92 F-Droid apps.` |
| 10 | `docs/round15_fb3_report.md` / Failure map | unclear, jargon | `60 sampled: wrong/unsaved value 34` ... `Its own intents claim the missing step in 55 / 60` ... `16 of 60 first typing steps hit a filled field` | Specify which model(s) the 60 episodes came from, replace `intents` with `stated step plans`, and clarify `16 of 60`: `In 16 of those 60 sampled episodes, the first typing step hit a filled field`. |
| 11 | `docs/round15_fb3_report.md` / Failure map & next steps | jargon | `the harness and the phone app both type at the cursor (like android_world without clear_text)` and `(and decide on the phone app's typeText)` | Write in plain terms: `both the test harness and the on-device helper app insert text at the cursor without clearing existing text` and `(and update the helper app's text-input handler)`. |
| 12 | `docs/round15_fb3_report.md` / FB3 vs Main & next steps | jargon, inconsistent | `Independent review (agy, Gemini 4 Hydrogen High)` and `ten variants moved stop behaviour, not competence` | Explain `agy` (`Automated results review`) and align `ten variants` with the 14 candidates (`the 10 supervised fine-tuning candidates moved stopping behaviour, not capability`). |
| 13 | `docs/rounds.md` / How candidates were judged | jargon, unclear | `Held-out 2: MedTimer, Cavity, Forkful, Kayak/OpenStreetMap` and `Catima + openScale` | Add brief context so newcomers can place them: `Held-out suite 2 (4 offline/browser apps: MedTimer, Cavity, Forkful, Kayak/OpenStreetMap)` and `Catima + openScale (2 offline apps)`. |
| 14 | `docs/round15_fb3_report.md` / header & Compute | dense, unclear | `All off: Colab sessions stopped (account A ~50 units left)` and `(entries 2026-12-01 14:38 to 2026-12-02 05:43)` | Put the header links in a short 3-bullet block without entry timestamps or timezone (`Asia/Manila`), and remove the `Compute` billing/status note. |
| 15 | `docs/evaluation.md` / Round 15 app tests | unclear, inconsistent | `the carve-out was used for no decision before FB3.` and `(default, small, dense, large font, dark, pop-ups)` | Rewrite as `the carve-out was kept untouched until FB3`, and match the device profile names in `docs/rounds.md` (`small/large/dark/large-font`). |

### Structure
- **Deduplicate the test-set table:** `docs/rounds.md` and `docs/evaluation.md` repeat almost the same 4-row test-set breakdown; keep the full breakdown (app descriptions, device profiles, blind-judge details) in `docs/evaluation.md` and keep a compact 4-row summary (plus total `219`) in `docs/rounds.md`.
- **De-densify `eval/README.md`:** Move the per-script explanations out of the single `pool/` table cell into `eval/pool/README.md`.
- **Trim diary details from `docs/round15_fb3_report.md`:** Drop the `Compute` section and exact Manila timestamps from the header so the report reads as a clean engineering summary.


## Revised sections
### README.md (section 'What we tried after the main model')

````markdown
## What we tried after the main model

After fixing the main model as our reference, we ran ten rounds (5 to 14) of ideas to fix its weakness: better "done" labels,
training on its own mistakes, an "are you really done?" check, reinforcement learning. Under the rules set in advance, no
candidate earned promotion, so **none replaced the main model**. The short version of what we learned:

- Stopping at the right moment is the hard part, and human "done" labels in public data are noisy.
- Gains on offline tests often did not show up when the agent ran on a real emulator.
- In our 116-task development runs, differences smaller than about nine tasks were hard to tell apart from run-to-run noise.
- Running out of steps is mostly looping, not a step limit that is too short.

**Round 15 (2026-11-28 to 12-02)** changed approach: instead of public recordings, Main practised on emulators we
control, on 283 new open-source apps as well as stock ones, with every attempt checked. Fourteen candidates were trained
from that data; **none beat Main on apps it had never seen.**

- New data changed *how* the model fails, not *how often*: when stuck, Main loops until the step limit, while the
  candidates more often say "done" too early.
- Training on demonstrations from 92 new apps gave no gain on 20 similar apps held back: Main and the retrained
  model both solved 15 of 80 tasks.
- One failure is mechanical: typing into a field that already holds text adds to it ("0.0" + "64.4" becomes
  "0.064.4"). A fix exists in the test harness; its effect has not been measured yet.

Every round with its numbers and decision: [docs/rounds.md](docs/rounds.md).
````

### docs/rounds.md (round-15 section)

````markdown
## Round 15: our own practice environment and new apps (2026-11-28 to 12-02)

**Idea:** stop relying on public recordings. Let Main practise on emulators we control, check every attempt, and train
on what worked, on many more apps than before. **Result:** the environment works; no model trained from it beat Main.

### What we built

| Piece | What it is |
|---|---|
| Practice pool | 14 cloud emulators (5 Azure VMs, 1 AWS EC2 host) plus 3 on the Mac; each task starts from a clean snapshot |
| Tasks with exact checkers | 146 task types on stock and offline apps, each checked by reading the app's own data |
| New apps | 283 open-source apps from F-Droid (an open-source app store) with 1,132 generated tasks |
| Device variety | 3 extra home-screen launchers; screen profiles: small, dense, large font, dark, pop-ups |
| Teacher | MAI-UI-8B, an agent 4 times larger, for demonstrations and for finishing tasks after Main's mistakes |
| Blind judge | Claude Haiku agents grade apps that have no checker, from the final screens, without knowing which model ran (precision 0.97, recall 0.91 against exact checkers) |

### How candidates were judged

Both models ran the same tasks on the same hardware, one attempt each at temperature 0. Details:
[evaluation.md](evaluation.md#round-15-app-tests-own-emulators).

| Test set | Tasks |
|---|---|
| Held-out suite 2: 4 apps never trained on (MedTimer, Cavity, Forkful, Kayak/OpenStreetMap in the browser) | 69 |
| Catima + openScale: 2 offline apps | 30 |
| 30 held-out F-Droid apps | 120 |
| **Decision sets in total** | **219** |
| Carve-out: 20 more new apps, kept untouched until the last candidate, reported separately | 80 |

Rule: a candidate replaces Main only if it solves more in total, loses no set by more than 2, and does not declare
"done" falsely more often.

### Candidates and results

Names: **R0** = Main's recipe re-run with no new data (a control); **C** = round 3 of the pool data; **FD1** = trained on
F-Droid demonstrations; **RL1** = reinforcement learning; **FB1 to FB3** = retrained from the base model ("from base").

| Candidate | Trained on | Solved: candidate vs Main | False "done": candidate vs Main | Decision |
|---|---|---|---|---|
| Pool rounds 1–3 (round 1, variants A, B, C) and controls R0, R0b | Main's own checked successes and fixes on the practice pool | C: 8 vs 11 of 69; R0: 9 vs 11; variant B lost on AndroidWorld (13 vs 19 of 116) | round 1: 39 vs 25 (pool test) | Negative |
| FD1 and two variants | Demonstrations on new apps | 4 to 7 vs 11 of 69 | up to 27 vs 14 of 69 | Negative |
| RL1, RL1b | Reinforcement learning on Main's own attempts | 10 and 6 vs 11 of 69 | 19 vs 14 of 69 | Negative |
| FB1 | Main's data plus 9 % new, more varied practice rows | 58 vs 53 of 219 | 60 vs 46 of 219 | Negative |
| FB2 | FB1 plus 4 times more "fix the mistake" rows from the teacher | 10 vs 13 of 69 | 26 vs 14 of 69 | Negative |
| FB3 | FB1 plus double-checked demonstrations on 92 new apps | 60 vs 54 of 219; carve-out 15 vs 15 of 80 | 73 vs 44 of 219 | Negative |

- Main's own score moves a little between rows. On held-out suite 2 it is 11 when both models ran on a Colab GPU and
  13 when both ran on the Mac. On the 219 decision tasks it is 53 in FB1's comparison and 54 in FB3's: one F-Droid
  episode was graded differently when re-judged.

### What we learned

- **Main and every candidate fail mostly the same tasks.** New data changed *how* the model fails, not *how often*:
  stuck runs either loop until the step limit (Main) or end with a false "done" (the candidates).
- **Training on successes teaches stopping.** Every success ends with "done", so more successes make the model declare
  "done" sooner, also when it is not.
- **No transfer to unseen apps.** Demonstrations on 92 new apps gave nothing on 20 similar apps held back: Main and FB3
  both solved 15 of 80.
- **Loops are the largest failure.** Of Main's failed runs that hit the step limit, 93 % repeat the same action.
- **A mechanical failure hides inside "false done".** Typing into a field that already holds text adds to it instead
  of replacing it ("0.0" + "64.4" becomes "0.064.4"); 15 of 16 such typing steps went wrong. A fix exists in the test
  harness (`POOL_TYPE_REPLACE=1`, off by default); its test was stopped before it finished, so its effect is unknown.

### Reports

| Report | Covers |
|---|---|
| [round15_overnight_report.md](round15_overnight_report.md) | Night 1: the practice pool, pool rounds 1–3 |
| [round15_night2_report.md](round15_night2_report.md) | Night 2: new apps, FD1, RL1 |
| [round15_night3_report.md](round15_night3_report.md) | Night 3: FB1, FB2, collecting fixes on 14 emulators |
| [round15_fb3_report.md](round15_fb3_report.md) | FB3, the failure map, the typing fix |

**Decision:** Main stays the main model. No round-15 model was published.
````

### docs/evaluation.md (round-15 section)

````markdown
## Round 15 app tests (own emulators)

Used to judge the round-15 candidates ([rounds.md](rounds.md#round-15-our-own-practice-environment-and-new-apps-2026-11-28-to-12-02)).
None of these apps or tasks was used for training. The carve-out was kept untouched until FB3, the last candidate.

| Set | Tasks | Apps | Graded by |
|---|---|---|---|
| Held-out 2 | 69 | MedTimer, Cavity, Forkful (simulated food app), Kayak / OpenStreetMap in Chrome | exact checkers |
| Catima + openScale | 30 | 2 offline apps | exact checkers; blind judge where a checker cannot decide |
| 30 held-out F-Droid apps | 120 | 30 open-source apps | blind judge |
| Carve-out | 80 | 20 new apps picked by a hash of the package name | blind judge, reported separately |

**How a run works:** the Mac's 3 emulators, llama.cpp on Metal, Q8_0 model files, temperature 0, one attempt per task,
both models on the same tasks with the same device profile (default, small, dense, large font, dark, pop-ups).

**The blind judge:** Claude Haiku agents read the goal and the last screens and say success, failure or uncertain
("uncertain" counts as failure). They never see the agent's own claims or which model ran: episodes of both models are
shuffled under random ids. Checked against exact checkers on 63 episodes: precision 0.97, recall 0.91.

**Scoring:** [`analysis/fb1_score.py --cand <name>`](../analysis/fb1_score.py) pairs the episodes and applies the rule
(more solved in total, no set worse by more than 2, false "done" not higher), with McNemar tests per set and pooled.

**Known limits:** the sets are small (most differences under ~6 tasks are noise); tasks cluster by app, so the
per-task McNemar test is optimistic; the same model family (Claude Haiku) wrote the F-Droid tasks and judges them.
````

### docs/round15_fb3_report.md (whole file)

````markdown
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
| Failed runs that hit the step limit are loops | The same action at least 3 times in the last 10 steps: Main 149 of 161, FB3 100 of 126 |
| False "done" is mostly a wrong or unsaved value | Of 60 sampled false "done" runs: wrong or unsaved value 34, never reached the right screen 8, stopped part-way through a multi-part task 5, wrong answer 5, unclear 8 |
| The model believes it is done | Its own step-by-step notes claim the missing step in 55 of 60 |
| Typing into a filled field merges text | In 60 sampled runs, the first typing step hit a filled field 16 times; 15 of those merged ("0.0" + "64.4" -> "0.064.4"); typing into an empty field never did |
| Characters are sometimes dropped while typing | 4 of 60 typing steps ("Expires" -> "Expir"); not addressed |

- Why the merge happens: both the test harness and the phone app insert text at the cursor without clearing what is
  already there, and Main's training data almost never shows clearing a field first.
- Fix (harness only, `POOL_TYPE_REPLACE=1`, off by default): select all before typing, so typing replaces the text; no
  DEL key (DEL in an empty field removes chips or rows in some apps). Tested on an emulator.
- A/B (Main, insert vs replace, 120 fresh tasks) stopped at 42 / 240 episodes: **no result**. Resume with
  `bash scripts/training/r15/mac_type_ab.sh <server url>`.

## What the data says about next steps

| Option | Expected | Cost |
|---|---|---|
| Finish the typing test; if it wins, make "replace" typing the default (and change the phone app's typing the same way) | A real but modest share of tasks | Mac only, about 5 h |
| More fine-tuning data of the same kind (an "FB4") | Not recommended: a dozen fine-tunes changed when the model stops, not what it can do | Colab |
| Learning from its own failed attempts at much larger scale, or a larger model | The only levers aimed at looping and self-checking; uncertain | Large |

## Compute

Everything is off. The cloud machines were deleted on 2026-12-02 ([infrastructure.md](infrastructure.md#cost-controls)).
````

### eval/pool/README.md (new file)

````markdown
# eval/pool/

The round 15 practice pool: Android emulators that start every task from a clean snapshot, tasks with exact checkers,
and the runners that collect attempts. What it was used for: [docs/rounds.md](../../docs/rounds.md#round-15-our-own-practice-environment-and-new-apps-2026-11-28-to-12-02).

## Tasks

| File | What it holds |
|---|---|
| `registry.py`, `tasks.py` | The 146 task types (`registry.py` collects them); `tasks.py` holds the stock-app tasks and the held-out apps Catima and openScale. Each checks the result by reading the app's data |
| `tasks_apps2.py` | AnkiDroid and Simple Time Tracker (training), MedTimer and Cavity (held out) |
| `tasks_apps3.py` | Stock apps that had no task before: Messages, Photos, Calendar, Camera |
| `tasks_sim_*.py`, `simapps_*.py`, `simui.py` | Simulated apps we wrote (shopping, travel, food, chat, dating) served to the emulator's browser |
| `tasks_web.py` | Tasks on real websites |
| `tasks_fdroid.py` | Tasks on 283 F-Droid apps; no checker, graded by the blind judge |
| `validate*.py` | Each checker must reject the untouched start, accept a scripted solution and reject listed near-misses |

## Running

| File | What it does |
|---|---|
| `run_pool.py` | Main (or any model served by llama.cpp) attempts tasks; one JSON file plus screenshots per episode |
| `run_teacher.py`, `gemini_teacher.py` | Demonstrations by a teacher model (MAI-UI-8B; Gemini was tried once) |
| `run_recovery.py` | Replays Main's run up to its mistake, then the teacher continues |
| `fdroid_tour.py` | Installs each new app, opens it, saves its first screen (used to write tasks) |
| `device.py` | The adb device: reset, device profiles (screen size, font, dark mode, pop-ups), home-screen launchers |
| `pool_env.py` | Carries out the model's actions (tap, type, scroll, ...) |
| `setup_pool_avd.py` | Builds the emulator image the pool starts from |

**Typing setting:** by default, typing inserts text at the cursor, like AndroidWorld and the phone app.
`POOL_TYPE_REPLACE=1` selects the field's text first, so typing replaces it. It is off by default because its test was
not finished ([round15_fb3_report.md](../../docs/round15_fb3_report.md)).
````

### eval/README.md (changed row)

````markdown
| `pool/` | Round 15 practice pool: tasks with exact checkers, tasks on 283 F-Droid apps, the runners for Main, the teacher and corrections, and the emulator harness; see [pool/README.md](pool/README.md) |
````

## Answer format
1. One line: `VERDICT: readable | needs changes | not readable` and one sentence why.
2. Table: | previous # | fixed? (yes/partly/no) | remaining issue, if any |.
3. New findings, at most 8: | # | file / section | problem | exact current text (short quote) | suggested rewrite |.
Be brief.
