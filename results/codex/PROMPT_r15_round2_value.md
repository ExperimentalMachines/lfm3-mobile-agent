Independent assessment, read-only. Do not modify files. Do not read logs/, any *.env, ~/.config, ~/.claude, ~/.ssh,
or results/round15/rollouts/ (large raw data).

Context: a 2B on-device Android GUI agent ("Main", LFM3-VL-2B) scores ~16/116 on AndroidWorld (seed 30) and 54/348 on
3 held-out seeds; comparable 2B agents (Qwen-based GUI-Owl-1.5-2B, MAI-UI-2B) score 23-32/116 in the same harness.
Round 15 trains it on its own checker-verified attempts in a practice pool of emulator tasks, plus teacher
(MAI-UI-8B) demonstrations. Plan, data and every decision: docs/preregistrations/round-15-verified-own-rollouts.md.
Code: eval/pool/ (tasks + exact checkers, runners incl. run_recovery.py), data/round15_rows.py (row builder),
train/sft_vlm.py, docs/evaluation.md, docs/results.md (earlier rounds and what failed), docs/rounds.md.

Measured facts (main_q8_v2, train split, 144 instances x 4 attempts):
- greedy (temperature 0) solves 56/144 instances; at least one of 4 attempts (1 greedy + 3 at T=0.7) solves 78/144.
- of 388 failed attempts: 220 ended with the agent saying done / answering while the checker says not done or wrong
  ("false done"); 168 hit the step limit (lost or looping).
- round-1 training data (801 rows): 621 own successes, 97 teacher, 83 fork rows (failed vs successful attempt split
  point; 45 of them at a step where the failed attempt said done), 2 recovery-like rows. Round-1 training is finishing;
  its gate-A result (held-out templates/apps) is not known yet.

Round-2 plan (preregistration entries of 2026-11-29 20:34 and 21:23 Asia/Manila): ~2,000-2,500 reviewed rows:
more own successes on new instances (~40%), recovery rows (teacher continues after a replayed real mistake or an
injected wrong action: open another app / scroll / back / home) (~25%), 15-20 new task types on the same 9 apps
(~15%), teacher demos (~8%), forks (~5%); device profiles (small screen, larger display size, large font) for >= 1/3
of new attempts; mix new x2 + equal replay; LoRA continued from Main.

Questions (be objective and quantitative where you can; say what evidence would change your view):
1. Will each round-2 component materially improve (a) the held-out pool templates/apps, (b) AndroidWorld / AndroidLab?
   Give an expected direction and rough size per component, with your reasoning and the main risk.
2. Given the failure breakdown above, is the plan aimed at the biggest failure mode? If not, what data would target it,
   and can it be produced with the existing code (cite files/functions)?
3. What would you add, drop or reorder to maximise the gain per unit of compute (2 Colab GPUs, ~17 emulators,
   1 teacher server with 4 slots), and what result from round 1's gate A should change the plan?
Output: first line "VERDICT: <one sentence>", then a table per component (component | pool effect | AndroidWorld
effect | confidence | main risk), then numbered answers to 2 and 3. Under 700 words.
