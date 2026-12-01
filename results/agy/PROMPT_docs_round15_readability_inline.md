# Review request: readability of the updated project documentation (read-only; answer from the material below)

The owner's rule for this repository's documentation: **it must be readable by humans and not dense**: tables and
bullets first, short sentences, plain words, every number easy to place, no unexplained jargon or internal shorthand,
nothing a newcomer cannot follow. The readers are engineers who know machine learning but not this project.

Below are the sections that were added or changed to document "round 15" (an experiment phase of an Android phone-use
agent; "Main" is the project's released model). Judge ONLY readability and clarity, not the research itself, except
when a number or claim looks inconsistent between sections (report that too).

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
- Demonstrations on 92 new apps gave no gain on 20 similar apps held back (15 vs 15 of 80 tasks).
- One failure is mechanical: typing into a field that already holds text adds to it ("0.0" + "64.4" becomes
  "0.064.4"). A fix exists in the test harness but has not been measured yet.

Every round with its numbers and decision: [docs/rounds.md](docs/rounds.md).
````

### docs/rounds.md (new round-15 section)

````markdown
## Round 15: our own practice environment and new apps (2026-11-28 to 12-02)

**Idea:** stop relying on public recordings. Let Main practise on emulators we control, check every attempt, and train
on what worked, on many more apps than before. **Result:** the environment works; no model trained from it beat Main.

### What we built

| Piece | What it is |
|---|---|
| Practice pool | 14 cloud emulators (5 Azure VMs, 1 AWS EC2 host) plus 3 on the Mac; read-only snapshots, reset per task |
| Tasks with exact checkers | 146 task types on stock and offline apps, each checked by reading the app's own data |
| New apps | 283 open-source F-Droid apps with 1,132 generated tasks; 3 extra home-screen launchers; small/large/dark/large-font device profiles |
| Teacher | MAI-UI-8B (a 4x larger agent) on a Colab GPU, for demonstrations and for finishing Main's mistakes |
| Blind judge | Claude Haiku agents grade apps without checkers from the final screens, never told which model ran (precision 0.97, recall 0.91 against exact checkers) |

### How candidates were judged

Main and each candidate ran the same tasks on the Mac (temperature 0, paired):

| Test set | Tasks | Graded by |
|---|---|---|
| Held-out 2: MedTimer, Cavity, Forkful, Kayak/OpenStreetMap | 69 | exact checkers |
| Catima + openScale | 30 | exact checkers (judge where undecided) |
| 30 held-out F-Droid apps | 120 | blind judge |
| Carve-out: 20 new apps never used for any decision | 80 | blind judge (reported separately) |

Rule: a candidate replaces Main only if it solves more in total, loses no set by more than 2, and does not declare
"done" falsely more often.

### Candidates and results

| Candidate | Trained on | Solved vs Main | False "done" vs Main | Decision |
|---|---|---|---|---|
| Pool rounds 1–3 (round 1, variants A, B, C) and controls R0, R0b | Main's own checked successes and fixes on the practice pool | within noise or worse (C: 8 vs 11 of 69); variant B lost on AndroidWorld (13 vs 19 of 116) | worse (round 1: 39 vs 25) | Negative |
| FD1 and two variants | Demonstrations on new apps | 4–7 vs 11 of 69 | up to 27 vs 14 | Negative |
| RL1, RL1b | Reinforcement learning on Main's own attempts | 10 and 6 vs 11 of 69 | 19 vs 14 | Negative |
| FB1 | Retrained from scratch with 9 % new, more varied rows | 58 vs 53 of 219 | 60 vs 46 | Negative |
| FB2 | FB1 + 4x more "fix the mistake" rows | 10 vs 13 of 69 | 26 vs 14 | Negative |
| FB3 | FB1 + double-checked demonstrations on 92 new apps | 60 vs 54 of 219; carve-out 15 vs 15 | 73 vs 44 | Negative |

Main's own count on held-out 2 is 11 or 13 of 69 depending on the row: each comparison served both models on the same
hardware (Colab GPU or the Mac), and the two differ slightly.

### What we learned

- **Main and every candidate fail mostly the same tasks.** New data changed *how* the model fails, not *how often*:
  stuck runs either loop until the step limit (Main) or end with a false "done" (the candidates).
- **Training on successes teaches stopping.** Every success ends with "done", so more successes make the model declare
  "done" sooner, also when it is not.
- **No transfer to unseen apps.** Demonstrations on 92 new apps gave nothing on 20 similar apps held back (15 vs 15).
- **Loops are the largest failure:** 93 % of Main's runs that hit the step limit repeat the same action.
- **A mechanical failure hides inside "false done":** typing into a field that already holds text adds to it instead
  of replacing it ("0.0" + "64.4" becomes "0.064.4"); 15 of 16 such typing steps failed. A harness fix exists
  (`POOL_TYPE_REPLACE=1`, off by default); its test was stopped before it finished, so its effect is not measured.

### Reports

| Report | Covers |
|---|---|
| [round15_overnight_report.md](round15_overnight_report.md) | Night 1: the practice pool, pool rounds 1–3 |
| [round15_night2_report.md](round15_night2_report.md) | Night 2: new apps, FD1, RL1 |
| [round15_night3_report.md](round15_night3_report.md) | Night 3: FB1, FB2, collecting fixes on 14 emulators |
| [round15_fb3_report.md](round15_fb3_report.md) | FB3, the failure map, the typing fix |

**Decision:** Main stays the main model. No round-15 model was published.
````

### docs/rounds.md (two new rows of the 'All rounds' table; header shown)

````markdown
| Round | Date | Model | Idea | Offline gate | Seed 30 | False "done" | Decision | Rules |
|---|---|---|---|---|---|---|---|---|
| 12–14 | 11-26 | Counterfactual+DoneCheck / OwnHistoryRL / OwnHistorySFT | An "is it done?" check; RL and SFT on its own mistakes | failed | — | — | Negative | [round 12](preregistrations/round-12-done-check.md), [13](preregistrations/round-13-yardstick-own-history.md), [14](preregistrations/round-14-own-history-vs-control.md) |
| 15 | 11-28 to 12-02 | 14 candidates (pool rounds 1–3, FD1, RL1, FB1–FB3) | Practice on our own emulators and on 283 new apps | own held-out apps (below) | — | — | Negative: none beat Main on apps it never saw | [round 15 preregistration](preregistrations/round-15-verified-own-rollouts.md) |
````

### docs/evaluation.md (new section)

````markdown
## Round 15 app tests (own emulators)

Used to judge the round-15 candidates ([rounds.md](rounds.md#round-15-our-own-practice-environment-and-new-apps-2026-11-28-to-12-02)).
None of these apps or tasks was used for training; the carve-out was used for no decision before FB3.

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
````

### docs/infrastructure.md (new rows)

````markdown
| Round 15 (2026-11-28 to 12-02) | Practice emulators: 5 Azure VMs (D4s, 2 emulators each) and 1 AWS EC2 `m7i.2xlarge` (nested virtualisation, 4 emulators); training and the MAI-UI-8B teacher on Colab L4 / A100 (two accounts); held-out tests on the Mac (3 emulators); judging by Claude Haiku agents |
| 11-30 | An AndroidWorld run on a Linux host froze its display (97 of 99 episodes one unchanged screen) yet passed setup checks | Run discarded; `analysis/aw_screen_check.py` now runs before any AndroidWorld number is reported |
| 12-01 | The AWS login expired during a shutdown, so the EC2 host kept running for a few hours | Stopped once the owner signed in again; AWS steps are now done first |
| 12-02 | The typing test's tasks needed app files (APKs) that were only on the cloud hosts, not the Mac | Fetched from F-Droid with SHA-256 checks before the run |
````

### eval/README.md (changed row)

````markdown
| `pool/` | Round 15 practice pool on read-only emulators: `registry.py` / `tasks.py` (146 task types with exact-change checkers), `tasks_fdroid.py` (tasks on 283 F-Droid apps, graded by the blind judge), `validate.py` (each checker rejects the untouched start, accepts a scripted solution, rejects listed near-misses), `run_pool.py` (Main attempts), `run_teacher.py` (MAI-UI-8B demonstrations), `run_recovery.py` (replay to a mistake, then the teacher continues), `device.py` (adb device, device profiles, launchers) / `pool_env.py` (action execution; `POOL_TYPE_REPLACE=1` makes typing replace a field's text, off by default) |
````

## Answer format
1. One line: `VERDICT: readable | needs changes | not readable` and one sentence why.
2. A findings table: | # | file / section | problem (dense, jargon, unclear, inconsistent, too long) | exact current text (short quote) | suggested rewrite |.
   At most 15 findings, most important first. Quote exactly so the text can be found.
3. Up to 3 bullets on structure (order of sections, what to cut or move), if any.
Be concrete and brief.
