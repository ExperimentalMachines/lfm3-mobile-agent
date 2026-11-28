You are an adversarial reviewer. Cross-check the IMPLEMENTATION and the PROCESS of "round 15" of a project that trains a
2B on-device Android GUI agent (LFM3-VL-2B, "Main"). Be critical: the owner is spending real compute and wants every
defect and gap found NOW, before more is spent. Read-only: do not modify any file. Do not read logs/, results/**/rollouts/,
any *.env, ~/.ssh, ~/.config or ~/.claude.

What round 15 does (details and every dated decision: docs/preregistrations/round-15-verified-own-rollouts.md):
1. A practice pool of 51 task templates on read-only Android emulators (eval/pool/): tasks.py (setup, goal, exact-change
   checker: state() snapshot after setup must equal the final state except the task's declared change; SPEC, full_check,
   settle_check), validate.py (each checker must reject the untouched start, accept a scripted solution, reject listed
   near-misses), device.py (adb helpers, reset = relaunch from a snapshot), pool_env.py (action execution).
2. Collection: run_pool.py (Main attempts, temps 0 and 0.7), run_teacher.py (MAI-UI-8B teacher on instances Main never
   solved; actions converted to Main's action space), run_recovery.py (NEW, not yet run: replay a failed attempt up to its
   first mistake, or inject a mistake, then the teacher continues; for round 2).
3. Rows: data/round15_rows.py builds supervised rows from checker-verified successes (filters: endings, typed text,
   no-op/loop/detour removal, strict "fork" rows where a failed and a successful attempt share a prefix), plus review
   exclusions and rewritten intents. Independent reviews of sampled rows: analysis/round15_row_review.py, outputs under
   results/round15/review/ (review_*.json). Final round-1 set: data/round15/rows_final_r1/manifest.json (801 rows).
4. Training: train/sft_vlm.py (LoRA continued from Main; new rows x3 + equal replay of Main's original data, lr 1e-4),
   Colab orchestration scripts/training/r15/ (colab_run.sh, vm_wait.py, vm_train.sh, colab_guard_sync.sh,
   train_supervisor.sh, vm_post.sh). Prompt/action format: train/agent_format.py.
5. Evaluation: gate A (scripts/training/r15/gate_a.sh, analysis/round15_gate_a.py: held-out templates and apps, Main vs
   candidate), gate B (scripts/training/r15/vm_eval_ac.sh, AndroidControl), AndroidWorld held-out seeds, AndroidLab and
   ScreenSpot-v2 (eval/screenspot/score_screenspot.py; AndroidLab harness in progress). Fairness rules: docs/evaluation.md.

Already found (do not re-report; look for OTHER problems): recovery data almost absent in round 1 (2/801 rows); one
device profile (Pixel 6, Android 13, English); 10 of 36 training templates have no rows; run_teacher.py did not reset the
emulator between attempts (now fixed); pool_env.py scroll hardcoded 1080x2400 (now fixed); contact phone/email label
changes are not in state().

Answer:
1. Correctness bugs (file:line, what breaks, concrete fix) in checkers, collection, replay, row building, training mix,
   checkpoint/resume, evaluation scripts. Check especially: can a checker pass a wrong end state or fail a right one;
   can rows contain a target the model could not have known from its inputs; does the row builder's history match what
   the model sees at inference; train/held-out leakage; does run_recovery.py reproduce the source attempt's state.
2. Data gaps that will cap the gain (beyond the known list), ranked by expected impact.
3. Evaluation fairness or leakage problems; anything that would make a reported gain not real.
4. Is the round-2 plan in the preregistration (recovery real + injected, screen sizes, new task types, review as a
   fixed step) the best use of ~2 Colab GPUs (L4/A100) and ~17 emulators? What would you add, drop or reorder?
5. Process risks: silent failures, wasted compute.
Output: first line "VERDICT: <one sentence>"; then a findings table (severity high/medium/low | file:line | issue |
fix); then "TOP 5 ACTIONS" ranked by expected gain per unit of compute. Verify each claim against the code; say
"unverified" where you could not.
