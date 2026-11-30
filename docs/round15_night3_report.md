# Round 15, night 3 report (2026-11-30 evening to 2026-12-01, Asia/Manila)

Main = `experimentalmachines/LFM3-VL-2B-MobileAgent` @0a159c96. Pre-registration: `docs/preregistrations/round-15-verified-own-rollouts.md`
(entries 2026-11-30 18:08 to 2026-12-01 02:56).

## Bottom line

- **FB1 (retrain from base + 9 % new, more diverse data) does not replace Main.** It solves a little more (58 vs 53 over
  three held-out sets, within noise in every set) but declares "done" too early more often (60 vs 46).
- **Corrections (what to do right after Main's own mistake) were collected on all 14 cloud emulators** with two
  MAI-UI-8B teachers, including the **first corrections on new apps** (139 verified by the blind judge on 41 apps).
- **FB2 = FB1 with all verified corrections** (1,138 correction rows instead of 288) is **worse**: held-out 2 10 of 69
  (Main 13, FB1 14), false "done" 26 (Main 14, FB1 22). More corrections added more "complete" targets than "keep going"
  ones. Main stays.

## FB1 vs Main (Mac, Metal, T = 0, paired; F-Droid set judged blind)

| Held-out set | Main | FB1 | Only FB1 / only Main | p | False "done" Main / FB1 |
|---|---|---|---|---|---|
| Held-out 2: MedTimer, Cavity, Forkful, Kayak/OSM (69) | 13 | 14 | 8 / 7 | 1.0 | 14 / 22 |
| Catima + openScale (30) | 12 | 14 | 3 / 1 | 0.63 | 8 / 6 |
| 30 unseen F-Droid apps (120) | 28 | 30 | 6 / 4 | 0.75 | 24 / 32 |
| **Total** | **53** | **58** | | | **46 / 60** |

- Rule (fixed before the F-Droid set was judged): more in total yes, no set worse yes, false "done" not higher **no**.
- What changed: FB1 runs out of steps less often and stops too early more often; per app it moved (Forkful 2 -> 8,
  MedTimer 5 -> 1) rather than lifting the level.
- Judging: 240 packets (both models shuffled, random ids, neutral image names), 12 Claude Haiku subagents, all returned.

## Corrections collected tonight (final, stopped 07:06)

| Kind | Attempts | Verified |
|---|---|---|
| Pool apps: injected detour | 412 | 306 |
| Pool apps: environment interruption | 275 | 181 |
| Pool apps: false "done" | 614 | 132 |
| Pool apps: real mistake | 158 | 106 |
| New apps (judged before the FB2 cut) | 241 | 139 (blind judge) |
| New apps (after the cut, not judged) | 166 | - |
| **Total** | **1,866** | **725 pool + 139 new-app** |

- By mode (nights 1-3, pool apps): injected detour ~75 %, real mistake ~65 %, false "done" ~25 % verified.
- Three nights in total: ~3,300 correction attempts.
- Why collection stopped at 07:06: FB1's mixing caps already drop 41 % of built correction rows (the 4 stock apps hit
  their 35 % ceiling), so more pool-app corrections mostly never reach training, and the held-out sets (219 tasks) cannot
  resolve small effects. Only new-app corrections (all kept) add diversity.

## Changes made during the night (each logged in the pre-registration)

| Time | Change | Why |
|---|---|---|
| 22:41 | 7 task types deferred to a last pass | 0 verified in >= 5 attempts each; each attempt ran to the 25-step limit |
| 23:10 | Odd emulators start with real mistakes / detours | False "done" alone (~1,100 jobs, ~20 % verified) would have filled the night |
| 23:33 | Second teacher on the other Colab account (az1-az4) | One L4 at ~72 % busy for 14 emulators; the other account had 141 units |
| 01:22 | FB1 rule definitions fixed; atomic episode writes | agy review findings (verified) |
| 02:56 | FB2 pre-registered | FB1's extra false "done"; corrections are the rows that teach "not done yet" |

## FB2 (result: Main stays)

- Rows: FB1's 1,542 non-correction rows + 1,138 correction rows (FB1's caps, continuations <= 12 per task type), minus
  39 rows whose history opens a held-out app and 62 wrong-app detour rows. Review: 3 of 120 sampled rows wrong (2.5 %),
  all one pattern (teacher keeps working inside the wrong app), fixed at the source.
- Training: Main's recipe from base, 1,250 x 32, on an A100 (other Colab account), 03:05 to ~05:05.
- Evaluation: held-out 2 (Mac, T = 0): solved Main 13 / FB1 14 / **FB2 10**; false "done" 14 / 22 / **26**; ran out of
  steps 42 / 33 / 33. FB2 vs Main 2 wins / 5 losses (p = 0.45). Worse than Main by 3 on one set: the rule fails, so the
  other two sets were not run (Mac freed at 07:41).
- Why (checked in the rows): every verified correction ends with the teacher's "complete"; FB2's stop targets rose from
  293 to 497 (16.0 % -> 18.6 % of rows), while each false-"done" correction adds only one "keep going here" row.
- Lesson: "not finished yet" needs rows that continue on screens that look done, without adding stop targets.

## Compute

| Resource | Use tonight | State |
|---|---|---|
| Colab `colab-b` L4 | FB1 training (16:03-21:50), then teacher 1 | stopped 07:06 (~5 units left) |
| Colab `colab` (other account) | teacher 2 (L4, 23:33-07:06), FB2 training (A100, 03:02-05:17) | stopped (~110 units left) |
| EC2 m7i.2xlarge | 4 emulators, hub for both teachers | stopped 07:12 (after the AWS login renewal); Colab VM rules revoked |
| Azure 5 x D4s_v5 | 10 emulators | all deallocated (az2 05:52, az4 06:40, rest 07:06) |
| Mac | FB1 / FB2 evaluation, judging packets | |

Shutdown: `scripts/training/r15/night3_shutdown.sh` (stops runners, syncs every host, deallocates Azure, stops EC2 and
both teacher sessions).
