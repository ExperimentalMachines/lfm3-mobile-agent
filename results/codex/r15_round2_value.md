VERDICT: The original round-2 mix should improve pool performance modestly, but meaningful benchmark transfer is uncertain; prioritising verified premature-done continuations offers the strongest case for better compute efficiency.

Estimates below are **judgment ranges in percentage points**, relative to an otherwise matched mix; they are neither measured nor additive. Pool cells show **held-out templates / held-out apps**. AndroidLab should have similarly uncertain transfer, with larger gains plausible on shared stock apps.

| Component | Pool effect | AndroidWorld effect | Confidence | Main risk |
|---|---|---|---|---|
| More own successes (~40%) | +2–6 / 0–2 | 0–2 | Medium-low | Repeats easy skills; reinforces successful-path bias |
| Real-mistake recovery | +2–6 / 0–3 | 0–3 | Medium-low | Divergence from a success is not necessarily a mistake |
| Injected recovery | 0–3 / 0–2 | −1–1 | Low | Home/back/app switches poorly represent actual failures |
| 15–20 new types, same apps | +2–5 / 0–2 | 0–2 | Medium-low | App familiarity masquerades as generalisation |
| Teacher demonstrations (~8%) | +1–4 / 0–2 | 0–2 | Low | Teacher strategies may require detail Main cannot perceive |
| Main-vs-Main forks (~5%) | +1–3 / 0–1 | 0–1 | Medium-low | Sparse coverage; usually prevents rather than repairs mistakes |
| Device profiles, ≥⅓ attempts | 0–2 / 0–2 | −1–1 | Low | Default-profile evaluation misses robustness gains |
| New ×2 + equal replay | Protective; little independent gain | Roughly neutral; protects against regression | Medium | Duplicate exposure adds no state diversity |
| LoRA from Main | Sensible continuation baseline | No independent gain established | Medium-low | Combined recipe prevents attribution |
| **Premature-done continuations** (later amendment) | +3–8 / 0–3 | 0–3 | Medium-low | May teach “continue” without improving completion |

**2. The original allocation underweights the largest observed pool failure.** False done accounts for **56.7% of failures**, versus 43.3% exhausting steps. Only 45/801 round-1 rows directly replace a premature status stop, approximately **5.6%**. However, terminal failure categories are not root causes: wrong answers, incomplete subtasks, unnoticed side effects and earlier navigation mistakes need separate counts. AndroidWorld previously had more exhaustion failures, so pool proportions should not determine the entire mix.

Target the **actual false-done screen plus Main’s actual history**, labelled with a verified corrective action, followed by a successful continuation and correct ending. Include matched genuinely finished states to avoid merely suppressing stopping.

This is already supported by [`run_recovery.py`](/Users/alpha/lfm3-android/eval/pool/run_recovery.py:147): `done_jobs()` selects failed terminal attempts; `run_job()` replays preceding actions, verifies screen agreement and obtains a checked teacher continuation. Unlike forks, it needs no successful Main sibling. [`round15_rows.py`](/Users/alpha/lfm3-android/data/round15_rows.py:289) builds post-replay recovery targets; `tasks.full_check()` guards recorded side effects.

Two limitations deserve review: thumbnail agreement cannot prove hidden-state equivalence; `_typed_ok()` checks **all** steps, potentially rejecting useful corrections because the replayed mistake typed unrelated text. Cross-app tasks also legitimately type information absent from the goal.

**3. Reorder around verified corrective yield, then breadth.**

- Give the teacher’s four slots primarily premature-done continuations, then real loop escapes and never-solved instances. Reduce injected recovery and redundant easy successes first. Target **35–45% corrective rows**, explicitly counting first corrective decisions separately from continuation length.
- Use emulators for diverse fresh instances and paired evaluation; schedule by accepted corrective decisions per teacher-minute. The four-attempt union rises **38.9%→54.2%**, demonstrating recoverable variability, not guaranteed training gain.
- Prioritise deep lists, exact text replacement and multi-part completion across additional nonbenchmark apps. Keep profile variation inexpensive.
- Reserve one GPU for training and one for collection. If affordable, compare the original mix with a correction-heavy mix before another broad recipe change.
- Gate A **fails +10 points**: stop scale-up and diagnose filtering, learning and task coverage. Templates improve but apps do not: redirect toward app diversity. Success rises without fewer false stops: increase targeted corrections and matched endings. Broad gains with fewer false stops justify scaling.
- The **21:34 amendment already adopts much of this correction**. Paired template-clustered improvements on unseen apps, followed by benchmark gains outside shared stock apps, would materially increase my confidence.