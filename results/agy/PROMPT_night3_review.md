# Review request: night-3 correction collection and FB1 evaluation (read-only)

You are reviewing an Android GUI-agent project (a 2B vision-language model, "Main", trained with LoRA). Be adversarial:
look for bugs, biased or wasteful decisions, and anything that would make the results misleading. Do not modify files.
Do not read `logs/`, any `*.env` file, `~/.config` or `~/.claude`.

## What to read
- `docs/preregistrations/round-15-verified-own-rollouts.md`: entries dated 2026-11-30 14:31 (FB1 design and decision
  rule), 18:08 (night-3 plan), 22:18, 22:41 and 23:10 (changes made during the night).
- `git diff 52fd347c HEAD` (the code changed tonight): `eval/pool/run_recovery.py` (`--skip_templates`),
  `scripts/training/r15/recovery_host.sh` (`DEFER_T`, `MODES_ODD`), `scripts/training/r15/night3_launch.sh`,
  `scripts/training/r15/colab_teacher.sh`, `scripts/training/r15/vm_teacher.sh`, `scripts/training/r15/vm_teacher_cell.py`.
- Context: `eval/pool/run_recovery.py` (how a correction job replays the source episode, then the teacher continues,
  then the exact checker or a later blind judge decides), `analysis/blind_packets.py`, `analysis/fdroid_judge.py`.

## Facts measured tonight
- FB1 vs Main (Mac, Metal, T = 0, paired): held-out 2: 13 vs 14 of 69 (only-FB1 8, only-Main 7); Catima/openScale:
  12 vs 14 of 30 (Main 3, FB1 5 undecided by the checker on one task type). Failures that ended with the agent's own
  "complete" or answer: Main 22, FB1 28. Per app on held-out 2: Forkful 2 -> 8, MedTimer 5 -> 1.
- 30 held-out F-Droid apps (120 tasks) for both models will be judged by Claude Haiku subagents from screenshots,
  shuffled together with random ids (blind_packets.py); judge calibration on checker-labelled episodes: precision 0.97,
  recall 0.91 (n = 63).
- Corrections tonight (606 attempts): injected detour 107/137 verified, real mistake 53/77, false "done" 60/276;
  113 new-app continuations await the blind judge.

## Questions
1. Do the two mid-night changes (deferring 7 templates with 0 verified corrections over >= 5 attempts; splitting the mode
   order across emulators) bias the collected data or the later training in a way that matters? Is the deferral rule
   sound given the sample sizes?
2. Any correctness bug in the changed code (shell quoting, sharding overlap, resume/skip logic, restart losing data,
   the tunnel/port setup for the second teacher)?
3. Is the FB1 comparison and its decision rule being applied soundly (paired design, undecided checker cases, the
   false-"done" criterion, blinding)? What would you change before reading the F-Droid result?
4. Given these numbers, what single next experiment would most likely improve generalization to unseen apps, without
   tuning to these held-out sets? Argue for or against "FB2 = FB1's data + all verified corrections".

## Output
Start with one line `VERDICT: OK | CONCERNS | BLOCKING`, then a findings table (severity, file:line or entry, finding,
suggested fix), then short answers to the four questions.
