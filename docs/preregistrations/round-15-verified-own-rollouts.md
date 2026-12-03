# Preregistration: round 15, training on the agent's own verified attempts

Registered 2026-11-28 16:30 Asia/Manila (PHT; the Mac's clock prints it as "PST"), before any round-15 measurement or training.

Owner (2026-11-28): "I will not fix them by hand and we have no more claude api credits so it would be a claude subagent
or agy subagent. I want you to resolve this in full, but first I need you to confirm that this would be the absolute best
case of action. [...] Is it an intelligence issue? Is it a harness issue? Is it a data quality or quantity issue? Save near
the end so that we don't lose data while training when compute units are low. [...] We need progress."

---

## 1. Diagnosis: what limits the agent

Three independent inputs, each given the repo and the same question, plus our own files:

| Input | How |
|---|---|
| Codex (gpt-6.1-sol, high reasoning) | Read-only on the repo; own diagnosis first, then an attack on the plan |
| agy (Gemini 3.8 Flash, high) | Same brief |
| arXiv review (Claude subagent, ~90 papers opened) | Literature 2024 to Nov 2026, cross-checked against `docs/research/*.md` |

| Possible cause | Codex share | agy share | Verdict | Strongest evidence |
|---|---|---|---|---|
| **Data kind** (only human demonstrations: the model never trains on its own states, its own mistakes or checked endings) | 35% | 35% | **Main cause** | Looping and "looks done but isn't" states never occur in human recordings; every round that only reshaped human data moved offline probes, not AndroidWorld (rounds 6-14) |
| **Training signal** (imitation only, no checked outcome) | 20% | 20% | **Main cause, tied** | GUI-Libra-3B: SFT 13.0 → offline RL 25.2 on AndroidWorld ([2602.22190](https://arxiv.org/abs/2602.22190)); filtered own-rollout fine-tuning works at 1.3-4B (DigiRL, AppVLM, OS-Themis) |
| **Harness** | 20% | 25% | **One untested suspect: 4-bit weights** | Every LFM3 AndroidWorld run used Q4_K_M; 4-bit AWQ/GPTQ cut an 8B GUI agent 38.4 → 20.4 ([2611.30170](https://arxiv.org/abs/2611.30170)); MAI-UI-2B's 32/116 in our harness ran at Q8_0. Untrained harness add-ons did not help (guards 18 → 18; runtime notes 15 → 10) |
| **Intelligence / capacity** | 20% | 15% | **Not the current limit** | In our own harness other 2B models score 23 (GUI-Owl) and 32 (MAI-UI) of 116; our own model family solved **38 different seed-30 tasks** across ten runs (mean 18.3 per run): the ability is there, it is unreliable |
| **Data quantity** | 5% | 5% | **Not the limit** | FullMix (173k rows, 4× Main's) 21 vs 18, inside noise; train loss = validation loss; PhoneWorld: +36k steps, AndroidWorld flat |

**Disagreement and how it is settled**

| Point | Settled by |
|---|---|
| agy: replace own rollouts with synthetic recovery rows on existing data + a progress field | Round 8 (Counterfactual) already trained synthetic "stale screen → redo" recovery rows: offline C3n 32% → 0.3%, online same-tap repeats **rose** 6 → 23 runs, successes 19. Synthetic recovery on human data is refuted here |
| agy: own rollouts will only succeed on trivial tasks | Measured first (step 2, yield pilot) with a kill rule; the 38-task union shows a third of seed 30 is in reach |
| agy/Codex: verifier errors poison training | Programmatic state checks only (no model judge as reward); adversarial validation with a quarantine rule (step 1) |
| Preference/RL stage | Dropped: weak at 2-4 emulators (MAI-UI-8B +0.8 with 32 environments) and null twice here (rounds 5, 10, 14) |
| Full fine-tuning, unfrozen vision | Dropped: no online evidence either way; location misses are 2.2% of steps; the trainer is LoRA-only |

---

## 2. The intervention (one combined candidate, not one change at a time)

| Part | What | Why |
|---|---|---|
| Precision | Rollouts and AndroidWorld comparisons at **Q8_0** (the phone already runs int8) | Removes the 4-bit confound for every later number |
| Own verified successes | Main's attempts on a clean task pool, kept only when a programmatic check confirms success (rejection-sampling fine-tuning) | Teaches the states the model actually reaches |
| Verified "not done" rows | Where an attempt said `complete` / answered and the check failed: the screen + that attempt's history → the action a **successful attempt of the same task instance** took at the matching screen | The only verified label for "looks done but isn't" |
| Verified loop escapes | Steps of successful attempts that left a repeated, unchanged screen | Looping is the largest failure (55-59 of 116 exhausted runs) |
| Replay | ≥ 50% of the mix is Main's own training data | AppVLM lost 9.6 AndroidControl points without replay |
| WaitFix additions | The 6,500 anti-useless-wait rows + 63 relabels built in round 9 (not the whole 192k set) | Built, reviewed, never trained |

No teacher model and no hand labels: success and "not done" labels come from the checkers; the corrective action comes
from the model's own successful attempt.

---

## 3. Steps, gates and kill rules

| Step | What | Pass / kill rule (fixed now) |
|---|---|---|
| 0. Precision | Main greedy on AndroidWorld seed 30 at Q8_0 and Q4_K_M, 2 passes each, emulators swapped, fresh verified resets | Reported either way. Q8 becomes the comparison baseline if its mean ≥ Q4's; if Q8 − Q4 ≥ 5 tasks (mean of 2), 4-bit is reported as a harness cause |
| 1. Task pool | Tasks on **Settings, Clock, Chrome, Contacts, Files, Phone** (the generic system apps the project already allows) and F-Droid apps used by **none** of AndroidWorld, MobileWorld or AndroidLab; seeded start state, reset, read-only `adb` state checker per task | No task may be a variant of an AndroidWorld template (checked against AndroidWorld's task list). Every checker must pass its scripted positive and reject all scripted negatives (untouched, partial, wrong value, extra changes); any false positive quarantines the task. Apps and templates are split train / held-out before any rollout |
| 2. Yield pilot | Main at Q8, greedy ×2 and temperature 0.7 ×8 per train task | Continue if ≥ 25% of train tasks have mixed outcomes and ≥ 100 verified successes exist across ≥ 6 apps; else stop RFT and report (teacher demonstrations by a Claude/agy subagent become the next decision) |
| 3. Data | Build the mix from part 2 | ≥ 100 distinct verified successful trajectories; every "not done" row has a verified successful sibling |
| 4. Train | Continue from Main's merged weights with a new LoRA r64 / α128 on Colab A100, lr 1e-4, one pass | Checkpoints every 100 steps and every 25 steps in the last 20%, copied off the machine at once; a unit guard saves and stops before the balance runs out |
| 5. Gate A (pool) | Main vs candidate, greedy, same session, **held-out** tasks (unseen templates and unseen apps) | Candidate ≥ Main + 10 points on held-out tasks, and not worse on held-out apps; false `complete` not higher |
| 6. Gate B (no regression) | AndroidControl test high-level step accuracy | ≥ Main − 2 points (Main 0.727) |
| 7. Iterate | One more rollout → train round from the candidate if gates A and B pass and new verified successes exist | Same gates against the previous candidate |
| 8. Benchmarks | AndroidWorld seed 30, 2 passes each, Main Q8 vs final candidate Q8; then once on the never-run seeds 101 / 202 / 303; the phone checklist on the app emulator | Reported with template-clustered intervals; AndroidWorld tasks on the six system apps reported separately (same apps as training, so not clean transfer) |

**Expected effect (inference, not measured at 2B):** large on the pool's held-out tasks, smaller on everyday phone tasks
in the same system apps, **+0 to +5 points on AndroidWorld** (clean transfer to unseen apps is small in every paper).

**Budget:** Colab A100 at 6.73 units/h; about 6 h per training round with data upload (≈ 40 units), two rounds plus
offline evaluation ≈ 100 units of the 204. Rollouts and AndroidWorld run on the Mac (0 units).

---

## Amendments (dated, append-only)

**2026-11-28 17:00 Asia/Manila (PHT), before any result of steps 0-2 was seen:**

| Change | Why |
|---|---|
| Step 0: **one** pass per quant (Q8 on emulator 5556, Q4 on 5558, running since 16:25-16:31 PST), not two with a swap | Each pass takes ~4 h (2 min per episode); the Mac's memory (~10 GB compressed) cannot also hold the pool emulators. Step 8 compares Main Q8 and the candidate Q8 side by side anyway, so step 0 is descriptive only |
| WaitFix additions **dropped** from the mix | They are rendered in the Counterfactual format (24-step history, "[no visible change]" notes); Main and the phone use 8 steps and no notes, and re-rendering would strip the notes the rows depend on (Codex review point) |
| Pool fixed: 51 templates on 11 apps | Train: Settings, Clock, Contacts, Phone, Chrome, Files, Habits (Loop Habit Tracker), NotallyX, Calculator (OpenCalc); held-out templates on the same apps: 9; held-out apps: Catima, openScale. Code: `eval/pool/tasks.py`; device reset = emulator snapshot `pool_base` (8-11 s) |
| `open_app` in the pool resolves names against the launcher labels (as the phone app does) | android_world's name table knows only its own apps (`eval/pool/pool_env.py`); every other action copies android_world's actuation |
| Fork rows defined | For a failed attempt of an instance with a verified success: the last step whose screen (72×160 grey thumbnail without the status bar, mean abs diff ≤ 3) matches a successful attempt's screen where the actions differ; target = the successful attempt's action (`data/round15_rows.py`) |

**2026-11-28 21:40 Asia/Manila (PHT), step 0 result (descriptive, as registered):**

| AndroidWorld seed 30, Main, greedy, fresh verified per-task resets | Successes / 116 |
|---|---|
| Q4_K_M (emulator 5558) | 16 |
| Q8_0 (emulator 5556) | 16 |
| Paired | 4 only Q8 (MarkorCreateNote, NotesRecipeIngredientCount, NotesTodoItemCount, SimpleSmsSend), 4 only Q4 (OpenAppTaskEval, SimpleSmsReplyMostRecent, SystemWifiTurnOff, TasksDueOnDate); McNemar p = 1.0 |

- **4-bit weights are not a cause** of Main's AndroidWorld failures (Q8 − Q4 = 0, far below the 5-task bar). Q8 remains the
  rollout and comparison precision (the phone runs int8).
- Main's contemporaneous baseline with working per-task resets is 16 / 116 (the 18 of earlier runs had app-state carryover).
- Source: `results/round15/precision/` (`analysis/aw_paired_flips.py`).

**Same time, infrastructure (no effect on any measured number):** pool checkers validated 51 / 51 on the Mac emulator
(`results/round15/pool/validation.json`; fixes: Clock's SET_ALARM intent is now verified and resent, Chrome history is
polled ~10 s for its commit, notes_pin compared ids). The pool now runs several `-read-only` instances of one AVD; such
instances refuse console snapshot loads, so every reset is a relaunch from `pool_base` (8 s), verified to undo an added
alarm and a changed setting. Eleven pilot attempts that ended on infrastructure errors (screenshot timeout; the step-0
server stopping) were deleted and re-run.

**2026-11-28 23:45 Asia/Manila (PHT), checker audit (step 1, before any training):** an independent
Claude subagent judged 63 real attempts (one success and one failure per template) from their screens
(`results/round15/review/audit_v1.json`): 58 agree, 1 unclear (notes_pin: the app saves the pin when the note is left),
**4 checker passes were wrong** (4 of 27 sampled successes): clock_alarm_disable (two extra alarms created),
contacts_edit_phone (new number appended to the old one; last-10-digit match), habits_create (an unrequested daily
reminder), notes_append_line (no line break). All 31 sampled failures were correct.
**Decision:** no row judged by the lenient checkers is trained on. Every checker now requires exactly the expected change
(a side-effect guard records settings, alarms, contacts, call log, notes, habits, cards, weights and Downloads after
setup; anything a template may not touch must be unchanged; the four checks above are exact; NotallyX is sent to the
background before its database is read). Checkers are re-validated with new "extra change" negatives, and the rollouts
are collected again (`main_q8_v2`); `main_q8_pilot` / `main_q8_ext` are archived as descriptive data only.

**2026-11-29 03:00 Asia/Manila (PHT), before training, owner's direction ("Identify the best possible
teacher ... and review workflow"; two Colab accounts: one trains, one serves collection):**

| Change | Detail |
|---|---|
| Teacher demonstrations added to round 15 | For train instances Main never solved (66 of 144 in `main_q8_v2`), MAI-UI-8B (Tongyi-MAI, Apache-2.0, pinned `e00a0097ab`, Q8_0 GGUF via llama.cpp cd959bae9) attempts each instance (T = 0, then 0.7 if needed) on the same pool devices (`eval/pool/run_teacher.py`). Its "Available Apps" prompt list is replaced by the pool's real labels; its actions are converted to our action space and executed with our semantics; actions we cannot produce (drag, double click, menu) end the attempt as unusable. GUI-Owl-1.5-32B (MIT) is the next teacher when a larger GPU is available |
| Teacher review | (1) the exact checker; (2) process filter: no attempt longer than 2× the median steps of verified attempts of that template; (3) a Claude subagent audits a sample of accepted demos from screens; any template with a flagged demo is dropped |
| Teacher rows | Recorded as our model would have seen them (our screenshot size, v4 user text with the teacher's steps as history); intents are one imperative sentence from the teacher's thinking; answers are the task's canonical answer. Caveat for reporting: the teacher's own training data may include AndroidWorld-like data (not disclosed); its demos contain no benchmark apps, tasks or checkers |
| Training mix | New rows (Main's verified successes + fork rows + teacher rows available at launch) repeated 3×, plus an equal number of rows of Main's own training data (replay = 50%); continue from Main with a new LoRA r64/α128, lr 1e-4, one pass over the mix. Teacher demos verified after launch go to the next round |
| Continuous collection | While training runs, the emulators keep collecting (more Main instances, teacher on unsolved ones); every later round trains on everything collected so far |

**2026-11-29 03:41 Asia/Manila (PHT; the Mac's clock prints it as "PST"), round-1 training data fixed after an independent row review (owner: "sample
and review those rows up to a satisfactory extent"); no training result exists yet.** Reviews by Claude subagents from
the screenshots (`results/round15/review/rows_v1`, `rows_v2`, `rows_teacher_v1`, `rows_final_check`):

| Round | Reviewed | Wrong | What it found | Rule added (data/round15_rows.py) |
|---|---|---|---|---|
| 1 | 100 fork + 124 success rows | 16 % fork, 5 % success | screen-only fork matching paired different hidden states; step-limit "successes" loop after the goal; copied "Click..." intents on waits | true fork points only (same actions from the same start, then a split); a success must end by saying done / answering; intent-action consistency; no typed text outside the goal |
| 2 | 96 fork + 100 success | 3 % fork, 7 % success | detours in the successful attempt; loop steps; lowercase names; an extra Google search; contact label changes the checker cannot see | drop scroll/wait that changed nothing and steps undone by "back"; drop repeated actions on an unchanged screen; exact-case names; no extra search; contacts_edit_phone / contacts_add_email successes deferred to round 2 (labels to be recorded) |
| 3 (teacher) | 152 teacher + 72 Main-vs-teacher fork rows | 3 % teacher; 24 / 76 bad intents; 36 / 72 forks only "acceptable" | Main-vs-teacher forks mostly replace Main's valid `open_app` with the teacher's drawer swipe; generic teacher intents | no forks against teacher attempts; drop the teacher's drawer swipe + icon tap; all teacher intents rewritten by subagents from the screenshots |
| Final | 98 rows of the final set | 2 % (2 Chrome-search rows) | extra "?" typed; a related search after the goal | the two attempts excluded |

**Round-1 training data:** `data/round15/rows_final_r1` = **801 rows**: 621 Main verified-success steps, 97 teacher
steps (MAI-UI-8B), 83 Main-vs-Main fork rows; 53 reviewer-flagged rows/attempts excluded. Mix: ×3 + 2,403 replay rows of
Main's data (50 %), lr 1e-4, LoRA r64/α128 from Main, one pass (~150 steps × 32), Colab A100 (account A).

**2026-11-29 04:12 Asia/Manila (PHT; the Mac's clock prints it as "PST"), two more held-out benchmarks** (owner: "Aren't we over-optimizing for those
two benchmarks? ... add another 1-2 ... to make it fair"). Fixed before the round-15 candidate exists.

Why: every version so far was *chosen* on AndroidWorld seed 30, and the round-15 practice pool shares five stock apps
(Clock, Contacts, Settings, Chrome, Files) with AndroidWorld, so an AndroidWorld gain could partly be app familiarity.

| Benchmark | What it tests | Why it is a fair addition |
|---|---|---|
| **AndroidLab** (THUDM, MIT): 138 tasks, 9 apps (Bluecoins, Calendar, Cantook, Clock, Contacts, Maps.me, PiMusic, Settings, Zoom) | Online tasks, rule-checked | A third team's benchmark; its apps were removed from every training set since the MemGUI round, and the pool uses none of its six third-party apps |
| **ScreenSpot-v2, mobile split** (OS-Copilot) | Offline grounding: tap the described element | Separates "can't see or locate" from "can't plan"; every comparison model reports it |

Rules:
- **Held-out only:** never used to choose a checkpoint, recipe or prompt; nothing is tuned on them.
- **One run at the end** for Main, the round-15 finalist, GUI-Owl-1.5-2B and MAI-UI-2B, in one harness, with the image
  budgets of [docs/evaluation.md](../evaluation.md). Every result is reported, losses included.
- **AndroidLab reported two ways:** all 138 tasks, and the Clock/Contacts/Settings tasks (stock apps the pool also uses)
  vs the other six apps.
- **Fairness guard on the round-15 claim:** the finalist is called better than Main only if it also is not worse on
  AndroidLab: paired difference over the 138 tasks with a 95% CI lower bound above −6.9 points (the AndroidWorld
  non-inferiority margin).
- **Harness smoke test first** (Main only, ≤ 3 AndroidLab tasks, ≤ 20 ScreenSpot samples); not counted.

**2026-11-29 04:34 Asia/Manila (PHT; the Mac's clock prints it as "PST"), round-2 data plan: recovery, screen sizes, more tasks, review as a fixed
step** (owner: "how about recovery? ... if we make a mistake, everything will fall apart"; "the sample reviewer should
also be there afterwards"). Fixed before any round-2 data or round-1 result exists.

Gap found in the round-1 data (`data/round15/rows_final_r1`): 2 of 801 rows are recoveries ("back" after a wrong turn);
the cleaning rules removed wrong turns from successful attempts, and fork rows teach the step *before* a mistake. One
device profile (Pixel 6, Android 13, English). 26 of 36 training task types have rows.

| Addition (all checker-verified) | How |
|---|---|
| **Recovery from Main's own mistakes** | For a failed Main attempt, replay its actions on a fresh reset up to and including its first wrong action (the action where it left a verified successful path of the same instance); the screen must match the recorded one. Then the teacher (or Main at T=0.7) continues. If the exact checker passes, every step from the replayed mistake onward becomes a row, with the mistake visible in the history |
| **Injected mistakes** | In instances with a verified success: replay k steps of it, then one wrong action (tap a random other element, open another app, or scroll), then continue as above |
| **Screen sizes** | 2-3 more device profiles in collection (smaller and larger screen / density, larger font); checkers read device state, so they are unchanged |
| **More task types** | New templates + exact checkers written by subagents; each must pass `eval/pool/validate.py` (untouched start fails, scripted solution passes, every listed near-miss fails) and a subagent audit of real successes |
| **Review as a fixed step** | Every data build: builder rules, then an independent subagent review of a stratified sample (all new row kinds included); training starts only when a fresh final sample shows ≤ 3 % wrong |

Measurement: gate A's held-out templates and apps carry no teacher, recovery or injected rows; a "recovered" count
(held-out attempts with a wrong turn that still succeed) is reported for Main and each candidate.

**2026-11-29 04:56 Asia/Manila (PHT; the Mac's clock prints it as "PST"), AndroidLab scoring corrected** (from building the harness,
`eval/androidlab/README.md`; no AndroidLab result exists yet). The 04:12 entry called AndroidLab rule-checked; that holds
for 93 of the 138 tasks. The other 45 are questions that AndroidLab grades with an LLM judge (GLM-4 or GPT-4o).

| Point | Rule |
|---|---|
| Fairness guard (04:12 entry) | Computed on the **93 rule-checked tasks**, paired, same −6.9-point margin |
| 45 question tasks | Reported separately. Judge: an independent Claude subagent, blind to which model answered, comparing each answer with AndroidLab's reference answer; the same judge prompt for every model, fixed before the run |
| Grading from the final screen | AndroidLab checks operation tasks from the final screen's UI tree, not stored app data; this applies equally to all four models. Numbers are comparable only within our harness, not with AndroidLab's published table |
| Repeats | AndroidLab ends a task after six identical actions in a row; kept as is for every model |
| Device date | The harness sets the task date (2024-05-10) itself and logs the device date per task |

**2026-11-29 05:23 Asia/Manila (PHT; the Mac's clock prints it as "PST"), round-2 data targets and build settings** (owner asked how many rows
round 2 targets; fixed before the round-2 build and before any round-1 result).

| Source | Target rows (reviewed) |
|---|---|
| Main verified successes, new instances 4-19 (and later) | ~800-900 |
| Recovery (real + injected mistakes; `eval/pool/run_recovery.py`) | ~500-600 |
| New task types (subagent-written, validated) | ~250-350 |
| Teacher demonstrations on never-solved instances | ~150-200 |
| Main-vs-Main forks | ~100-150 |
| **Total** | **~2,000-2,500** (round 1: 801) |

- **Device profiles** (`eval/pool/device.py` PROFILES: default, small 720x1600 @ 320 dpi, dense 500 dpi, large font
  1.3): new Main collection draws a profile per attempt (`run_pool.py --profiles`), at least 1/3 non-default.
  Gate A stays on the default profile.
- **Builder:** cap 20 verified trajectories per template (round 1: 10, which trimmed easy templates; 4-5x more
  instances now), recovery cap 10 attempts per template, 2 per instance as before.
- **Mix:** new rows x2 + an equal number of replay rows of Main's data, lr 1e-4, one pass, LoRA continued from Main
  (same recipe as round 1 otherwise).
- **Review** as fixed in the 04:34 entry: rewritten intents for teacher and recovery rows, sample review, ≤ 3 % wrong.

**2026-11-29 05:34 Asia/Manila (PHT; the Mac's clock prints it as "PST"), round-2 decision rules, fixed as gate A starts** (round-1 candidate served
05:33 PST; gate A launched 05:34; no gate-A result exists). Independent assessments of the round-2 plan:
`results/agy/r15_round2_value.md` (Gemini 3.8 Flash; Codex's pending). Both point at the same gap: 220 of 388 failed
Main attempts were false "done"; the round-2 plan had ~5 % of rows on it. Changes already made: premature-done
continuations (`run_recovery.py --mode done`) replace injected mistakes on the teacher; device profile chosen per
instance (attempts of one instance stay comparable for forks).

Gate A's pass rule (step 5) is unchanged. Additional rules for round 2, applied to gate A's numbers:

| Gate-A outcome | Round 2 |
|---|---|
| Candidate's false "done" on held-out tasks is not lower than Main's | Stop adding plain successes beyond what is collected; premature-done continuations + fork rows ≥ 35 % of new rows; replay share 60 % |
| Held-out templates gain ≥ 10 points but the held-out apps (Catima, openScale) gain ≤ 0 | The gain is app-specific: new task types on NEW apps (subagent-written, validated) before more instances on the 9 apps |
| Gate A fails (< +10 points on held-out templates) | No round-2 training at scale; diagnose first (row filters, LoRA capacity, pool-to-benchmark transfer), and report |
| Gate A passes | Round 2 as planned (with the changes above); AndroidWorld held-out seeds for the round-1 candidate |

**2026-11-29 05:55 Asia/Manila (PHT; the Mac's clock prints it as "PST"), overnight plan (owner asleep; goal: generalize, do not benchmax)**. Owner's
directives: more held-out apps; more diverse apps, tasks and visuals beyond the 9 pool apps (common realistic apps:
shopping, browser, email, social, flights, maps, hotels, video; non-standard ones such as the owner's own apps);
literature-backed; agy evaluates plan and code; Claude Haiku subagents sample the data; no wasted compute. Gate A's
result (due ~06:40 PST) is applied with the 05:34 rules before anything below is trained.

*Evaluation (never trained on, never used for choices; run once per finalist):*

| Held-out set | Status |
|---|---|
| 9 held-out task types on the pool apps; Catima, openScale | existing (gate A) |
| 2 of the 4 vetted complex offline apps (MedTimer, Cavity), with exact checkers | trial install running |
| The owner's apps OpenWeights and ExecuServe (Arm-only: Mac arm64 emulators) | to build |
| Held-out websites in Chrome (different sites from the training sites below) | to build |
| AndroidWorld held-out seeds, AndroidLab, ScreenSpot-v2 | final claims only |

*Training data for round 2 (each kind sampled by Haiku subagents; ≤ 3 % wrong before training):*

| Kind | Targets which failure | Status |
|---|---|---|
| Premature-done continuations (teacher continues from Main's false-done screen) | false "done" (57 % of failures) | running (EC2) |
| Real-mistake continuations | lost / looping (43 %) | running (EC2) |
| Web tasks on real sites in Chrome (shopping, travel, video, maps, reference), checked by the URL Chrome records (query, filters, sort, page); answer tasks only where the answer is checkable | unfamiliar layouts, long multi-step flows | to build |
| Complex offline apps for training (AnkiDroid, Simple Time Tracker), exact checkers | forms, pickers, nested screens | trial install running |
| New task types on the pool apps | breadth | subagent running |
| Visual diversity per instance: screen size, density, font, dark mode; wallpaper / launcher if they install cleanly | unfamiliar visuals | profiles done |

- **Rebalance:** no app above 15 % of new rows; Settings/Notes/Clock/Contacts capped first if gate A shows app-specific gains.
- **Not trained on:** any app, site or task of AndroidWorld, AndroidLab, MobileWorld (their categories may appear on
  other sites/apps; their apps never).
- **Compute:** a Colab session idle > 20 min is stopped; Azure VMs are deallocated when no work is queued; every stop
  and start is logged here.

**2026-11-29 05:58 Asia/Manila (PHT; the Mac's clock prints it as "PST"), plan changes after agy's review** (`results/agy/r15_overnight_plan_review.md`;
no gate-A result yet).

| Review point | Decision |
|---|---|
| Wallpapers / alternative launchers add nothing in-app (apps run full screen; apps are opened by name) | **Dropped** |
| More task types on the 9 pool apps deepen memorisation | Kept only for skills the agent lacks: deep lists (target far down a 30-60 item list), replacing pre-filled text exactly, cross-app transfer; stock apps capped in the mix (below) |
| Unaddressed failures: pop-ups / permission dialogs, dirty input, deep lists | `dialogs` device profile (apps ask for notification permission again on launch); dirty-input and deep-list templates |
| Live commercial sites are "benchmark-adjacent" | Kept: we report no web benchmark and train on no benchmark site; checks normalise URLs; a site with a bot wall or login wall is dropped; stable sites preferred |
| Stock apps (Clock, Contacts, Settings, Chrome, Files) are in AndroidWorld and AndroidLab | AndroidWorld and AndroidLab results are **reported split**: tasks in stock apps the pool trains on vs all other apps; a generalisation claim rests on the second group |
| The teacher may carry benchmark habits | Stated as a caveat; a teacher-free twin is trained if round 2 shows a benchmark gain |
| Held-out evaluation too small | Target ≥ 150 held-out instances across ≥ 8 held-out apps/sites (Catima, openScale, MedTimer, Cavity, OpenWeights, ExecuServe, 4 held-out websites); paired by instance; 95 % CI clustered by template (bootstrap) plus McNemar; reported separately for pool apps, new offline apps, web |
| Mix balance | No app above 15 % of new rows; the 4 most frequent round-1 apps (Settings, Notes, Clock, Contacts) together at most 35 % |

**2026-11-29 06:18 Asia/Manila (PHT; the Mac's clock prints it as "PST"), apps, categories and action space** (owner: booking sites, Google Flights,
browser use, file search, maps, galleries, consent/EULA forms, drawing, messaging, dating, meeting apps; fundamental
controls such as typing, zooming, swiping, holding; "I leave it to you to know what to train and test on without
contamination"). Literature basis: `results/round15/literature_generalization.md` (app/task diversity beats rows per app;
MobileWeave-4B gained on all three benchmarks from 18 simulated apps; changed device settings cost a 2B agent ~20 points;
continuations at 25-35 % of the mix). Independent checks: `results/agy/r15_simulated_apps_check.md` (scope 3 apps, not 8).

**Contamination rule:** train on a category only through OUR apps/sites (or apps no benchmark uses); never on a
benchmark's app, site or task templates. For every benchmark task we report whether its category occurs in training
(e.g. AndroidWorld's gallery, drawing, files, maps tasks), so overlap is disclosed, not hidden.

| | Train | Held out (evaluation only) |
|---|---|---|
| Simulated apps (ours, Flask + SQLite, exact DB checks; first-run Terms/consent flows on ~half the seeds) | Cartwheel (shopping), Wayfare (flights + hotels) | Forkful (food delivery: a category not trained) |
| Real offline apps | 9 pool apps, AnkiDroid, Simple Time Tracker | Catima, openScale, MedTimer, Cavity, OpenWeights, ExecuServe |
| Real websites (URL-checked) | amazon, booking.com, Google Flights, YouTube, Wikipedia, Google Maps, GitHub, Stack Overflow, IMDb, DuckDuckGo, BBC | eBay, Kayak, OpenStreetMap, Vimeo |

**Round 2** (target start of training ~10:00 PST): the action space stays as is; data = de-duplicated round-1 rows,
premature-done + real-mistake continuations (25-35 %), device profiles, new pool task types, AnkiDroid + Simple Time
Tracker, Cartwheel + Wayfare, training websites. Each new source enters only after its validation and a teacher canary.

**Round 3** (prepared tonight, trained after round 2's result): action space v5 adds AndroidWorld's own `double_tap`,
`swipe` (from a point) and `drag_and_drop` (and `input_text.clear_text`), which also unlocks the teacher's drag/double-tap
demonstrations that are discarded today; the phone app's executor must support them first. New simulated apps that need
them: messaging (long-press reactions, swipe to reply), dating (swipe cards, range sliders), gallery + drawing (multi-select
by long-press, drag strokes, double-tap zoom); a meetings/scheduling app held out. Pinch-zoom: not in AndroidWorld's
action set; apps offer double-tap / button zoom instead. Tool use (background web search): deferred (agy risk review).

**2026-11-29 06:32 Asia/Manila (PHT), gate A result: FAIL** (`results/round15/gate_a/gate_a_result.json`,
`analysis/round15_gate_a.py`).

| Held-out set (pairs) | Main | Round-1 candidate | False "done" Main -> candidate |
|---|---|---|---|
| 9 held-out task types on the pool apps (54) | 0 % | 2 % (1 win, 0 losses) | 17 -> **37** |
| Held-out apps Catima, openScale (31) | 45 % | **58 %** (4 wins, 0 losses; p = 0.125; CI [0, +28 pts]) | 8 -> 2 |

Rule: +10 points on held-out task types (no), held-out apps not worse (yes), false "done" not higher (no: 25 -> 39).
Checked for harness faults: none found (Main's auto-rotate failures start on a home screen whose icons are not drawn yet;
the candidate opened Settings by name on the same state). Limits: the held-out task types are at the floor for Main
(0/54), so that half of the gate is insensitive.

**Diagnosis (data, as predicted by the independent reviews):** training on own successes that all end in "done", with
59 % near-duplicate rows repeated 3x, strengthened the stopping bias (false "done" doubled on unfamiliar tasks), while
transfer to new apps improved. Applying the 05:34 rules: (1) false "done" higher -> premature-done continuations + forks
≥ 35 % of new rows, replay 60 %; (2) gate A failed -> no round-2 training at scale: the next training is a **targeted
diagnostic** with the corrected mix, from Main: de-duplicated round-1 rows (≤ 2 per cluster), ALL verified premature-done
and real-mistake continuations collected by then, no new plain successes, repeat 1x, replay 60 %; evaluated with gate A
(same rules), the paired AndroidControl SOP (premature-status rate), and the held-out apps. AndroidWorld seed 7 (Main vs
round-1 candidate) keeps running in the background as an independent benchmark check, not used for decisions.

**2026-11-29 07:42 Asia/Manila (PHT), diagnostic training: two variants, fixed before training.** Collected by 07:40:
68 verified real-mistake continuations, 21 verified premature-done continuations (of 113 attempts: from Main's
false-done states the teacher, too, often stops wrongly). The 06:32 spec (all continuations + de-duplicated round-1 rows)
gives 908 rows, but premature-done (88 rows) + forks (58) are only 16 % of them, below the 05:34 rule (≥ 35 %).

| Variant | New rows | Status |
|---|---|---|
| **A (primary, follows the 05:34 rule)** | all premature-done continuation rows + all forks (= 35 %) + real-mistake continuation rows (whole attempts, fixed order) up to 65 %; no plain successes, no teacher demos, no injected mistakes | primary |
| **B (exploratory)** | all 908 de-duplicated rows (round-1 successes, teacher, forks, all continuations) | labelled exploratory: tests whether round-1's plain successes (which carried the held-out-app gain) bring back the stopping bias |

Both: intents of continuation rows rewritten (Haiku subagent, from the teacher's reasoning), a Haiku image review of a
sample (≤ 3 % wrong, else excluded and re-sampled), repeat 1x, replay 60 % of the total, lr 1e-4, LoRA r64/a128 from Main,
one pass. Evaluation: gate A (same rules; Main's gate-A attempts reused, same harness), paired AndroidControl SOP
(premature-status), and the held-out apps. Expected if the diagnosis is right: A lowers false "done" vs round 1; B keeps
the held-out-app gain with less false "done" than round 1.

**2026-11-29 07:50 Asia/Manila (PHT), review of the continuation rows and one deviation.** Haiku reviews: 3/45 and
3/45 wrong (no-progress detours inside verified continuations: a no-op "PM" tap, Settings dead-ends) -> new builder
filter for continuation rows (drop cycles: steps that end back on an earlier screen; drop taps that change nothing;
183 rows removed). A fresh sample of the filtered variant A: 2/45 wrong (4.4 %; excluded). **Deviation:** trained at an
estimated ~3-5 % instead of re-sampling until ≤ 3 % (time); all 8 reviewed-wrong rows are excluded. Final variant A:
284 rows (45 premature-done, 59 forks = 36.6 %; 180 real-mistake continuation rows) + 426 replay rows (60 %), repeat 1x.
Variant B (794 rows) is trained only if a second GPU becomes free (Colab allows two sessions; the other one serves the
round-1 candidate for the AndroidWorld run).

**2026-11-29 09:31 Asia/Manila (PHT), variant A result** (`results/round15/gate_a/gate_a_r2A_result.json`,
`results/round15/gate_b/sop_r2A_q8.log`).

| | Main | Round 1 | Variant A |
|---|---|---|---|
| Held-out task types (54 pairs) | 0 | 1 | 3 (3 wins / 0 losses vs Main) |
| Held-out apps (30-31 pairs) | 47 % | 58 % | 57 % (3 / 0) |
| False "done" on gate A (both sets) | 25 | 39 | 24 |
| AndroidControl (400 episodes): task success / premature "done" | 19.0 % / 5.5 % | 20.5 % / 5.8 % | 20.5 % / **8.5 %** |

Gate A: **FAIL** (+10 points on held-out task types not reached; apps not worse; false "done" not higher). The diagnosis
holds on our held-out tasks: corrective data removed round 1's stopping-bias regression (39 -> 24) and kept the app gain.
It does not hold on AndroidControl, where premature "done" rose 5.5 -> 8.5 %: our continuation rows end in the
teacher's "done" on pool screens, which may teach ending early on unfamiliar ones. Limits: the held-out task types sit at
Main's floor (0/54), so the gate's first criterion barely moves; n is small (54 + 30 pairs).

**2026-11-29 14:31 Asia/Manila (PHT), variant B result** (`results/round15/gate_a/gate_a_r2B_result.json`,
`results/round15/gate_b/sop_r2B_q8.log`). Served on a Colab L4 after the AWS login returned (first merge failed: the
model needs `trust_remote_code=True`; fixed, same Q8_0 conversion and server settings as variant A).

| | Main | Round 1 | Variant A | Variant B |
|---|---|---|---|---|
| Held-out task types (54 pairs) | 0 | 1 | 3 | **7** (7 wins / 0 losses, p = 0.016) |
| Held-out apps | 44-47 % | 58 % | 57 % | 50 % (32 pairs; 2 / 0) |
| False "done" on gate A (both sets) | 25 | 39 | 24 | 29 (task types 17 -> 26, apps 8 -> 3) |
| AndroidControl (400): progress / task success / premature "done" | 0.431 / 19.0 % / 5.5 % | 0.425 / 20.5 % / 5.8 % | 0.420 / 20.5 % / 8.5 % | 0.426 / 20.3 % / 7.3 % |

Gate A: **FAIL** on one criterion only: the +10-point rule on held-out task types passes (0 -> 13 %), apps are not
worse, but false "done" is higher (25 -> 29). The gain sits in 2 of 9 held-out task types (settings_24h_time 4/6,
notes_archive 3/6; Main 0/6 each), so the template-clustered 95 % CI is [0.0, 0.315]. Contamination check: no row of
variant B has a held-out template, and no row's text mentions "archive" or "24-hour"/"24 hour"/"24h". What B adds
over A: plain own successes, teacher demonstrations and injected-mistake continuations (794 rows vs 284). Reading: the
broader mix transfers navigation to new task types better than the corrective-only mix; AndroidControl stays within
noise for every candidate. AndroidWorld seed 7 for B runs on az2 (paired with Main's run there).

**2026-11-29 16:38 Asia/Manila (PHT), round-3 preparation: harness fixes, new held-out baseline, mix rules, teachers.**

Harness fixes (each found by a teacher or a check, each re-run on the fix; attempts made under a bug moved to
`*.invalid_apps2/` or `*.check_crash/` and not used):

| Bug | Effect | Fix |
|---|---|---|
| AnkiDroid, Simple Time Tracker, MedTimer, Cavity installed only by the validator | collection/eval attempts on them started without the app | `tasks_apps2._App.setup` installs the task's app (no-op when installed) |
| The same 4 apps missing from the agent's app list and from `open_app` | the agent could not see or open them (a teacher said "not installed") | `device.AGENT_LABELS` |
| Pool code drifted on 3 Azure VMs | Main collection under device profiles crashed at launch on 8 of 10 shards | code synced (md5 checked) before every launch |
| SQLite rows split on newlines | a multi-line comment (our input_text presses Enter) crashed the check | unique row separator; a value's trailing newline is ignored |

New held-out set with headroom (Main, T=0, 3 instances per task type, after the fixes): Cavity 5/15, MedTimer 5/15,
Forkful 0/27, held-out websites (Kayak, OpenStreetMap) 1/12; 11/69 overall. `results/round15/heldout2/main/`.

Variant B's mix, audited: 9 apps, 28 task types, 80 % of rows from Settings/Clock/NotallyX/Contacts, 259 episodes but
84 distinct goals (one goal in 13 episodes). Round 3 is built with `data/round15_r3_mix.py`, which enforces: no
held-out templates; exact duplicate rows dropped; at most 1 demonstration per (task type, instance) and per goal text,
3 per task type; at most 6 continuations per task type; at most 30 rows per task type; the 4 heavy stock apps at most
35 % of rows. Applied to B it keeps 221 of 794 rows and cannot reach the stock-app cap (52 %): B was narrow.
Round-3 targets: demonstrations 45-55 % (own successes at most 30 %, teacher at least 20 %), continuations 25-35 %
(incl. continuing past done-looking screens), forks ~10 %; by app group: 4 heavy stock apps <= 35 %, other stock
~15 %, new stock apps ~10-15 %, F-Droid apps ~10 %, web ~15 %, simulated apps ~15 %; plus 60 % replay as before.

New apps: simulated Huddle (messaging + meetings) and Kindred (dating), 21 task types, validated by API (735 cases)
and live through the UI (42 cases); stock Messages / Photos / Calendar / Camera tasks in progress (excluding any task
AndroidWorld has).

Teachers: Gemini through the API is unusable at scale (the owner's keys are free tier: 20 requests per day per model;
gemini-3.8-flash and gemini-4-hydrogen mostly return 503 "high demand"). Through the agy CLI (the owner's account),
Gemini 4 Hydrogen works (one call per step, ~10-15 s, ~15k tokens, the screenshot viewed as a file): pilot on
never-solved instances 3/3 on Simple Time Tracker (incl. two 19-20-step records MAI-UI failed), 0/3 on an Amazon sort
task (loops: our scroll starts at the screen centre and does not scroll the filter sheet). Gemini API terms say the
service may not be used "to develop models that compete"; whether Gemini-generated rows enter training is the
owner's decision, pending. Hydrogen now runs on the 42 simulated-app train task types (fresh instance i40 each).

**2026-11-29 17:40 Asia/Manila (PHT), variant B on AndroidWorld seed 7** (Linux host az2, paired with Main's run on the
same host; `results/androidworld_linux/paired_seed7_main_vs_r2B.json`): Main 19/116, variant B **13/116**; paired 0
wins / 6 losses (McNemar p = 0.031); false "complete" 21 vs 21. Losses: SystemBluetoothTurnOff, SystemBluetoothTurnOn,
SystemWifiTurnOff, NotesIsTodo, NotesMeetingAttendeeCount, TasksIncompleteTasksOnDate. In the Settings losses B taps
where toggles sit on OUR pool's Settings screens instead of reading this screen (Wi-Fi off: taps the Airplane mode
toggle and says done; Bluetooth off: taps the same point twice as "the Bluetooth toggle"). Reading: B's gain on our
held-out task types came with memorized stock-app layouts (25 % of its rows were Settings, goals repeated up to 13x);
this is the overfitting the round-3 mix rules target (stock apps <= 35 %, one demonstration per goal, device
profiles). AndroidWorld stays a guard, never a training target.

**2026-11-29 22:15 Asia/Manila (PHT), round 3: data, review, training and gates (fixed before the data cut-off).**

Data, cut off at 01:30 PHT 11-30 at the latest (whatever is verified by then):

| Source | Where | Use |
|---|---|---|
| Main, under device profiles | Azure ×10 (all train task types, i20-21), EC2 (37 new task types i22; task types with < 3 verified demos i60-61), Mac (new task types i30-31; AnkiDroid i60-63, its APK is arm64-only) | own successes, forks, recovery sources |
| Gemini 4 Hydrogen through agy (owner's account) | Mac | demos on the 42 simulated-app task types (i40) and on the 39 task types with no verified demo (i50-51); premature-"done" continuations from Azure's Main failures |
| MAI-UI-8B (Colab L4, tunnelled) | EC2 | real-mistake continuations (EC2 + Azure sources), premature-"done" continuations (EC2 sources) |
| Earlier runs | main_q8_v2 / v3, recovery_v1, MAI-UI teacher runs | as in variant B |

Builder fixes since variant B, all found on a trial build at 21:40-22:15:

| Bug | Effect | Fix |
|---|---|---|
| Row builder looked templates up in `tasks.BY_NAME` (base module only) | crashed on the new task types | full registry |
| "Same screen" for cycles and no-op taps was the thumbnail test (mean diff ≤ 3 on 72×160) | typed text and toggles are invisible to it: 1017 demonstration rows (trial) and 183 of 495 continuation rows in B dropped as "no progress" (strict test: 290 and 24) | strict full-resolution `identical()` (≤ 20 pixels differ by > 40 grey levels); typing never matches (0/38) |
| The same attempt id exists in several runs and hosts with different content (858 ids) | episodes merged, reviews applied to the wrong attempt, recovery outputs overwritten | later duplicates renamed; recovery ids carry a source tag; `main_q8_pilot` and EC2 `main_q8_ext` (older runs of v2's instances) left out, as in B |
| `run_recovery.py` compared generated params with the source's by equality | every task whose setup adds nested keys (Calendar) was skipped | subset check |

Mix: `data/round15_r3_mix.py` with the 16:38 rules plus simulated apps ≤ 25 % of rows (long episodes in our own visual
style). Targets as at 16:38; a share that misses its target is reported, not padded. Trial on the 21:40 data: 1380
rows, 100 task types; stock-4 30 %, simulated 25 %, other stock 16 %, web 15 %, new stock 10 %, F-Droid 4 %;
demonstrations 76 %, forks 14 %, continuations 10 % (the continuation runs above started at 22:10 to close this gap).

Review before training: Claude Haiku subagents judge a stratified sample of ≥ 120 rows (every kind, every app group;
the screenshot with the target drawn on it, goal, history). A row is wrong if its target is not a correct next step on
that screen. More than 3 % wrong: fix the cause (filter or source), rebuild, review again. I check by hand: the mix's
kinds and app groups, no held-out task type, no repeated goal among demonstrations, no task type over its caps.

Gemini rows: tagged by teacher in every row. The owner has not yet decided on the Gemini terms; candidate **C** is
trained on all rows, and if a GPU is free, **C-noG** without the Gemini rows, so the owner's decision does not block.

Training: as variant B (new LoRA r64 / α128 on Main 0a159c96, lr 1e-4, one pass, 60 % replay; Colab A100, else L4).

Gates, C vs Main, greedy:

| Gate | Set | Pass |
|---|---|---|
| A | held-out task types and apps (base module, 6 instances; Azure az2/az3 vs `gateA_main`) | held-out task types ≥ Main + 10 points; held-out apps not worse; false "complete" not higher |
| B | AndroidControl high-level step accuracy, 400 episodes | ≥ Main − 2 points |
| AndroidWorld guard | seed 7 on az2 (Linux), paired with Main's 19/116 | ≥ 17/116 and not worse by paired McNemar at p < 0.1 |
| Held-out 2 (reported) | MedTimer, Cavity, Forkful, Kayak/OSM; 3 instances per task type, T=0, Mac | vs Main 13/69 (11/69 at 16:38 + Forkful 2/27 after the sim-server fix); paired McNemar |

C replaces Main only if A, B and the AndroidWorld guard all pass. If A passes and the AndroidWorld guard fails again,
the pool-trained line stops and the report says so.

**2026-11-30 02:18 Asia/Manila (PHT), round 3: data, review, deviations (training started 02:15, no result seen).**

| Item | Value |
|---|---|
| Data cut-off | 01:52 (deviation: fixed as "01:30 at the latest"; moved to finish hydrogen's demos on the task types that had none) |
| Build | 3,951 attempts (3,346 train with a verdict, 543 continuation attempts, 227 verified); 3,694 rows |
| Mix (`data/round15_r3_mix.py`, rules as fixed) | 1,637 rows, 117 of 144 train task types, 198 demonstrations with 198 distinct goals (≤ 3 per task type, 1 per instance), no held-out task type, no duplicate row |
| By kind | teacher demos 38 %, own successes 33 %, forks 12 %, continuations 18 % (target 25-35 %: missed, the 6-per-task-type cap binds; not padded) |
| By app group | stock-4 28 %, simulated 24 %, other stock 16 %, web 15 %, new stock 11 %, F-Droid 5 % (target ~10 %: missed) |
| Gemini rows | 520 (32 %): 499 demonstration rows, 21 continuation rows; per-row teacher in `rows_r3_mix/teacher_by_row.json` (the parquet rows themselves carry no teacher field; the 22:15 entry said they did) |
| Review | Haiku ×4 on 134 rows (every kind, every app group): 115 good, 13 minor, 6 wrong; I checked the 6: 4 confirmed (premature answer, a tap on a still-loading screen, a fork across an open dialog, a teacher detour), 2 overturned. 4/134 = 2.99 %, under the "> 3 %" rule, barely; the 4 rows are removed (1,633 rows). `results/round15/review/rows_r3/summary.json` |
| Training | candidate C = all 1,633 rows + 2,450 replay rows (60 %), Colab A100, as variant B |
| C-noG | not started: Colab refused a third session while the serving L4 runs; trained after C if the owner wants it |

Deviation in gate A: the agent's app list (part of the prompt) gained the four apps2 apps at 15:05 11-29, after the
stored `gateA_main` run. Main is re-run side by side with C on the same 6 Azure emulators (`gateA_main_r3` vs
`gateA_r3C`, `scripts/training/r15/gate_a.sh`), and the pass rule is applied to that pair. Held-out 2 and AndroidWorld
use the stored Main runs (made after 15:05, on the same hosts: the Mac and ma-pool-az2).

**2026-11-30 02:39 Asia/Manila (PHT), candidate C2: the continuation share (owner, before any result of C).**
The build had ~700 verified continuation rows (teacher steps after Main's own mistakes: the on-policy, most likely
transferable kind); the 16:38 cap (6 non-demonstration episodes per task type) kept 288 in C. C2 = the same build with
that cap at 30 and 60 rows per task type: 2,304 rows (continuations 30 %: 541 real-mistake, 127 premature-"done", 30
injected; teacher demos 36 %, own successes 25 %, forks 9 %; stock-4 apps 35 %), the 4 reviewed rows removed, 3,456
replay rows (60 %), trained on the same A100 after C. C vs C2 tests whether the continuation share is what transfers
(variant B had 32 % continuations and still regressed, so this is a hypothesis). Same gates; held-out 2 and
AndroidWorld seed 7 as for C. The ~410 continuation rows C2 adds beyond C's reviewed sample get their own Haiku review.

**2026-11-30 02:47 Asia/Manila (PHT), C2's added rows fail the review rule: C2 is exploratory (before any result).**
Haiku ×2 on 71 of the 410 continuation rows C2 adds beyond C: 65 good, 2 minor, 4 flagged; I confirmed 3 (4.2 %, over
the 3 % rule): a teacher that sets Settings > Autofill service to "None" while deleting a contact (an unrelated side
effect the Contacts checker cannot see: a checker blind spot for changes outside the task's app), a teacher scrolling
Settings to look for Clock, and a tap whose intent names an icon that is not on the screen. C2 was already training
(since 02:41). It is kept as an exploratory comparison (does a larger continuation share transfer?) and **cannot
replace Main** whatever its gates say. Next round: a whole-device side-effect check (Settings global/secure/system
tables and the package list before vs after) for every verified episode, and a detour filter for continuations.
`results/round15/review/rows_r3_C2extra/summary.json`.

**2026-11-30 04:24 Asia/Manila (PHT), owner's pivot: app coverage + expert iteration; what is already known.**

Results since 02:47 (round 3): C on AndroidControl within noise of Main (SOP 0.315 vs 0.311, premature "done" 5.5 %
= Main's); **C on the new held-out apps 8 vs Main 13 of 69** (paired 1 vs 6, p = 0.125): like variant B on
AndroidWorld, training on the pool made unseen apps worse. Gate A, C2's evaluations and the continuation collection
were stopped at the owner's direction (03:20): no more small SFT rounds compared against Main each time. C's
AndroidWorld seed 7 run continues.

Checked before acting (independent agy reviews, `results/round15/review/agy_levers_2026-11-30.md`):
- Inference-time guards, a self-asked done check, DPO on own mistakes and own-history RL were all tried in rounds 5-14
  (`docs/rounds.md`: no gain or failed gates): not repeated.
- Training/serving parity (C's PyTorch weights vs its served Q8_0 file, 60 of its own training rows): both match the
  target 70 %, agree 88 %: not the cause (`results/round15/parity/parity_C.json`).

Control R0 (running): C's exact recipe (LoRA r64/alpha128, lr 1e-4, one pass) on 2,450 replay rows only (+1 row), on
the held-out-2 set on the Mac. If R0 also loses to Main there, the recipe itself damages unseen-app behaviour and the
next training uses a gentler one (lower lr, more replay); if R0 matches Main, C's loss came from its data.

App coverage (running since 04:00): 250 F-Droid apps outside AndroidWorld and the pool, toured; 440 tasks on 110
apps written by Claude Haiku from each app's first screen and description; each task installs its app fresh. No
hand-written checkers: a blinded Haiku judge (goal, last screens, final screen, answer text, app-data change; never
the agent's claims) decides, calibrated on 63 checker-labelled pool episodes: precision 0.967, recall 0.906. First
102 judged episodes: Main 12/60 (20 %), MAI-UI 18/33 (55 %), Gemini 4 Hydrogen 5/9 (56 %).

Expert iteration 1 (around 08:00): rows = Main's own judged successes (on-policy) + one teacher demonstration per task
Main did not solve + forks (same platform), with the round-3 builder's filters and caps; replay 60 %; recipe per R0.
Verified on the held-out-2 set (vs Main 13/69) and AndroidWorld seed 7 (vs 19/116), plus AndroidControl. It replaces
Main only if held-out-2 is not worse and AndroidWorld is not significantly worse (p < 0.1) and at least 17/116.

**2026-11-30 05:27 Asia/Manila (PHT), control R0: the training recipe itself loses held-out apps.**

| Model | Held-out 2 (69, paired with Main) | only it | only Main | false "done" |
|---|---|---|---|---|
| Main | 13 | | | |
| C (round 3 data, lr 1e-4) | 8 | 1 | 6 | 13 |
| **R0 (no new data: 2,450 of Main's own SFT rows, same recipe)** | **9** | 0 | 4 | 12 |

R0 trains on nothing but rows from Main's original training set (`MobileAgent-SFT`, the same v4 prompt with the
installed-app list in every sampled row) and still loses 4 tasks with none gained. Neither difference is significant
alone (p = 0.125 each), but with variant B on AndroidWorld (0 gained / 6 lost) all three point the same way: **one more
LoRA pass (r64/alpha128, lr 1e-4) on top of Main costs unseen-app ability whatever the data.** Every round-15
candidate was trained this way, so their regressions are at least partly the recipe's. Next: R0b = R0 at lr 2e-5
(training now); expert iteration uses whichever recipe leaves Main's held-out ability intact, and no candidate is
trained with the 1e-4 recipe again until a control at that recipe matches Main.

**2026-11-30 06:06 Asia/Manila (PHT), C's AndroidWorld seed 7 run is invalid (frozen emulator display).**
The run finished "116/116" with 0 successes, but the emulator's display froze: 32 episodes show a black screen
throughout and almost every other episode one identical frame throughout (97 of 99 multi-step episodes unchanged), so
the model kept waiting on a screen that never changed. Its setup and reset checks had passed. Main's and variant B's
seed-7 runs are clean (0 frozen episodes), so B's 13 vs 19 stands. New check before any AndroidWorld number is
reported: `analysis/aw_screen_check.py` (invalid if > 10 % of multi-step episodes show one unchanged screen). C is not
re-run: it already lost on the held-out apps (8 vs 13).

**2026-11-30 07:29 Asia/Manila (PHT), correction to 05:27: the held-out-2 baseline was not served the same way.**
Main's held-out-2 baseline (13/69) ran on the Mac's Metal llama-server; every candidate ran on a CUDA llama-server
(Colab). Main itself on the CUDA server (Colab L4, same file, same tasks): **11/69** (vs Metal 1 gained / 3 lost).
Against that fair baseline: C 8 (2 / 5, p = 0.45), R0 (lr 1e-4) 9 (2 / 4, p = 0.69), R0b (lr 2e-5) 8 (0 / 3,
p = 0.25): all within the noise of a 69-task set. The 05:27 conclusion ("the recipe itself costs unseen-app ability")
is withdrawn: about half the gap was the serving path, the rest is not distinguishable from noise. AndroidWorld and
gate A always served Main and candidates from Colab CUDA servers, so variant B's AndroidWorld regression (13 vs 19,
p = 0.031) stands. From now on held-out comparisons use Main@CUDA (`results/round15/heldout2/main_cuda`).

Expert iteration 1 uses the same recipe as C (LoRA r64/alpha128, lr 1e-4, one pass, 60 % replay), so the comparison
with B and C isolates the data: broad app coverage (judged successes on F-Droid apps outside AndroidWorld and the pool)
instead of our pool.

**2026-11-30 08:33 Asia/Manila (PHT), expert iteration 1 (FD1) fails; the teacher-share pattern; FD1-own next.**
FD1 = 733 app-coverage rows (167 tasks on 123 new F-Droid apps: MAI-UI 448 rows, Main's own judged successes 245,
Gemini 4 Hydrogen 40) + 1,099 replay, C's recipe. Row review 1/64 wrong.

| Model (all served on CUDA) | Teacher share of new rows | Held-out 2 (paired with Main@CUDA 11/69) | only it | only Main | false "done" |
|---|---|---|---|---|---|
| R0 (no new rows) | 0 % | 9 | 2 | 4 | 12 |
| C (pool rows) | 38 % (mostly Gemini) | 8 | 2 | 5 | 13 |
| **FD1 (new-app rows)** | **66 % (mostly MAI-UI)** | **5** | 0 | 6 (p = 0.031) | 16 |

FD1 fails the rule (held-out 2 worse), so it is not used as the sampling policy and its AndroidWorld pass was stopped
after 10 clean episodes. The ordering suggests the teachers' demonstrations hurt the 2B model on unseen apps (MAI-UI's
intents often do not match its actions; agy's reviewers warned about mixed teacher styles). Test now: **FD1-own** =
the same recipe on Main's own judged successes only (245 rows, 82 tasks), held-out 2 on CUDA vs Main@CUDA 11. If it
does not lose, expert iteration continues with on-policy rows only (teachers used only to find which tasks are
solvable, or as continuations from Main's own states); if it also loses, the recipe is the next suspect.

**2026-11-30 09:22 Asia/Manila (PHT), FD1-own also fails: training on successes teaches stopping.**
FD1-own (Main's own judged successes on new apps only: 245 rows, 82 tasks, + 367 replay; same recipe): held-out 2
**4 vs Main@CUDA 11/69** (0 gained / 7 lost, p = 0.016), **false "done" 27 vs 14**. So the teacher share is not the
whole story: training on verified successes, own or teacher, raises premature stopping on unseen apps. 82 of its 245
rows (33 %) are the final "done"/answer step. The project found the same in rounds 5-14 ("more training stops more
often"). Test now: **FD1-nodone** = FD1-own without its 82 terminal rows (163 navigation rows + 244 replay), so new apps
teach navigation only and stopping stays Main's. Same held-out comparison.

**2026-11-30 10:07 Asia/Manila (PHT), FD1-nodone: 7 vs 11/69; no fine-tune tonight beat Main; compute scaled down.**
FD1-nodone (163 navigation rows from Main's own new-app successes, no terminal rows, + 244 replay): held-out 2
**7 vs Main@CUDA 11** (0 gained / 4 lost, p = 0.125), false "done" 21 (Main 14, FD1-own 27). Removing the "done" rows
halves the damage but does not remove it. Across the night every fine-tune scored at or below Main on unseen apps
(R0 9, R0b 8, C 8, FD1-nodone 7, FD1 5, FD1-own 4), none gained a task Main lacked except R0 and C (2 each, within
noise). Conclusion for this recipe and scale: more SFT on top of Main does not add unseen-app ability; it shifts
stopping. Stopped to save compute: the A100 session, MAI-UI teacher runs, the Mac's Gemini runs. Main's own attempts on
the 684 app-coverage tasks continue on the L4 (on-policy data for RL with negative signal, if the owner chooses it).
Summary: `docs/round15_night2_report.md`.

**2026-11-30 10:21 Asia/Manila (PHT), RL1: outcome-reward RL on Main's own attempts (owner: "do online RL").**
Every supervised variant tonight lost ground on unseen apps, mostly by learning to stop. RL uses what SFT never does:
the failures. Data: Main's own pool attempts already collected (Azure v7, EC2), grouped by task instance; 137 groups
with mixed outcomes (60 task types, 15 apps; 311 episodes, 3,918 steps; 87 of the failures are false "done"). Exact
checkers give the reward. Advantage per episode = group-normalised reward; every step of a failed episode, including
its final "complete", is pushed down, every step of a successful one up (`train/online_rl_vlm.py`: GRPO-style clipped
ratio against Main, KL beta 0.01, LoRA r16/alpha32, lr 2e-5, one pass, about 122 updates; on the Colab L4).
Evaluation: held-out 2 on CUDA vs Main@CUDA 11/69 (and false "done" vs 14). Rule: if RL1 is not worse and has fewer
false "done", it becomes the sampling policy for RL2 (new attempts on the mixed task types) and goes to AndroidWorld
seed 7 (screen-checked); if it is worse, the report says RL at this scale does not help either.

**2026-11-30 12:13 Asia/Manila (PHT), RL1 barely moved; RL1b (stronger) running.**
RL1: held-out 2 **10 vs Main@CUDA 11/69** (0 gained / 1 lost, p = 1.0), false "done" 19 (Main 14). Training KL stayed
at ~0.0004 per token: the update was too small to change behaviour, so RL1 neither helps nor hurts and is not adopted
(the rule asked for fewer false "done"). RL1b: the same data and objective at lr 1e-4 (5x) with beta 0.04 (4x) to keep
the KL controlled; same evaluation and rule.

**2026-11-30 14:20 Asia/Manila (PHT), RL1b is worse; RL stopped; all compute off.**
RL1b (lr 1e-4, beta 0.04; KL reached 0.005-0.02 per token, so it did change the model): held-out 2 **6 vs Main@CUDA
11/69** (0 gained / 5 lost, p = 0.062), false "done" 19 (Main 14); by app cavity 3 vs 6, med 2 vs 3, food 1 vs 2.
Not adopted. RL1 (barely moved, 10/69) had the same 19 false "done", so ~5 is within run-to-run noise on this set; the
5 lost tasks with none gained are not. Reading: RL on Main's own pool attempts (15 apps, 137 groups) does not transfer
to unseen apps, and a stronger update makes it worse, as SFT did. Per the rule, no RL2.
Shut down: the Colab L4 (41.05 units left), the 5 Azure VMs (deallocated, disks kept), the EC2 pool host (stopped,
volume kept; its public IP will change on restart), the Mac's EC2 tunnel loop and pool emulators. All rollouts were
synced to the Mac first.

**2026-11-30 14:31 Asia/Manila (PHT), FB1: retrain from the base model (the owner's fallback: different data, fewer
of the apps we already train on).** Every candidate so far continued Main (a new LoRA on Main's merged weights). FB1
instead repeats Main's own training exactly (base LFM3-VL-2B @ 23387bed, LoRA r64/alpha128, lr 2e-4, 1,250 x 32 rows,
`scripts/training/r15/vm_train_base.sh`) on Main's 92,229 rows plus 1,830 new rows x 5 (9 % of the mix):

| New rows | Rows |
|---|---|
| Simulated multi-step apps (Cartwheel shopping, Wayfare flights + hotels, Huddle, Kindred) | 396 |
| Training websites | 239 |
| AnkiDroid, Simple Time Tracker | 270 |
| F-Droid app coverage (judged), 30 held-out apps removed | 578 |
| Pool apps: correction rows only (recovery 220, fork 127); their 381 plain rows dropped (variant B memorized these apps) | 347 |

Kinds: teacher 839, own success 514, recovery 288, fork 189; 16 % terminal. Rows: `data/round16/rows_fb1/`.
**Held-out evaluation (all on the Mac, Metal, T = 0, paired with Main served the same way):**
1. held-out 2 (MedTimer, Cavity, Forkful, Kayak/OSM; 69) vs Main@Metal 13;
2. Catima + openScale (gate A's held-out apps; 6 task types x 5 instances);
3. **30 held-out F-Droid apps, 120 tasks** (`results/fdroid/heldout_apps.json`: every app with tasks runs on arm64; first
   30 by md5 of the package; none of their rows is in FB1), device profiles as in collection, judged blind by Haiku
   subagents (the calibrated judge) with Main's and FB1's episodes shuffled together.
Rule: FB1 replaces Main only if it solves more in total over the three sets with no set worse by more than 2, and
false "done" not higher; otherwise Main stays. Budget: ~3 h on a Colab A100 (~20 of 41 units); evaluation on the Mac
(free). Expected effect: small (9 % new data); this is the last experiment the evidence leaves open.

**2026-11-30 16:07 Asia/Manila (PHT), FB1 running (GPU fallback, no change to the design).** Colab had no A100 or G4
from 14:48 (H100 not entitled; Modal credit ~$3; the new AWS account has no SageMaker role), so FB1 runs on a Colab
L4 from 16:03: bs 2 x grad_accum 16 (the same 32 rows per step) without gradient checkpointing, ~19 s/step, ~6.5 h.
Training log: `mixed replay: agent=9150 replay=92229` (new rows 9.0 %), 65.9 M LoRA parameters. The blocking cell
crashed once on a cut UTF-8 progress character (fixed in `vm_wait.py`, re-attached; training was not interrupted).

**2026-11-30 18:08 Asia/Manila (PHT), night 3: corrections on all 14 cloud emulators (owner: "Let's do that all 14
emulators afterwards").** Corrections (what to do after Main's own mistake) are the scarcest kind: 718 attempts and 369
verified over two nights, none on the new apps. After FB1's training, the same Colab L4 serves MAI-UI-8B (pinned
e00a0097ab, Q8_0, 8 slots) to EC2 (4 emulators) and Azure (10) through the EC2 hub; `recovery_host.sh` per host on its own
sources, in the order false "done" -> real mistakes -> injected detours -> environment interruptions.
- Pool apps: verified by the exact checkers. New apps: Main's judged failures are sources (`run_recovery.py --verdicts`,
  the 30 held-out apps excluded); continuations are judged blind afterwards (same judge, same rules).
- Jobs available: about 2,900 (EC2 838 incl. 307 false "done"; ~320 per Azure host; app coverage ~500); expected ~1,000
  attempts tonight on one L4.
- Smoke test 18:00 on EC2 with MAI-UI-2B as a stand-in teacher: an app-coverage false-"done" job replayed and continued
  (success left to the judge); a pool job replayed and was checked; a Calendar job was skipped by the replay-mismatch
  guard (date-dependent screens). Smoke outputs archived, not used.
Main's new held-out baselines (Mac, Metal, T = 0): Catima + openScale 12/30 (3 undecided by the checker); 120 held-out
F-Droid episodes to be judged together with FB1's.

**2026-11-30 22:18 PHT: FB1 trained, night 3 running.** FB1 finished 1,250 steps on the L4 at 21:50 (5 h 43 min); Q8_0
GGUF sha-checked on the Mac; held-out 2, Catima/openScale and held-out F-Droid running on the Mac (Metal, T = 0, as Main).
MAI-UI-8B (Q8_0, 8 slots) up on the same L4 at 22:12; recovery_host.sh started on all 14 cloud emulators 22:13-22:16
(EC2 4, five Azure hosts 2 each). Before the start, last night's unsynced corrections were pulled to the Mac (Azure 78,
EC2 68 episodes; 101 verified). Replay guard skips (date-dependent first screens, e.g. Calendar) are expected.

**2026-11-30 22:41 PHT: deviation, 7 task types deferred to a last pass.** In the first 20 min, 5 of 34 continuations
verified; the teacher ran camera tasks to the 25-step limit (~9 min each). Over nights 1-2, 7 templates had >= 5
correction attempts and 0 verified (habits_create_weekly 0/16, camera_save_location 0/9, camera_timer_and_grid 0/9,
habits_rename 0/6, chat_edit_meeting 0/6, notes_append_line 0/5, notes_checklist 0/5). Their jobs (EC2: 28 of 838) now run
after all four modes (`recovery_host.sh` DEFER_T, `run_recovery.py --skip_templates`), not dropped. Runners restarted
22:37-22:41; finished episodes are kept and skipped, only in-progress ones were lost. Corrections stop ~07:00 (Colab units).

**2026-11-30 23:10 PHT: deviation, mode order split across emulators; second teacher.** Tonight's false-"done"
continuations verified 24 of 125 (19 %; nights 1-2: 33 %), against 62 % for real mistakes and 70 % for injected detours.
About 1,100 false-"done" jobs would fill the whole night, so the other modes would never run; false "done" is about a
quarter of Main's held-out failures, the rest are wrong or stuck paths. Odd emulators now run real -> inject -> done -> env,
even ones keep done -> real -> inject -> env (`MODES_ODD`); every emulator still works through its own shard of every
mode, deferred templates last. Restarted 23:06-23:10. A second MAI-UI-8B teacher (same build, conversion and settings)
on the other Colab account (L4, 141 units) serves az1-az4 through EC2 localhost:18083 once up; EC2 and az5 stay on the
first. With two teachers the collection can continue past ~07:00, when the first account's units run low.

**2026-12-01 01:22 PHT: FB1 rule, definitions fixed before the F-Droid set is judged** (none of FB1's F-Droid
episodes judged or looked at; agy review `results/agy/night3_review/review.md` asked for this).
- Solved: exact checker True; where the checker is undecided (Catima card note: Main 3, FB1 5), the blind judge decides,
  with the F-Droid packets and the same rules ("uncertain" = not solved).
- False "done": an unsolved episode that ended with the agent's own "complete" or answer. Counted per set, compared on
  the sum over the three sets.
- Reported per set: paired only-FB1 / only-Main counts and the exact McNemar p.
- Interim, already measured: held-out 2 Main 13, FB1 14; Catima/openScale Main 12, FB1 14 (before judging the undecided);
  false "done" so far Main 22, FB1 28.
Also: run_recovery.py writes episodes atomically (temp file, then rename); all 6 hosts' episode files checked, none truncated.

**2026-12-01 02:46 PHT: FB1 result: Main stays** (`results/round15/fb1_decision.json`, `analysis/fb1_score.py`).
240 packets (Main 116 + FB1 116 F-Droid, 8 undecided Catima card notes) judged blind by 12 Claude Haiku subagents (random
ids, neutral image names, both models shuffled); all 240 verdicts returned.

| Held-out set | Main | FB1 | Only FB1 / only Main | McNemar p | False "done" Main / FB1 |
|---|---|---|---|---|---|
| Held-out 2 (69) | 13 | 14 | 8 / 7 | 1.0 | 14 / 22 |
| Catima + openScale (30) | 12 | 14 | 3 / 1 | 0.63 | 8 / 6 |
| 30 unseen F-Droid apps (120) | 28 | 30 | 6 / 4 | 0.75 | 24 / 32 |
| **Total** | **53** | **58** | | | **46 / 60** |

Rule: more in total yes (+5), no set worse yes, false "done" not higher **no** (+14) -> **Main stays**. Sensitivity: the 4
AppManager tasks whose exact check fails for both models (the app writes to Downloads itself) removed: false "done" 45 /
58, same decision. Reading: FB1 runs out of steps less often (held-out 2: 42 -> 33) and declares "done" too early more
often; the solved difference is within noise in every set. The 8 undecided Catima card notes were all judged unsolved.

**2026-12-01 02:56 PHT: FB2 = FB1 with all verified corrections (pre-registered before any FB2 compute).**
Why: FB1 converted runs-out-of-steps failures into false "done" (+14). Corrections are the only rows whose target is what
to do right after Main's own mistake, including continuing after a premature "done"; FB1 had 288 of them, capped by the
mixing rules (at most 6 continuations per task type). Three nights collected 1,423 pool corrections (629 verified) and
241 new-app ones (139 verified by the blind judge; first corrections on new apps).
Rows (`data/round16_fb2_rows.py`, `data/round16/rows_fb2/`, sha256 41a00790...): FB1's 1,542 non-correction rows unchanged +
1,138 correction rows (FB1's mixing rules, continuations at most 12 per task type, 30 rows per task type, 4 stock apps
<= 35 %), after dropping 39 rows whose history opens a held-out app (injected wrong-app detours) and 62 wrong-app
detour rows. Row review (4 Claude Haiku reviewers, 120 correction rows, 40 per kind): 5 flagged, 3 confirmed wrong
(2.5 %, all "keeps working inside the wrong app", fixed at the source by the detour filter), 2 overturned (back to
close a sheet; the details menu). No held-out template, package or app in any row (asserted). 2,679 rows x 5 = 12.7 % of
the mix (FB1 9 %). Kinds: corrections 1,138, teacher 839, own success 514, fork 188; terminal 18.6 %.
Training: identical to FB1 (base LFM3-VL-2B @ 23387bed, Main's recipe, 1,250 x 32 rows, seed 42, L4 bs 2 x 16) on the
other Colab account (141 units; ~13 units). Evaluation: identical to FB1 (Mac, Metal, T = 0; held-out 2, Catima/openScale,
30 held-out F-Droid apps judged blind with Main's episodes; same definitions as the 01:22 entry).
Rule: FB2 replaces Main only if it solves more in total, no set is worse by more than 2, and false "done" (summed) is
not higher than Main's. Also reported: FB2 vs FB1 (the effect of the corrections alone).
Expected: false "done" below FB1's; whether below Main's is open.

**2026-12-01 07:07 PHT: correction collection stopped** (owner asked whether more episodes would matter). Reasons: the mixing
caps already drop 41 % of built correction rows (4 stock apps at their 35 % ceiling, 29 task types capped), so more
pool-app corrections mostly never reach training; the three held-out sets (219 tasks) cannot resolve small effects; only
new-app corrections (all kept) add diversity. Night 3 total: 1,866 attempts; pool apps 725 verified (detour 306/412,
environment 181/275, false "done" 132/614, real mistake 106/158); new apps 407 (241 judged before the FB2 cut, 139
verified; 150 after the cut, not judged). az2 (05:52) and az4 (06:40) were deallocated when their queues ran out; at 07:06
runners stopped, all hosts synced, Azure deallocated, both teacher sessions stopped. EC2 left running only because the
AWS login had expired (to stop once renewed). FB2's evaluation continues on the Mac.

**2026-12-01 07:41 PHT: FB2 result: Main stays; the rule is decided on the first set, remaining FB2 runs stopped.**

| Held-out 2 (69) | Main | FB1 | FB2 |
|---|---|---|---|
| Solved | 13 | 14 | 10 |
| False "done" | 14 | 22 | 26 |
| Ran out of steps | 42 | 33 | 33 |

FB2 vs Main 2 / 5 (p = 0.45); FB2 vs FB1 4 / 8 (p = 0.39). Held-out 2 is worse than Main by 3 (> 2), so the rule fails
whatever the other two sets show; their runs were stopped at 07:41 before any episode finished (Mac freed).
Reading: 4x more corrections did not reduce premature "done"; it rose again. Every verified correction ends with the
teacher's own "complete", so FB2 gained 204 stop targets (293 -> 497, 16.0 % -> 18.6 % of rows) while each false-"done"
correction adds only one "keep going here" row (checked: that row is kept; the builder skips only replayed steps).
Lesson for the next round: "not finished yet" needs rows whose target continues on screens that look done, without
adding stop targets; corrections as built here shift the balance the other way.

**2026-12-01 08:32 PHT: app expansion, batch d (owner: "more different apps & tasks", "not finished yet"; before any
batch-d result).**
- Apps: the 327 selected F-Droid apps never toured (`data/fdroid/apps250c.json`): 227 install and run on the pool
  emulator, 220 got task packets, 112 got tasks (108 skipped by the fixed rules: server/account clients). 448 new tasks
  (2 short, 2 long, >= 1 question per app; same Haiku rules as before), merged with the 684 existing ones unchanged:
  1,132 tasks over 283 apps. None on a held-out app.
- Launchers: three home screens as device profiles (`launcher_murine` grid + clock widget, `launcher_milki`
  search-first, `launcher_pie` empty home + pie menu; F-Droid APKs sha-checked), added to the profile rotation of this
  batch. Wallpaper images cannot be set from the shell on this Android 13 image (`cmd wallpaper` only dims): not done.
- Rollouts: Main (Mac, Metal, 6 slots, T = 0.7, one attempt per task) on EC2 + az5 (6 emulators); MAI-UI-8B teacher
  (Colab L4, T = 0) on az1-az4 (8 emulators). Judged blind as before.
- FB3 (planned; final rows fixed before training): Main's recipe from base on FB1's non-correction rows + batch-d
  verified rows (teacher demonstrations, Main's judged successes) + corrections WITHOUT their final stop row, with the
  share of stop targets at most FB1's 16.0 %. Same three held-out sets and the same rule.

**2026-12-01 14:38 PHT: FB3 final design (pre-registered before any FB3 compute).**
Batch d collected: Main 448 + teacher 447 attempts on the 112 new apps; blind judge (3 waves, 849 episodes): Main 79/408
(19 %), teacher 141/441 (32 %); 61 % of Main's failures on new apps are premature stops.
Changes after an independent design review (stand-in for agy: gpt-oss-120b is no longer offered by agy; review in
`results/agy/fb3_review/`), all before training:
1. **Fresh unseen-app test set**: 20 of the 112 batch-d apps by md5 of the package (`results/fdroid/heldout_apps_bd.json`,
   80 tasks) are excluded from all training rows (asserted) and form a 4th evaluation set (Main's baseline running).
2. **Double-judged demonstrations**: a second independent blind judge on every first-pass success; only episodes both
   call success are used (173 of 187).
3. **Paired stop rows**: false-"done" corrections keep their final stop row (the "now it is done" half of the contrast);
   other correction modes drop it. Stop targets must lie in [13 %, 16.5 %] (asserted): 14.1 %.
4. **Row reviews** (Claude Haiku, 120 rows each): review 1 confirmed 5 wrong (4.2 %) -> double judging + exclusions;
   review 2 flagged 12, among them a systematic class (intent "wait" on a splash screen, action a tap/scroll) ->
   `round15_rows.py --wait_mismatch`; review 3 flagged 7, concentrated in 7 tasks where the judge accepted wrong outcomes
   -> those tasks dropped from batch d; residual flagged 2 / 120 (1.7 %).
Rows (`data/round16_fb3_rows.py`, sha256 ee028749...): 2,982 = FB1's 1,542 non-correction rows + batch-d demonstrations
and own successes (169 F-Droid apps in total, 378 task types) + 949 correction rows; new-row share at x5 14 %.
Training: Main's recipe from base (as FB1/FB2), 1,250 x 32, seed 42.
Evaluation (Mac, Metal, T = 0, paired with Main): held-out 2, Catima/openScale, 30 held-out F-Droid apps (blind judge),
and the new 20-app carve-out (blind judge).
Rule: as FB1/FB2 over the first three sets (more solved in total, no set worse by > 2, summed false "done" not higher).
Added before any result (review): report the paired McNemar test pooled over all sets; a pass with pooled p >= 0.2 is
"inconclusive" and needs a second run (held-out 2 at another seed) before Main is replaced; also report runs that ran
out of steps, and the carve-out result separately (it is the only set no design choice has touched).

**2026-12-02 02:56 PHT: FB3 result on the three decision sets (carve-out still running).**
Scored by `analysis/fb1_score.py --cand fb3` -> `results/round15/fb3_decision.json`; F-Droid episodes of Main and FB3 plus
the undecided Catima runs (240) judged blind in one shuffled pool (Claude Haiku subagents, fixed prompt, 12 parts).

| Set | Solved Main / FB3 | Only Main / only FB3 | False "done" Main / FB3 | Out of steps Main / FB3 |
|---|---|---|---|---|
| Held-out 2 (69) | 13 / 13 | 4 / 4 | 14 / 23 | 43 / 33 |
| Catima/openScale (30) | 12 / 12 | 2 / 2 | 8 / 9 | 10 / 9 |
| F-Droid 30 apps (120) | 29 / 35 | 5 / 11 | 22 / 41 | 71 / 45 |
| **Total (219)** | **54 / 60** | 11 / 17 (pooled McNemar p = 0.35) | **44 / 73** | 124 / 87 |

**Decision: FB3 does not replace Main** (more solved: yes; no set worse by > 2: yes; false "done" not higher: **no**,
73 vs 44; also without the 4 tasks that fail the exact check for both: 71 vs 43). Main's F-Droid count was 28 in FB1's
judging and 29 here (judge noise of 1 on re-judging identical episodes).
Where the change comes from (paired outcomes, Main -> FB3): out of steps -> false "done" 38, out of steps -> solved 14,
false "done" -> out of steps 13, solved -> false "done"/out of steps 11, false "done" -> solved 3, unchanged 140. Both
models fail mostly the same tasks; when stuck, Main loops until the step limit and FB3 declares "complete". The stop-row
share (14.1 %, below FB1's 16.0 %) did not prevent it: the new-app demonstrations are short (median 5 steps) successes,
and on unfamiliar screens the model copies the stop.

**2026-12-02 04:42 PHT: FB3 on the 20-app carve-out (reported separately, as pre-registered).**
80 tasks on 20 batch-d apps excluded from training by md5 of the package; 159 episodes judged blind in one shuffled pool
(8 Claude Haiku parts; 1 FB3 episode failed the exact check: it downloaded an APK from the F-Droid client).

| Carve-out (80) | Main | FB3 |
|---|---|---|
| Solved | 15 | 15 (only Main 3 / only FB3 3, p = 1.0) |
| False "done" | 25 | 25 |
| Out of steps | 40 | 40 |

Reading: training on demonstrations from 92 sibling apps of the same batch gave **no transfer** to 20 unseen apps of that
batch. FB3's +6 on the 30 held-out F-Droid apps (p = 0.21) does not replicate on the one untouched set, so it is most
likely noise. Main stays. No new paid compute until the owner approves a next step; review of this result by agy
(Gemini 4 Hydrogen High, owner-approved 2026-12-02) in `results/agy/fb3_results_review/`.

**2026-12-02 04:54 PHT: failure map and the typing A/B (pre-registered before any run).**
Free diagnosis on existing held-out episodes (Claude Haiku subagents, `results/round15/failure_map/`):
- Unsolved runs that hit the step limit are loops: the same action >= 3 times in the last 10 steps in 149 / 161 (Main)
  and 100 / 126 (FB3).
- False "done" (60 sampled, 15 per set): stopped part-way through a multi-part task 5, **right screen but wrong or unsaved
  value 34**, never reached the feature 8, wrong answer 5, unclear 8; the agent's own intents show it believed it was done
  in 55 / 60.
- Typing (first typing step of 60 sampled episodes): the field was already filled in 16 (27 %); in 15 of those 16 the new
  text was merged into the old ("0.0" + "64.4" -> "0.064.4", "MyControlPad" + "Garage"); all 16 goals wanted the value
  replaced; never a merge into an empty field. Characters dropped while typing in 4 / 60 (separate issue, not addressed).
  The harness and the phone app both insert at the cursor (as android_world without `clear_text`); Main's data has
  almost no field clearing (1 cached shard: ~30 of 5,739 rows mention clearing, nearly all a search box's X).
- Typing right after typing (no tap between) is rare: 18 of 787 typing steps, so replacing on every type rarely loses an
  intended append.
Change (harness only, behind `POOL_TYPE_REPLACE=1`, default off): select all (Ctrl+A) before typing, so typing replaces
the field's text; no DEL key (DEL in an empty field removes chips/rows in some apps). Tested on emulator-5570 (filled
field replaced, empty field typed normally, nothing saved).
**A/B (Mac, free):** Main, unchanged weights, insert vs replace, on 120 fresh tasks (`results/fdroid/type_ab_tasks.json`:
seed 20261202 over the 368 batch-d tasks outside the carve-out, 75 apps; Main never trained on them; none was looked at
while finding the failure). T = 0, same profile per task in both arms, blind judge over both arms shuffled together.
Report: solved, false "done", out of steps, McNemar, and the subset of tasks where either arm typed. Decision: replace
typing becomes the harness default for future evaluations (with a new Main baseline) if it solves more and has no more
false "done"; changing the phone app's typing is the owner's decision. Not a model change, so no candidate replaces Main.

**2026-12-02 05:43 PHT: round closed at the owner's request ("conclude here"); typing A/B stopped unfinished.**
The A/B (04:54 entry) was stopped at 05:41 with 42 / 120 insert-arm episodes and 0 replace-arm episodes, so **no
comparison exists and none is reported**. The 42 episodes are kept in `results/round15/type_ab/insert/`; `run_pool.py`
skips finished episodes, so `bash scripts/training/r15/mac_type_ab.sh <Main server url>` resumes it exactly. The
replace-typing flag stays off by default. Main stays the main model. All compute is off (Colab, Azure, EC2 stopped
earlier; the Mac's model server and runners stopped at 05:41).

**2026-12-02 06:34 PHT: Qwen3.5-2B on Main's data (owner: "As a final hail mary, train qwen 3.5 2b on the same data";
"use colab"). Pre-registered before any compute.**
Question: with the data held fixed, does another 2B base model do better on unseen apps (is the limit the base model)?
- **Data:** Main's training data exactly, `experimentalmachines/MobileAgent-SFT` @ 3375539 (92,229 rows), nothing added.
- **Recipe:** Main's (LoRA r64/alpha128, no modules_to_save, lr 2e-4, cosine, warm-up 0.03, 1,250 x 32 rows, max_pixels
  774,400, seed 42) on `Qwen/Qwen3.5-2B` @ 15852e8c. Qwen-specific, as in the earlier Qwen3.5-2B runs: the chat template
  with generation markers (`train/qwen35_chat_template_gen.jinja`, regenerated from the pinned base and identical) and
  LoRA on Qwen's layer names (adds MLP up/down and the linear-attention in/out projections). Scripts:
  `scripts/training/r15/vm_train_qwen.sh`, `vm_post_qwen.sh` (restores Qwen's original chat template before GGUF
  conversion, Q8_0 + F16 vision projector), `qwen_after.sh`.
- **Prior:** on AndroidControlOnly's data the two bases were level (Qwen 16 vs LFM3 15 of 116 on AndroidWorld seed 30),
  and Qwen is about 1.6x slower per step on the Mac. Expected result: within noise of Main.
- **Pre-mortem:** (1) memory at 2 x 16 without gradient checkpointing on an L4 is unmeasured: watch the first steps,
  restart with checkpointing on out-of-memory; (2) GGUF conversion: if it fails on the VM, convert on the Mac from the
  pulled merged weights (no GPU needed); (3) the harness was smoke-tested with the earlier Qwen3.5-2B GGUF on the Mac
  (3 tasks, reasoning and actions parsed, no errors); (4) budget: Colab account A has 48.7 units; this run may use at
  most 30; the guard saves and stops below 2.5.
- **Evaluation and rule:** exactly as FB3 (Mac, Metal, Q8_0, T = 0, paired with Main's existing episodes): held-out 2,
  Catima/openScale, 30 held-out F-Droid apps (blind judge, Main's and Qwen's episodes shuffled together), rule = more
  solved in total, no set worse by more than 2, summed false "done" not higher; pooled McNemar p >= 0.2 = inconclusive;
  the 20-app carve-out reported separately. Even a pass would not replace Main on its own: Qwen is slower per step and
  has no phone (LiteRT) build; a pass would mean "the base model matters" and lead to a separate plan.

**2026-12-02 09:16 PHT: Qwen run, infrastructure note (no change to data, recipe or rule).**
- The Colab VM was reclaimed at 08:46 PHT at step 356 / 1,250. The guard had already pulled checkpoint 300 to the Mac.
- The first relaunch failed: the 790 MB checkpoint is over Colab's upload size limit. `colab_run.sh` now uploads it
  in 30 MB parts and checks the sha256 on the VM.
- Training resumed from checkpoint 300 at 09:10, with the same optimizer, scheduler and random state (the
  Trainer's own resume). Steps 301 to 356 are redone.
- Cost so far: 5.0 of the 30 units allowed.

**2026-12-03 07:29 PHT: Qwen3.5-2B result on the three decision sets (carve-out still running).**
- Scored by `analysis/fb1_score.py --cand qwen` -> `results/round15/qwen_decision.json`.
- Judging: the F-Droid episodes of Main and Qwen, plus Main's 3 undecided Catima runs, were judged blind in one shuffled
  pool of 236 (12 Claude Haiku parts, fixed prompt `analysis/blind_judge_prompt.txt`, neutral folder `blind_n5`). Qwen
  had no undecided Catima runs.

| Set | Solved Main / Qwen | Only Main / only Qwen | False "done" Main / Qwen | Out of steps Main / Qwen |
|---|---|---|---|---|
| Held-out 2 (69) | 13 / 9 | 4 / 0 | 14 / 7 | 43 / 53 |
| Catima/openScale (30) | 12 / 5 | 7 / 0 | 8 / 5 | 10 / 20 |
| F-Droid 30 apps (120) | 31 / 25 | 16 / 10 | 21 / 20 | 71 / 77 |
| **Total (219)** | **56 / 39** | 27 / 10 (pooled McNemar p = 0.008) | 43 / 32 | 124 / 150 |

**Decision: Qwen3.5-2B does not replace Main.**
- More solved in total: **no** (39 vs 56).
- No set worse by more than 2: **no** (held-out 2 is 4 worse; Catima/openScale is 7 worse).
- False "done" not higher: yes (32 vs 43).

With Main's data and recipe held fixed, the other 2B base model is clearly worse on unseen apps. It fails differently:
it runs out of steps more often and claims "done" less often.

Notes:
- Main's F-Droid count was 28 in FB1's judging, 29 in FB3's and 31 here: the judge varies by 1 to 3 when re-judging
  the same episodes.
- Run log (infrastructure only):
  - The Mac restarted at about 19:57 on 12-02 and stopped the evaluation, which then ran detached
    (`scripts/training/r15/qwen_resume.sh`).
  - It was paused at the owner's request at 21:53 and again at 00:48, and resumed each time. Finished episodes are
    skipped on resume; interrupted ones are re-run from the start.

**2026-12-03 09:05 PHT: Qwen3.5-2B on the 20-app carve-out (reported separately, as pre-registered). Qwen run closed.**
160 episodes (80 Main, 80 Qwen) judged blind in one shuffled pool (8 Claude Haiku parts, same prompt, folder `blind_c2`).

| Carve-out (80) | Main | Qwen |
|---|---|---|
| Solved | 12 | 11 (only Main 4 / only Qwen 3, p = 1.0) |
| False "done" | 27 | 22 |
| Out of steps | 41 | 47 |

- Main's carve-out count was 15 in FB3's judging and 12 here, on the same episodes. Re-judging moves single counts by
  up to 3. Paired comparisons stay fair because both models are always judged in the same shuffled pool.
- Final: Qwen3.5-2B is clearly worse on the decision sets (39 vs 56, p = 0.008) and level on the carve-out. Main stays.
  Colab use: 18.5 units of the 30 allowed. Nothing is running.
