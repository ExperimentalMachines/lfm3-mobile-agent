VERDICT: The round-2 plan misallocates compute by scaling forward demonstrations and device profiles while allocating only ~5% of data to fork rows, severely neglecting the primary failure mode: false-done terminations (56.7% of failures).

| Component | Pool Effect | AndroidWorld Effect | Confidence | Main Risk |
|---|---|---|---|---|
| Own verified successes (~40%) | Large (+15–20% train templates; +5–10% held-out) | Small (+0 to +2 tasks) | High | Memorizes task flows; reinforces premature stopping bias without teaching when *not* to stop. |
| Recovery rows (teacher after mistakes) (~25%) | Moderate (+5–8% task completion) | Small (+1 to +2 tasks) | Moderate | Teacher action/intent distribution shift; injected errors (random apps/scrolls) do not match real policy failure modes. |
| New task types on 9 apps (~15%) | Large (+10–15% held-out templates) | Moderate (+2 to +4 tasks on 5 shared apps) | High | Checker leniency/bugs (audit v1 found 4/27 false positives); zero transfer to third-party apps. |
| Teacher demos on unsolved (~8%) | Moderate (+5% on hard instances) | Neutral (+0 to +1 tasks) | Moderate | Tiny volume (150–200 rows); teacher execution artifacts (drawer swipes, multi-touch). |
| Main-vs-Main forks (~5%) | Small overall (+2–4%), high per-row value | Small (+1 to +2 tasks) | High | Severely underpowered volume (~100–150 rows) despite directly correcting false stops. |
| Device profiles (≥1/3 attempts) | Neutral (Gate A tests default profile) | Neutral (+0 tasks; AW uses default Pixel 6) | High | Wastes emulator throughput; breaks thumbnail diffing (`mean diff <= 3.0–5.0`). |

### 2. Alignment with the Main Failure Mode

**No.** The failure breakdown shows 220/388 (56.7%) failed attempts were false done, while 168/388 (43.3%) were step-limit loops. Round 2 targets ~73% of rows at forward completions and ~25% at loop recovery, but only ~5% at forks. Prior rounds (5, 8, 11) proved that adding successful trajectories increases stopping frequency without improving discrimination, exacerbating false completions.

**Targeting False Done with Existing Code:**
The agent needs contrastive supervision at boundary states where it predicts `complete` on an unfinished screen:
1. **False-Done Fork Rows (`data/round15_rows.py` lines 257–287):** Filter forks specifically for failed attempts where `f["ended_by"] in ("status:complete", "answer")`. The context is the agent's premature termination state, and the target is the sibling's continuation action. 
2. **False-Done Teacher Continuation (`eval/pool/run_recovery.py` lines 107–141):** In `real_jobs()`, line 129 (`if best is None or best + 1 >= len(f["steps"]): continue`) explicitly discards failed attempts whose only error was stopping at the final step. Removing this restriction allows `run_job()` (lines 220–256) to have MAI-UI continue from the exact screen where Main falsely terminated, generating verified recovery paths directly from false-done states.

### 3. Compute Optimization & Gate-A Triggers

**Add, Drop, and Reorder:**
- **Drop Device Profiles:** Gate A and AndroidWorld evaluate on standard Pixel 6 profiles. Emulators should focus purely on instance throughput without DPI/font variants.
- **Drop Injected Mistakes (`eval/pool/run_recovery.py` lines 144–170):** Synthetic wrong actions (e.g. random app opens) do not mirror the model's actual failure distribution.
- **Reorder & Prioritize:**
  1. *Run Teacher on Unsolved Instances First (`eval/pool/run_teacher.py`):* Solving the 66 unsolved instances unlocks fork mining and recovery pairing for all failed Main attempts on those instances.
  2. *Scale False-Done Forks & Continuations to ≥25% of the Mix:* Shift ~400–500 rows from regular own-successes to false-done corrections.
  3. *New Task Types (~15%):* Keep; expands verb coverage on the 5 shared stock apps.

**Gate-A Decision Triggers:**
- **If false `complete` rate increases or stays flat:** Immediately halt scaling forward successes. Pivot round 2 to ≥35% false-done fork and recovery rows, and raise replay to 60%.
- **If held-out templates on the 9 apps gain ≥10 points but held-out apps (Catima, openScale) gain 0:** The model is memorizing app layouts rather than general Android navigation. Redirect emulator capacity from generating 800+ instances on the 9 apps to subagent creation of tasks on 10+ novel F-Droid apps.
- **If Gate A fails (<+10 points overall):** Do not train round 2 on 2,500 rows. Diagnose LoRA capacity and over-filtering in `data/round15_rows.py` (e.g., whether `useful()` line 102 drops valid exploratory steps).
