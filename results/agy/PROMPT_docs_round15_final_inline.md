# Final check: readability of the documentation after the second round of fixes (read-only)

Owner's rule: readable by humans, not dense (tables and bullets first, short sentences, plain words, every number easy
to place, no unexplained jargon). Your previous re-check is below, then the current text. Say whether each remaining item
is fixed now, and list only NEW problems that would really confuse a reader (no style nits).

## Your previous re-check
VERDICT: needs changes — The edits fixed most of the structure, jargon, and consistency issues, but one numerical mismatch (#3) remains unfixed, three items (#5, #6, #10) are only partly fixed, item #4 was outside the provided excerpt, and a few small factual/clarity slips remain.

| previous # | fixed? (yes/partly/no) | remaining issue, if any |
|---|---|---|
| 1 | yes | — |
| 2 | yes | — |
| 3 | no | Still says `Main 149 of 161, FB3 100 of 126` without explaining why the denominators differ from the `124 + 40 = 164` and `87 + 40 = 127` step-limit totals above. |
| 4 | no | The "All rounds" table earlier in `docs/rounds.md` was not included in the revised excerpt, so this fix cannot be verified here. |
| 5 | partly | `R0`, `C`, `FD1`, `RL1`, `FB1–FB3`, and `FB2` are defined, but `R0b`, `RL1b`, `round 1, variants A, B`, and `AndroidWorld` are still unexplained, and `FB1` still says `9 % new, more varied practice rows` ("rows" instead of examples). |
| 6 | partly | `219` total, `15 vs 15 of 80`, and `60 vs 46 of 219` are fixed, but `round 1: 39 vs 25 (pool test)` and `R0: 9 vs 11` still omit the task-count denominator (`of N`). |
| 7 | yes | — |
| 8 | yes | — |
| 9 | yes | — |
| 10 | partly | `intents` was replaced with `step-by-step notes` and `16 times` was clarified, but the table still does not say which model(s) the 60 sampled runs came from. |
| 11 | yes | — |
| 12 | yes | — |
| 13 | yes | — |
| 14 | yes | — |
| 15 | yes | — |

| # | file / section | problem | exact current text (short quote) | suggested rewrite |
|---|---|---|---|---|
| 1 | `README.md` / What we tried after the main model | inaccurate / unclear | `on 283 new open-source apps as well as stock ones, with every attempt checked.` | `on stock apps with exact checkers and 283 new open-source apps (graded by an AI judge where no checker existed).` |
| 2 | `docs/rounds.md` / Candidates and results | unexplained jargon | `round 1: 39 vs 25 (pool test)` | `round 1: 39 vs 25 of <N> (practice-pool test)` |
| 3 | `docs/evaluation.md` / Round 15 app tests | inconsistent with `docs/rounds.md` | `**How a run works:** the Mac's 3 emulators, llama.cpp on Metal, Q8_0 model files` | `**How a run works:** early runs used a Colab GPU; later runs used the Mac's 3 emulators with llama.cpp on Metal and 8-bit quantized (Q8_0) model files` |
| 4 | `docs/round15_fb3_report.md` / Failure map | unclear unit | `4 of 60 typing steps ("Expires" -> "Expir"); not addressed` | `4 of the 60 sampled runs had dropped characters while typing ("Expires" -> "Expir"); not addressed` (or state the true typing-step count if not 60) |
| 5 | `docs/round15_fb3_report.md` / Failure map | unclear count | `A/B (Main, insert vs replace, 120 fresh tasks) stopped at 42 / 240 episodes: **no result**.` | `A/B (Main, insert vs replace on 120 fresh tasks = 240 paired episodes) stopped at 42 of 240: **no result**.` |
| 6 | `eval/pool/README.md` / Running & Typing setting | unexplained jargon | `The adb device:` and `like AndroidWorld and the phone app.` | `Android emulator control (via adb):` and `like the AndroidWorld benchmark and the on-device helper app.` |


## Current text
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
control: stock apps with exact checkers, and 283 new open-source apps graded by an AI judge where no checker exists. Fourteen candidates were trained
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

Names: **round 1, variants A and B, C** = four mixes of practice-pool data (C is round 3); **R0, R0b** = Main's recipe
re-run with no new data, as a control (R0b with a smaller learning rate); **FD1** = trained on F-Droid demonstrations;
**RL1, RL1b** = reinforcement learning, gentle and 5 times stronger; **FB1 to FB3** = retrained from the base model.
**AndroidWorld** is the public 116-task benchmark used in earlier rounds.

| Candidate | Trained on | Solved: candidate vs Main | False "done": candidate vs Main | Decision |
|---|---|---|---|---|
| Pool rounds 1–3 (round 1, variants A, B, C) and controls R0, R0b | Main's own checked successes and fixes on the practice pool | C: 8 vs 11 of 69; R0: 9 vs 11 of 69; variant B lost on AndroidWorld (13 vs 19 of 116) | round 1: 39 vs 25 of 85 (practice-pool test) | Negative |
| FD1 and two variants | Demonstrations on new apps | 4 to 7 vs 11 of 69 | up to 27 vs 14 of 69 | Negative |
| RL1, RL1b | Reinforcement learning on Main's own attempts | 10 and 6 vs 11 of 69 | 19 vs 14 of 69 | Negative |
| FB1 | Main's data plus 9 % new, more varied practice examples | 58 vs 53 of 219 | 60 vs 46 of 219 | Negative |
| FB2 | FB1 plus 4 times more "fix the mistake" examples from the teacher | 10 vs 13 of 69 | 26 vs 14 of 69 | Negative |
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

**How a run works:** both models on the same hardware (early comparisons on a Colab GPU; FB1 to FB3 on the Mac's 3
emulators with llama.cpp on Metal), 8-bit (Q8_0) model files, temperature 0, one attempt per task, the same tasks and
the same device profile per task (default, small, dense, large font, dark, pop-ups).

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
| Failed runs that hit the step limit are loops | The same action at least 3 times in the last 10 steps: Main 149 of 161, FB3 100 of 126 (all four sets; failed runs only, so 3 of Main's and 1 of FB3's step-limit runs that were judged solved are not counted) |
| False "done" is mostly a wrong or unsaved value | Of 60 sampled false "done" runs (32 Main, 28 FB3): wrong or unsaved value 34, never reached the right screen 8, stopped part-way through a multi-part task 5, wrong answer 5, unclear 8 |
| The model believes it is done | Its own step-by-step notes claim the missing step in 55 of 60 |
| Typing into a filled field merges text | In 60 sampled runs of both models, the first typing step hit a filled field 16 times; 15 of those merged ("0.0" + "64.4" -> "0.064.4"); typing into an empty field never did |
| Characters are sometimes dropped while typing | In 4 of the same 60 typing steps ("Expires" -> "Expir"); not addressed |

- Why the merge happens: both the test harness and the phone app insert text at the cursor without clearing what is
  already there, and Main's training data almost never shows clearing a field first.
- Fix (harness only, `POOL_TYPE_REPLACE=1`, off by default): select all before typing, so typing replaces the text; no
  DEL key (DEL in an empty field removes chips or rows in some apps). Tested on an emulator.
- Typing test (Main with insert vs replace typing, 120 fresh tasks, so 240 runs) stopped after 42 of 240 runs: **no result**. Resume with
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
| `device.py` | Controls the emulator through adb (Android's debug bridge): reset, device profiles (screen size, font, dark mode, pop-ups), home-screen launchers |
| `pool_env.py` | Carries out the model's actions (tap, type, scroll, ...) |
| `setup_pool_avd.py` | Builds the emulator image the pool starts from |

**Typing setting:** by default, typing inserts text at the cursor, like the AndroidWorld benchmark and the phone app.
`POOL_TYPE_REPLACE=1` selects the field's text first, so typing replaces it. It is off by default because its test was
not finished ([round15_fb3_report.md](../../docs/round15_fb3_report.md)).
````

### docs/infrastructure.md (teardown note)

````markdown
- Teardown of round 15 (2026-12-02): every result and log on the six cloud hosts was first copied to the project Mac
  (175,262 files, 12 GB, outside the repository; file counts checked per host). Then the AWS EC2 host (with its disk,
  security group and key pair) and the seven Azure resource groups (5 VMs with their disks, public IPs and networks)
  were deleted. No Colab session was left running.
````

## Answer format
1. One line: `VERDICT: readable | needs changes | not readable` and one sentence why.
2. Table: | item | fixed? | note |.
3. At most 5 new findings, only if they matter: | # | file | problem | exact text | rewrite |.
