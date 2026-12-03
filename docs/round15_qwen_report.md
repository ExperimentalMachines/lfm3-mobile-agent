# Round 15, Qwen3.5-2B on Main's data (2026-12-02 to 12-03, Asia/Manila)

- **Main** = the released model, `experimentalmachines/LFM3-VL-2B-MobileAgent` @0a159c96 (LFM3-VL-2B base).
- **Qwen** = this run: the other 2B base model, `Qwen/Qwen3.5-2B` @15852e8c, trained on Main's data with Main's recipe.
- Rules fixed in advance and the dated log: [round 15 preregistration](preregistrations/round-15-verified-own-rollouts.md)
  (entries from 2026-12-02 06:34). Previous report: [round15_fb3_report.md](round15_fb3_report.md).

## Terms

| Term | Meaning |
|---|---|
| Held-out 2 | 69 tasks on 4 apps never trained on (MedTimer, Cavity, Forkful, Kayak/OpenStreetMap in the browser); exact checkers |
| Catima + openScale | 30 tasks on 2 offline apps never trained on; exact checkers |
| F-Droid set | 120 tasks on 30 held-out open-source apps from F-Droid; graded by the blind judge |
| Decision sets | The three sets above (219 tasks); the replacement rule is applied to them |
| Carve-out | 80 tasks on 20 more held-out F-Droid apps, reported separately |
| Exact checker | Code that reads the app's own data to decide success |
| Blind judge | Claude Haiku agents that grade the final screens without knowing which model ran |
| False "done" | The model said it had finished, but the task was not solved |
| FB1, FB3 | Earlier round-15 candidates on the LFM3 base; both lost to Main |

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

Qwen-only changes, as in our earlier Qwen3.5-2B comparison on AndroidControl data (there the two bases were level:
16 vs 15 of 116 AndroidWorld tasks):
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

- A few runs were judged solved even though they hit the step limit, so a row's columns can add up to slightly more
  than its task count. The next table counts each task once.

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
- Both models fail mostly the same tasks: Qwen also failed 153 of the 163 tasks Main failed.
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
| 12-02 14:58 | Training finished; GGUF converted on the VM, checked by sha256 on the Mac | About 19 Colab units used in all (balance 47.8 -> 28.5; cap 30) |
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
