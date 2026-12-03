# Readability review of new and changed documentation (read-only; answer only from the material below)

Owner's rule: documentation **must be readable by humans and not dense**: tables and bullets first, short sentences,
plain words, every number easy to place, no unexplained jargon. Readers: engineers who know ML but not this project.
Also flag any number that contradicts another number in the material, and any claim the tables do not support.

Context: a final experiment trained the other 2B base model (Qwen3.5-2B) on exactly the main model's data and recipe,
to test whether the base model was the limit. The new report and the changed sections are below.

### docs/round15_qwen_report.md (new file, whole)

````markdown
# Round 15, Qwen3.5-2B on Main's data (2026-12-02 to 12-03, Asia/Manila)

- **Main** = the released model, `experimentalmachines/LFM3-VL-2B-MobileAgent` @0a159c96 (LFM3-VL-2B base).
- **Qwen** = this run: the other 2B base model, `Qwen/Qwen3.5-2B` @15852e8c, trained on Main's data with Main's recipe.
- Rules fixed in advance and the dated log: [round 15 preregistration](preregistrations/round-15-verified-own-rollouts.md)
  (entries from 2026-12-02 06:34). Previous report: [round15_fb3_report.md](round15_fb3_report.md).

## Bottom line

- **Qwen does not replace Main.** With the data held fixed, the other base model solves fewer tasks on apps it has
  never seen: 39 vs 56 of 219 (p = 0.008). On the 20-app carve-out the two are level (11 vs 12 of 80).
- **The base model was not the limit.** All 14 earlier candidates in round 15 failed with LFM3 as the base. Swapping
  the base made things worse, not better, so the choice of LFM3 for Main stands.
- **Qwen fails differently.** It claims "done" falsely less often than Main, but runs out of steps more often, and it
  loses tasks Main solves.

## The question

Every round-15 candidate lost to Main. Was that the data, or the LFM3 base model? To find out, we kept everything the
same except the base:

| Held fixed | Value |
|---|---|
| Data | Main's training data exactly: `experimentalmachines/MobileAgent-SFT` @3375539, 92,229 rows, nothing added |
| Recipe | LoRA r64/alpha128, lr 2e-4, cosine, warm-up 0.03, 1,250 steps x 32 rows, max_pixels 774,400, seed 42 |
| Evaluation | Mac, Metal, Q8_0 GGUF, temperature 0, the same tasks, emulators and device profiles as Main's episodes |
| Grading | Exact checkers where they exist; elsewhere the blind judge, with Main's and Qwen's episodes shuffled together |

Qwen-only changes, as in the earlier Qwen runs:
- A chat template that marks the assistant's turns, so training counts only the model's own outputs.
- LoRA on Qwen's own layer names, which include its linear-attention projections.

## Results (Mac, Metal, T = 0, paired)

| Set | Solved Main / Qwen | Only Main / only Qwen | False "done" Main / Qwen | Out of steps Main / Qwen |
|---|---|---|---|---|
| Held-out 2 (69) | 13 / 9 | 4 / 0 | 14 / 7 | 43 / 53 |
| Catima + openScale (30) | 12 / 5 | 7 / 0 | 8 / 5 | 10 / 20 |
| 30 held-out F-Droid apps (120) | 31 / 25 | 16 / 10 | 21 / 20 | 71 / 77 |
| **Decision sets (219)** | **56 / 39** (pooled p = 0.008) | **27 / 10** | 43 / 32 | 124 / 150 |
| 20-app carve-out (80), reported separately | 12 / 11 (p = 1.0) | 4 / 3 | 27 / 22 | 41 / 47 |

Pre-registered rule (Qwen replaces Main only if all three hold):

| Condition | Result |
|---|---|
| More solved in total | **No** (39 vs 56) |
| No set worse by more than 2 | **No** (held-out 2 is 4 worse, Catima + openScale 7 worse) |
| False "done" not higher | Yes (32 vs 43) |

**Decision: Main stays.**

## How the outcomes moved (219 decision tasks, Main -> Qwen)

| Main's outcome | Qwen's outcome | Tasks |
|---|---|---|
| Out of steps | Out of steps | 101 |
| False "done" | Out of steps | 30 |
| Solved | Solved | 29 |
| Solved | Out of steps | 17 |
| Out of steps | False "done" | 11 |
| False "done" | False "done" | 11 |
| Solved | False "done" | 10 |
| Out of steps | Solved | 8 |
| False "done" | Solved | 2 |

- Qwen lost 27 of Main's 56 successes and gained only 10 new ones.
- Most of Main's false "done" runs became out-of-steps runs for Qwen (30 tasks). Qwen is more hesitant to stop, but
  that does not turn into more successes.
- Qwen is also slower on the Mac: about 14 s per step vs Main's 12 s, and it takes more steps (20.3 vs 18.6 on average).

## Caveats

- **Judge noise.** Re-judging the same Main episodes gave 28, 29 and 31 F-Droid successes in FB1's, FB3's and this
  judging, and 15 vs 12 on the carve-out. Each comparison is still fair, because both models are always judged in one
  shuffled pool. The Qwen gap on the decision sets (27 vs 10 one-sided tasks) is far larger than this noise.
- **The two sets with exact checkers decide it on their own.** On held-out 2 and Catima + openScale no judge is
  involved, and Qwen solved no task that Main missed (11 vs 0).
- **One training run per base.** A different learning rate or longer training might suit Qwen better. The recipe was
  held fixed on purpose: the question was the base model, not a new tuning search.

## Run log

| When (PHT) | What happened | Effect |
|---|---|---|
| 12-02 06:46 | Training started on a Colab L4. No A100 was available all day ("Service Unavailable") | About 6.7 h of training instead of about 2 h |
| 12-02 08:46 | Colab reclaimed the VM at step 356. The 790 MB checkpoint was too big for one upload | `colab_run.sh` now uploads checkpoints in 30 MB parts. Resumed from step 300 with the same optimizer state |
| 12-02 12:00 | An attempt to move to an A100 got an L4 again | About 20 min lost |
| 12-02 14:58 | Training finished; GGUF converted on the VM, checked by sha256 on the Mac | 18.5 Colab units used (cap 30) |
| 12-02 ~19:57 | The Mac restarted; the evaluation had already stopped at 17:32 | Rerun detached with `scripts/training/r15/qwen_resume.sh`; finished episodes skipped |
| 12-02 21:53 and 12-03 00:48 | Paused at the owner's request, resumed later | Interrupted episodes re-run from the start |
| 12-03 09:01 | Last carve-out episode finished; judging done by 09:05 | Nothing left running |

## Files

| What | Where |
|---|---|
| Training, conversion and evaluation scripts | `scripts/training/r15/vm_train_qwen.sh`, `vm_post_qwen.sh`, `qwen_after.sh`, `qwen_resume.sh` |
| Episodes | `results/round15/{heldout2,heldout3,heldout_fd,heldout_bd}/qwen/` |
| Blind judging | `results/round15/heldout_fd/blind_n5/`, `results/round15/heldout_bd/blind_c2/` (maps next to them) |
| Scores and the rule | `results/round15/qwen_decision.json` (`analysis/fb1_score.py --cand qwen`) |
| Judge prompt | `analysis/blind_judge_prompt.txt` |
| Model files (not published, not in git) | On the Mac only: `models/qwen1/` (GGUF) and `results/round15/train/qwen1/` (LoRA and merged weights) |
````

### README.md (round-15 paragraph)

````markdown
**Round 15 (2026-11-28 to 12-03)** changed approach: instead of public recordings, Main practised on emulators we
control: stock apps with exact checkers, and 283 new open-source apps graded by an AI judge where no checker exists. Fourteen candidates were trained
from that data; **none beat Main on apps it had never seen.** A fifteenth tested the base model instead of the data.

- New data changed *how* the model fails, not *how often*: when stuck, Main loops until the step limit, while the
  candidates more often say "done" too early.
- Training on demonstrations from 92 new apps gave no gain on 20 similar apps held back: Main and the retrained
  model both solved 15 of 80 tasks.
- The base model was not the limit: Main's data and recipe on Qwen3.5-2B instead of LFM3 solved fewer tasks on
  unseen apps (39 vs 56 of 219).
- One failure is mechanical: typing into a field that already holds text adds to it ("0.0" + "64.4" becomes
  "0.064.4"). A fix exists in the test harness; its effect has not been measured yet.
````

### docs/rounds.md (round-15 section)

````markdown
## Round 15: our own practice environment and new apps (2026-11-28 to 12-03)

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
**RL1, RL1b** = reinforcement learning, gentle and 5 times stronger; **FB1 to FB3** = retrained from the base model; **Qwen** = Main's data and recipe on another 2B base model, Qwen3.5-2B.
**AndroidWorld** is the public 116-task benchmark used in earlier rounds.

| Candidate | Trained on | Solved: candidate vs Main | False "done": candidate vs Main | Decision |
|---|---|---|---|---|
| Pool rounds 1–3 (round 1, variants A, B, C) and controls R0, R0b | Main's own checked successes and fixes on the practice pool | C: 8 vs 11 of 69; R0: 9 vs 11 of 69; variant B lost on AndroidWorld (13 vs 19 of 116) | round 1: 39 vs 25 of 85 (practice-pool test) | Negative |
| FD1 and two variants | Demonstrations on new apps | 4 to 7 vs 11 of 69 | up to 27 vs 14 of 69 | Negative |
| RL1, RL1b | Reinforcement learning on Main's own attempts | 10 and 6 vs 11 of 69 | 19 vs 14 of 69 | Negative |
| FB1 | Main's data plus 9 % new, more varied practice examples | 58 vs 53 of 219 | 60 vs 46 of 219 | Negative |
| FB2 | FB1 plus 4 times more "fix the mistake" examples from the teacher | 10 vs 13 of 69 | 26 vs 14 of 69 | Negative |
| FB3 | FB1 plus double-checked demonstrations on 92 new apps | 60 vs 54 of 219; carve-out 15 vs 15 of 80 | 73 vs 44 of 219 | Negative |
| Qwen | Main's data and recipe, unchanged, on the Qwen3.5-2B base | 39 vs 56 of 219 (p = 0.008); carve-out 11 vs 12 of 80 | 32 vs 43 of 219 | Negative: the base model was not the limit |

- Main's own score moves a little between rows. On held-out suite 2 it is 11 when both models ran on a Colab GPU and
  13 when both ran on the Mac. On the 219 decision tasks it is 53 in FB1's comparison, 54 in FB3's and 56 in Qwen's: the blind
  judge grades a few of the same F-Droid episodes differently each time it re-judges them (carve-out: 15, then 12).

### What we learned

- **Main and every candidate fail mostly the same tasks.** New data changed *how* the model fails, not *how often*:
  stuck runs either loop until the step limit (Main) or end with a false "done" (the candidates).
- **Training on successes teaches stopping.** Every success ends with "done", so more successes make the model declare
  "done" sooner, also when it is not.
- **No transfer to unseen apps.** Demonstrations on 92 new apps gave nothing on 20 similar apps held back: Main and FB3
  both solved 15 of 80.
- **The base model was not the limit.** Main's data and recipe on Qwen3.5-2B instead of LFM3 solved fewer tasks on
  unseen apps (39 vs 56 of 219); Qwen solved no exact-checker task that Main missed.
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
| [round15_qwen_report.md](round15_qwen_report.md) | Qwen3.5-2B on Main's data: is the base model the limit? |

**Decision:** Main stays the main model. No round-15 model was published.
````

## Answer format
1. One line: `VERDICT: readable | needs changes | not readable` and one sentence why.
2. At most 8 findings that would really confuse a reader or are factually inconsistent (no style nits):
   | # | file | problem | exact text (short quote) | suggested rewrite |
