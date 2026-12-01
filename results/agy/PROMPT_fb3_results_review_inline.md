# Review request: FB3 result and the next step (read-only; answer from the material below)

You are an adversarial reviewer for an Android GUI-agent project: a 2B vision-language model ("Main", LoRA-trained from
the base model LFM3-VL-2B) that operates a phone from screenshots (actions: open_app, tap, type, scroll, wait, back,
home, status complete, answer). It must run on-device, so the model size is fixed. The owner's goal: generalize to
apps and tasks it has never seen, and **never benchmax** (no tuning to the test sets).

Do two things:
1. **Audit the FB3 evaluation** for errors that would make the decision or its reading wrong (scoring, pairing, judge,
   blinding, statistics, interpretation).
2. **Recommend the next step** that is most likely to improve real generalization to unseen apps, given everything
   already tried (listed below). Rank at most 4 options with expected effect, cost, main risk, and how each could turn
   into benchmaxing. Say plainly if you think a lever is unlikely to help.

## Evaluation protocol (fixed before training)
- Mac, llama.cpp Metal, Q8_0 GGUF, temperature 0, same flags for both models, paired by task instance.
- Sets: held-out 2 (69 tasks; 4 apps never trained on: MedTimer, Cavity, Forkful, a Kayak web flow; exact state
  checkers), Catima/openScale (30 tasks; exact checkers; undecided runs go to the judge), 30 held-out F-Droid apps (120
  tasks; blind judge), and a 20-app carve-out of the newest app batch (80 tasks; blind judge; reported separately; it is
  the only set no design choice has touched).
- Blind judge: Claude Haiku subagents with a fixed prompt; they see the goal, the last screens and the final screen,
  the answer text for question tasks, never the agent's own claims or which model ran. Calibrated on 63
  checker-labelled pool episodes (false "complete" over-represented): precision of "success" 0.97, recall 0.91; 1
  false "success" on a false-"done" episode. "uncertain" counts as not solved. Main's and the
  candidate's episodes are shuffled into one pool under random ids.
- Rule: the candidate replaces Main only if (a) more solved in total over the first three sets, (b) no set worse by
  more than 2, (c) summed false "done" not higher. False "done" = not solved and the episode ended with the agent's own
  "complete" or answer. Added before results: pooled McNemar; a pass with pooled p >= 0.2 is "inconclusive" and needs
  a second run; report out-of-steps runs; carve-out separately.

## FB3 design
Retrained from base with Main's recipe (LoRA r64/alpha128, lr 2e-4, 1,250 steps x 32, the same 92,229 base rows) plus
2,982 new rows repeated x5 (14 % of rows): 1,542 rows of earlier diverse data; demonstrations on 112 new F-Droid apps
(MAI-UI-8B teacher runs and Main's own successes, each kept only if two independent blind judges said success);
949 "correction" rows (a teacher takes over from Main's mistake and finishes). Stop targets (complete/answer) were held
at 14.1 % of new rows (FB1 16.0 %; FB2 18.6 % lost badly). Three Claude Haiku row reviews; flagged-row rate 1.7 % at
the end. Final train loss 0.31 (FB1 0.33). Median length of successful new-app demonstrations: about 5 steps.

## FB3 results on the three decision sets (paired)

| Set | Solved Main / FB3 | Only Main / only FB3 | False "done" Main / FB3 | Out of steps Main / FB3 |
|---|---|---|---|---|
| Held-out 2 (69) | 13 / 13 | 4 / 4 | 14 / 23 | 43 / 33 |
| Catima/openScale (30) | 12 / 12 | 2 / 2 | 8 / 9 | 10 / 9 |
| F-Droid 30 apps (120) | 29 / 35 | 5 / 11 | 22 / 41 | 71 / 45 |
| Total (219) | 54 / 60 | 11 / 17 (pooled McNemar p = 0.35) | 44 / 73 | 124 / 87 |

Paired outcome transitions (Main -> FB3) over the 219 tasks: unchanged 140 (out of steps 69, solved 43, false "done"
28); out of steps -> false "done" 38; out of steps -> solved 14; false "done" -> out of steps 13; solved -> false
"done" 7; solved -> out of steps 4; false "done" -> solved 3. Median steps: false "done" 10 (both models), solved
4.5 (Main) / 5 (FB3). Main's F-Droid count was 28 when the same episodes were judged in an earlier round, 29 now.

## Carve-out (20 unseen apps, 80 tasks)
Same judge pool protocol (159 episodes judged; 1 FB3 episode failed the exact check: it downloaded an APK).
The 20 apps come from the same batch as the 92 apps whose demonstrations FB3 trained on (chosen by md5 of the package).

| | Main | FB3 |
|---|---|---|
| Solved | 15 | 15 (only Main 3 / only FB3 3, p = 1.0) |
| False "done" | 25 | 25 |
| Out of steps | 40 | 40 |
| Judge "uncertain" | 5 | 8 |

Transitions: unchanged 61 (out of steps 32, false "done" 17, solved 12); out of steps -> false "done" 7; false "done"
-> out of steps 6; false "done" -> solved 2; solved -> out of steps 2; out of steps -> solved 1; solved -> false "done" 1.

## Scoring code (analysis/fb1_score.py, core)
```python
def solved(e, m, judged_set):
    key = e["id"] + "__" + m
    if str(e.get("check_info", "")).startswith("EXACT FAIL"):
        return False, "exact_fail"          # app side effect broke the pool state -> not solved
    if e.get("success") is True:
        return True, "checker"
    if e.get("success") is False and not judged_set:
        return False, "checker"
    if key in V:
        return V[key] == "success", "judge"
    return None, "missing"

def false_done(e, s):
    return (not s) and str(e.get("ended_by", "")).startswith(("status:complete", "answer"))

def mcnemar(b, c):   # exact two-sided
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)
# sets: held-out 2 and Catima use the checker (judged_set False; Catima's None -> judge), F-Droid uses the judge.
# paired keys: (template, instance) present in both runs; missing verdicts are listed, not counted (none this time).
```

## Already tried (do not re-propose without saying what would be different)
| Attempt | Result |
|---|---|
| More/other SFT mixes (rounds 5-11: MultiSource, FilledIntents, FullMix, ContinuedSFT, Counterfactual history rows) | Offline gains, online within noise; more training stops more often, right and wrong (ContinuedSFT false "done" 25 -> 37 of 116) |
| Inference-time patches: runtime feedback, forced intent, loop guards | No gain |
| DPO on own mistakes / on stop mistakes (pairs filtered by a calibrated judge) | Collapsed action types or moved nothing |
| "Is the task done?" self-check rows asked before accepting complete (round 12) | Offline gate failed (check said "no" on 74.5 % of unfinished screens; model + check still stopped on 19.5 %) |
| RL on own-history episodes (round 14, 400 episodes) and GRPO-style RL on 137 mixed-outcome groups of pool-app attempts (KL to Main) | Barely moved, or worse on held-out apps (6/69 vs 11) |
| Night 2 (6 LoRA fine-tunes on teacher demos / own successes) | All at or below Main on held-out 2; training on successes increased false "done" (27 vs 14) |
| FB1 (from base + 9 % diverse rows) | Solved 58 vs 53, false "done" 60 vs 46 -> rejected |
| FB2 (FB1 + 4x correction rows; corrections end with the teacher's "complete") | Held-out 2 10 vs 13, false "done" 26 -> rejected |
| FB3 | Above |

## Environment and budget
- 283 F-Droid apps with 1,132 generated tasks (Claude Haiku wrote tasks from first-screen screenshots), 8 stock pool
  apps with exact checkers, 3 launcher profiles, several device sizes/fonts/dark mode. Teacher: MAI-UI-8B (32 % on the
  new apps vs Main 19 %). Compute: Colab L4/A100 (~50 units left), spot Azure/AWS emulator hosts, one Mac. Judging at
  scale is Claude Haiku subagents (no API credit for automated judge calls).
- Ideas found in recent literature (not endorsed, for you to weigh): explicit task-state tracking with sub-goal
  checklists (arXiv 2607.00502); training the agent to collect evidence screenshots before "done", with RL against a
  judge (SmartSnap, arXiv 2512.22322); reward models from controlled trajectory corruption (UI-Genie, 2505.21496);
  verifier-gated completion (VLAA-GUI, 2604.21375).

## Answer format
1. One line: `VERDICT: decision correct | decision wrong | cannot tell` and one sentence why.
2. Findings table for the audit: | # | issue | severity (high/med/low) | evidence from the material | fix |.
3. Your reading of the transition table (what FB3 learned), in at most 5 bullets.
4. Ranked next steps (at most 4): | rank | lever | why it should transfer to unseen apps | cost | main risk | benchmax risk |.
5. What you would NOT do next, in at most 3 bullets.
Be concrete; do not restate the material.
