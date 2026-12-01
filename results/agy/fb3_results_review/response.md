# Response to the FB3 results review (agy, Gemini 4 Hydrogen High, 2026-12-02)

Prompt: `results/agy/PROMPT_fb3_results_review_inline.md`. Review: `review.md`. Verdict: **decision correct** (FB3 rejected).

| # | Finding | Checked against the data | Action |
|---|---|---|---|
| 1 | Decision sets reused across rounds (adaptive overfitting) | Agreed; this is why the carve-out exists. It is now used once (FB3). | Draw a fresh carve-out before the next candidate; never tune on it. |
| 2 | Tasks cluster by app, so per-task McNemar is anti-conservative | Agreed (held-out 2: 4 apps; Catima: 2). Only strengthens the rejection. | Add an app-clustered bootstrap next to McNemar in the scorer. |
| 3 | A second temperature-0 run of the same tasks only resamples jitter | Misread: the pre-registered second run uses another seed, i.e. new task instances. Not triggered for FB3. | None. |
| 4 | Report judge "uncertain" counts on every judged set | Agreed (F-Droid: in `judge_fb3/verdicts_by_key.json`, not in the table). | Report them. |
| 5 | Judge can override a checker's `success=False` on judged sets | Path exists but never fires: no F-Droid or carve-out episode has `success=False` without EXACT FAIL (4 + 4 + 1, all scored as failures). | Make it explicit in the code anyway (cheap). |
| 6 | Judge sees answer text; Haiku wrote tasks, reviewed rows and judges | Answer text is needed to grade question tasks and does not reveal the model. The shared-Haiku point is fair (affects both models equally). | Spot-check a judged subset with a non-Haiku judge before the next decision. |
| 7 | "Out of steps" + solved + false done > n | Correct: the column counted every run that ended at the step limit, including a few judged solved there (held-out 2: Main 1). | Label it "ended at the step limit"; no change to the decision. |

**Next steps (review's ranking):** 1. per-step sub-goal checklist in the model's output; 2. train navigation from new
rows with the stop target masked; 3. longer chained tasks plus screen-diff grounding data; 4. offline critic filtering
(unlikely to help). **Do not:** another SFT mix, online RL on the remaining Colab units, an on-device verifier gate.

Our reading: the carve-out (15 vs 15, out of steps 40 vs 40) shows no navigation gain at all from 92 sibling apps,
so option 2 would most likely reproduce Main. Option 1 is the most specific lever, but only if false "done" is mostly
multi-part tasks stopped part-way; this is measured first on existing episodes (no paid compute) before any proposal.
