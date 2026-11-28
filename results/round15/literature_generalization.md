# Literature check: cross-app generalization, verified data, false "done" (2026-11-29)

This was research only. No code, data or training changed.

- **Sources:** arXiv papers read on 2026-11-29, mostly in their HTML versions. Three parallel readers covered the papers. I then spot-checked the papers the ranking rests on: MobileWeave, AnyAppBench, AndroidReality, AndroidFlux, Infinite-Dreamer and RoTS.
- **Reliability:** every number is the authors' own unless marked. **†** marks an item not fully checked (a number shown only in a figure, or a table whose layout was garbled).
- **Abbreviations:**
  - AW = AndroidWorld, AL = AndroidLab, MW = MobileWorld (our three evaluation suites).
  - SR = success rate.
  - T = training-time (changes the weights); I = inference-time (extra model calls).

## Bottom line

| # | Finding | Strongest evidence |
|---|---|---|
| 1 | Adding more apps and task types transfers to new apps. Adding more rows in the same apps mostly raises scores on those apps | PhoneWorld: in-domain SR 14.2 → 73.3 while AW stays near 46. RL on 12 AW apps gains **+0** on unseen apps for Qwen3-VL-8B. AndroidControl's unseen-app accuracy needs 20–60× more data to reach the same level |
| 2 | The closest published analogue to our setup is **MobileWeave-4B**: full SFT on ~15.4K teacher steps from 18 simulated non-benchmark apps, with one screenshot plus text history | AW 44.0 → 52.9, AL 40.3 → 54.6, MW 9.1 → 22.8 |
| 3 | Teacher labels on the student's own states are the best-supported way to teach recovery. The papers agree on three rules: keep recovery rows at about 25–35% of the mix, supervise only from the handoff on, and keep only continuations that pass the checker | MobileWeave recovery (8B): AW +2.6, AL +5.3, loops −44%. AndroidFlux (4B): mean SR 20.8 → 26.9, but error-only data drops clean starts to 18.5. DAgger at 4B on coding tasks: 27.3, +3.9 over the best baseline |
| 4 | No paper trains a ≤4B GUI policy against false "done" and then reports its false-done rate. Inference-time completion verifiers cut false "done" only a little | VLAA-GUI with frontier models: false DONE 29.1% → 25.2% of tasks. Coati: 8.0% → 5.4% |
| 5 | Open VLM judges err toward false positives. Use them, with guards, only to filter SFT data. Never use them as the RL reward when an exact checker exists | MobileJudgeBench RL: rule reward 36.8, best judge 30.2, Qwen judge 26.4. AgentRewardBench: no judge reaches 70% precision |
| 6 | A change of screen settings costs a 2B agent about 20 points. Randomizing device settings during collection costs almost nothing | AndroidReality: GUI-Owl-1.5-2B 48.7 → 26.3 under perturbations. Appearance augmentation: +4.7 AW at 4B |
| 7 | Many headline small-model numbers are partly in-domain | UI-Voyager-4B falls 53.9 → 28.6 when the same AW goals move to other apps. MAI-UI ran RL on MW apps. Half of MAI-Gym's 2,000 released tasks are MW tasks |

## Corrections to earlier project notes

| Earlier claim | What the paper says |
|---|---|
| MobileJudgeBench's Qwen judge: "85.7% accuracy, but 71 false positives vs 7 false negatives" (`docs/research/training-scale-and-own-attempt-learning.md`) | 85.7 accuracy, precision 82.6, recall 92.5 (Tab 7). The 71 FP / 7 FN split describes the 78 hard cases where at least 4 of 5 judge methods failed (§5.3.2). Overall the judge still makes more false positives than false negatives, about 2.6 to 1 (reader's estimate: ~96 FP vs ~37 FN), not 10 to 1 |
| PhoneWorld: "broadening from 5 to 34 apps moved AW from 61.2 to 71.6" (`docs/research/beating-gui-owl-at-2b-fairly.md`) | The numbers are right, but the 34-app value (71.6) equals Table 2's mix of 26K AW steps plus 10K PhoneWorld steps. The sweep therefore probably had AW data in training (its base mix is not stated). PhoneWorld-only data (36K steps) scores **AW 46.6**, below AW-only data (56.9). Read it as "breadth helps on top of in-domain data", not as clean cross-app evidence |

---

## 1. Which data properties drive cross-app generalization

| Study | Setup | Result | What it means for us |
|---|---|---|---|
| AndroidControl ([2406.03679](https://arxiv.org/abs/2406.03679), 2024) | 15,283 episodes, 833 apps; PaLM-2S LoRA | Step accuracy, high / low level (Tab 5): in-domain 70.8 / 83.2; unseen app 58.5 / 78.5; unseen task 59.6 / 77.3; unseen category 57.4 / 76.8. Episodes needed for 95%: about 1M in-domain vs **about 60M out of domain** (high level) | Out-of-domain accuracy grows 20–60× more slowly with data. More rows in our 9 apps buy little transfer |
| GUIOdyssey ([2406.08451](https://arxiv.org/abs/2406.08451), 2024) | 8,334 episodes, 212 apps | Action-match score: random split 75.8; unseen task 54.4; unseen device 61.2; unseen app 63.0 | Unseen *tasks* hurt more than unseen *apps*, so task-type diversity matters as much as app count |
| AW-Generalization ([2603.07432](https://arxiv.org/abs/2603.07432), 2026) | GRPO on AW splits. Unseen-app split: 12 training apps, 62 templates, 905 instances; 5 test apps, 48 instances | Gain by distance from training (unseen instance / template / app): UI-TARS-7B-SFT +17.5 / +11.1 / +4.2; Qwen3-VL-8B +10.3 / +7.4 / **+0**. Training success keeps rising while test success flattens. Eight examples in the target app recover +22.9 | RL in a few apps overfits to them. The study never varies the number of apps |
| PhoneWorld ([2605.29486](https://arxiv.org/abs/2605.29486), 2026) | SFT of Qwen3.5-9B on 34 mock Chinese consumer apps | At a fixed 10K steps, going from 5 to 34 apps: PhoneWorld 46.7 → 65.0, AW 61.2 → 71.6. Going from 0 to 36K steps: PhoneWorld 14.2 → 73.3, AW stays near 46 | At a fixed budget breadth helps. Depth helps only in-domain (see the correction above) |
| MobileWeave ([2611.23860](https://arxiv.org/abs/2611.23860), 2026) | MobileGym simulator, 18 apps (12306, Alipay, eBay, Reddit, Spotify, X, WeChat, Map, Notes, Settings, …). 2,198 program-built tasks gave 1,332 trajectories (15.4K steps) from a Qwen3.8-27B teacher. Full SFT; input is one screenshot plus up to 30 lines of text history | **4B: AW 44.0 → 52.9, AL 40.3 → 54.6, MW 9.1 → 22.8** (Tab 1). 8B, by task type: atomic only 33.5, composite only 33.8, mixed 38.0† (MobileGym SR). On a split of tasks that need composition: atomic only 9.2 → plus 200 independent composites 40.8 → **plus 200 dependency-linked composites 60.1** (Tab 4) | Same input format as ours, and no eval apps. Chaining subtasks is a skill that has to be trained explicitly |
| AnyAppBench ([2609.34139](https://arxiv.org/abs/2609.34139), 2026) | The same goal run in different apps; 52 apps, 13 agents; evaluation only | Average 46.0 → 32.7 (−13.3) when a goal moves to a new app. The spread across apps is large (SD 20–37 points). Failures shift toward grounding and execution errors | Even strong agents lose about a third of their success on unfamiliar screens |
| B-MoCA ([2404.16660](https://arxiv.org/abs/2404.16660), 2024) | Device configurations varied: icon size and placement, DPI and font, 13 wallpapers, dark theme, locales, phone vs tablet | A behaviour-cloning VLM scored >90% on training configurations and <60% on test configurations. Going from 7 to 35 environments raised one task 23% → 53%, but demos also grew 5×. GPT-4o was hurt most by moved icons and larger DPI; language mattered little | Randomize device settings. The agents tested are old and small |
| AndroidReality ([2608.07775](https://arxiv.org/abs/2608.07775), 2026) | 24 perturbations on AW in three groups. State: font large or small, display size, dark theme, landscape, locale date format, skeleton loading. Action: delays, dropped taps, hangs. Transition: pop-ups, ads, notifications, update prompts | **GUI-Owl-1.5-2B 48.7 → 26.3** (state 50.0 → 27.3, transition 52.3 → 22.7). 4B 43.1 → 29.7; 8B 56.9 → 37.1 (Tab 2). Common errors: retrying a stale coordinate, not noticing a dropped action, engaging with a pop-up, forgetting the goal after a pop-up | Changed settings and pop-ups open a ~20-point gap at 2B |
| Infinite-Dreamer ([2610.05861](https://arxiv.org/abs/2610.05861), 2026) | Qwen3-VL-4B; appearance-only edits (theme, colour, icon restyle; layout kept) | AW Pass@1: real data only 42.67 → real plus augmentation **47.41** (Tab 3). Trained models lost offline AndroidControl box accuracy | The only online evidence for appearance augmentation. Small test set (116 tasks) |
| GUI-Perturbed ([2604.14262](https://arxiv.org/abs/2604.14262), 2026) | Web grounding; UI-TARS-1.5-7B, LoRA r8 | No augmentation improved the average. Going from 6.5K to 25K perturbed samples made things worse | Augmentation alone is not a fix. Mix it with real rows |
| Breaking the Data Barrier ([2504.10127](https://arxiv.org/abs/2504.10127), 2025) | Qwen2-VL-7B mid-trained on non-GUI data | AW 9.0 → 14.4 with math text, 15.3 with multimodal math, 21.2 with a combined mix (Tab 3) | Cheap, but untested at 2B or with LoRA |
| Agentic RL data scaling ([2610.23946](https://arxiv.org/abs/2610.23946), 2026) | Text agents, RL | In all 21 settings, adding environments beats adding tasks, which beats adding trajectories | Direction only: not pixels, not SFT |

**What it means for us**

- Many rows in 9 apps is the "depth" regime, which these studies show stops transferring. Collection hours are better spent adding apps and task types.
- Teach chaining. Build tasks whose subgoals depend on each other (create X, then use X elsewhere), not only one-step changes.
- Extend the planned device profiles (small screen, display size, large font). AndroidReality's state group adds dark theme, landscape and locale date format; B-MoCA adds wallpaper and icon layout. Pop-ups and notifications form a separate group.
- No paper ablates app count at 2B with AW, AL and MW all held out. Our own A/B test would be the first such measurement.

---

## 2. Scaling verified trajectories without a checker per task

### 2a. Generation pipelines

| Pipeline | id, year | How tasks and verification work | Measured gain | Fit for us |
|---|---|---|---|---|
| OS-Genesis | [2412.19723](https://arxiv.org/abs/2412.19723), 2024 | GPT-4o explores, then writes tasks backwards from what happened; a reward model scores each trajectory 1–5 | AW: Qwen2-VL-7B 9.82 (self-instruct) / 6.25 (task-first) → **17.41**; InternVL2-4B 7.14 → 15.18 (Tab 1). Qwen2.5-VL-72B as scorer agrees with GPT-4o at Spearman 0.73 | Yes, with MAI-UI or Qwen. No downstream run with an open scorer |
| NNetNav | [2410.02907](https://arxiv.org/abs/2410.02907), 2024 | Llama-3.1-70B does every role and prunes exploration every 4 steps | Controlled comparison on WebArena: instruction-first SFT 4.2 vs **7.2** (Tab 4) | The only pipeline that is open end to end. Web only |
| Learn-by-Interact | [2501.10893](https://arxiv.org/abs/2501.10893), 2025 | Tasks rebuilt backwards from trajectories; a committee of closed models filters them | WebArena 10.2 → 24.2; OSWorld 5.4 → 11.7 (Tab 3) | Idea only |
| Explorer / AgentTrek / AgentSynth | [2502.11357](https://arxiv.org/abs/2502.11357), [2412.09605](https://arxiv.org/abs/2412.09605), [2506.14205](https://arxiv.org/abs/2506.14205), 2025 | GPT-4-class judges | Judge-human agreement 81%, 84% and 88%. Explorer: 14% false successes; AgentSynth: accepts 12% of near-misses | Shows how lenient judges are |
| MAI-UI | [2512.22047](https://arxiv.org/abs/2512.22047), 2025 | Seed tasks expanded; human and agent trajectories. A judge at trajectory and step level keeps the **longest correct prefix** of failed runs; rejection sampling repeats | No pipeline ablation. The RL verifier agrees with humans 83% of the time | Yes: prefix-keeping fits our pool |
| GUI-Owl / Mobile-Agent-v3 | [2508.15144](https://arxiv.org/abs/2508.15144), 2025 | A step critic plus text and multimodal trajectory critics; both must pass | Critic accuracy not reported | Partly |
| UI-TARS-2 | [2509.02544](https://arxiv.org/abs/2509.02544), 2025 | "Data flywheel": accepted samples go to SFT, rejected ones to continued pre-training | Reward-model F1 83.8 with a "relatively high false positive rate"; no flywheel ablation | Concept only |
| UI-Venus-2 | [2609.00028](https://arxiv.org/abs/2609.00028), 2026 | Trajectories labelled completed / partial / infeasible / failed; steps labelled correct / exploratory / ineffective / incorrect; several voting judges | No judge accuracy, no ablation | Label scheme only |
| UI-Genie | [2505.21496](https://arxiv.org/abs/2505.21496), 2025 | One 7B reward model scores steps and outcomes. It is trained on rule-checked data plus deliberately broken trajectories | Outcome F1 82.1 vs Qwen2.5-VL-72B 67.6 vs GPT-4o 66.7 | The recipe fits us; its data comes from AL |
| MobileForge | [2606.19930](https://arxiv.org/abs/2606.19930), 2026 | 3,249 tasks from exploring 20 AW apps; critic is Gemini or Qwen3-VL-8B | Qwen critic accuracy / precision / recall 77.0 / 72.8 / 84.7 vs Gemini 89.8 / 90.1 / 92.8 (n=400). Gain from 200 tasks: AW +5 (Qwen critic) vs +8 (Gemini) of 116 tasks; MW +2 vs +6 | A weaker open critic keeps part of the gain. The AW gains are in-domain |
| ZeroGUI | [2505.23762](https://arxiv.org/abs/2505.23762), 2025 | GPT-4o writes tasks; a local Qwen2.5-VL-32B judges (4 samples that must agree) | Judge precision / recall (Tab 3b): last frame only 47.5 / 40.4; all frames 53.7 / 61.7; with the agent's own reply 44.3 / 74.5; with voting 61.5 / 51.1 | The judge design fits us. It trains on AL apps |
| Qwen-UI-Agent | [2607.28227](https://arxiv.org/abs/2607.28227), 2026 | An "AutoResearch-style, agent-driven data flywheel": agents build tasks, environments and verifiers, diagnose failures and plan the next round | **No loop ablation.** SFT data filtered by a step judge is "comparable to or better than" whole trajectories picked by executable verifiers (no numbers). RL uses executable verifiers | Only the architecture is reusable. MAI-UI itself says "self-evolving"; "AutoResearch" appears only here |

### 2b. How accurate open VLM judges are

| Study | id | Key numbers | Lesson |
|---|---|---|---|
| MobileJudgeBench | [2608.11434](https://arxiv.org/abs/2608.11434) | Qwen2.5-VL-72B: 85.7 accuracy, precision 82.6, recall 92.5. RL on 553 easy AW instances: **rule reward 36.8**, GPT-5-mini judge 30.2, GPT-5.2 27.9, Qwen 26.4. Qwen false positives come from violated constraints (27), partial completion (27) and surface UI matches (17) | Even good judges make worse RL rewards than rules |
| AgentRewardBench | [2504.08942](https://arxiv.org/abs/2504.08942) | Rule checks: precision 83.8, recall 55.9. Qwen2.5-VL: 64.3 / 89.8. Llama-3.3-70B: 67.7 / 79.0. No judge exceeds 70% precision | Judges are lenient |
| Self-report leakage | [2610.29609](https://arxiv.org/abs/2610.29609) | Hiding the agent's own success claim from the judge raises recall of false claims from 0.23 to 0.49 (Qwen3.5-35B-A3B). A structured auditor that never sees the claim reaches F1 0.75 | Never show the judge the claim "done" |
| Interactive Reward Agent | [2607.25904](https://arxiv.org/abs/2607.25904) | The judge proposes completion conditions, then checks them with tools. Qwen3.6-35B-A3B: 85.0 accuracy, 16 FP / 32 FN; best passive judge 78.8 (9 FP / 59 FN). Costs about 26K tokens per trajectory vs about 3K for a passive judge | Active state probes help, and adb can do them |
| VeriCUA | [2610.40578](https://arxiv.org/abs/2610.40578) | Online AW: false positive rate 7.7% vs 15.4% for a plain VLM judge (Gemini-3-flash). 150–378K tokens per trajectory | Method only; closed and expensive |
| False success (text agents) | [2606.09863](https://arxiv.org/abs/2606.09863) | LLM judges reach AUROC ≤ 0.65 at spotting false success claims. Small trained detectors reach 0.83–0.95 | A cheap, calibrated detector can beat a big judge |

### 2c. Filtering by step vs by outcome

| Study | id | Key numbers |
|---|---|---|
| WebSTAR | [2512.10962](https://arxiv.org/abs/2512.10962) | 7B, WebVoyager Pass@1: every step of successful trajectories 27.0; only the steps an o4-mini grader marked correct **38.4**; an open 7B step grader 35.4 (Tab 7) |
| GUI-Shepherd | [2509.23738](https://arxiv.org/abs/2509.23738) | AW PPO: base 32.8, outcome reward 37.0, **step reward 40.5**. Label quality matters: 86% accurate labels → 33.6, 98% → 36.2 |
| GUI-PRA | [2509.23263](https://arxiv.org/abs/2509.23263) | Qwen3-VL-8B best-of-N on AW: 47.6 → 49.6 with a plain step scorer, 54.7 with criteria and zoom tools. At 7B the plain step scorer was *below* the base |
| ProgRM | [2505.18121](https://arxiv.org/abs/2505.18121) | Reward accuracy: outcome model 73.3 (false-positive rate 22.0) vs progress model 90.7–94.0 |
| MobileForge filter | [2606.19930](https://arxiv.org/abs/2606.19930) | Dropping tasks the model already masters made no difference beyond noise |

**What it means for us**

- **Hindsight relabelling with the state diff as the verifier.** No paper does exactly this on Android; it is our proposal, built from OS-Genesis, Learn-by-Interact and MobileWeave.
  1. MAI-UI-8B explores a new app with loose goals.
  2. Dump app state (SQLite, settings, files) before and after.
  3. An open model writes the instruction from the diff plus the screenshots.
  4. Reset, and let a fresh teacher run attempt that instruction.
  5. Accept only if the same diff results and nothing else changes.

  The check is then exact and enforces "only the requested change" by construction, with one checker per app instead of one per task.
- **If an open judge is used** (for answer tasks, or as a second filter):
  - Hide the agent's claim and thoughts from it.
  - Show it all frames, not only the last one.
  - Require k-of-n agreement.
  - Add adb state probes.
  - First measure its precision on pool episodes that our exact checkers already labelled.
- **Keep the longest correct prefix** of failed teacher runs (as MAI-UI does), not just whole successes.
- **Judges must not become the RL reward.** Our exact checkers are worth more than any judge for RL.

---

## 3. Realistic app categories: training environments outside AW, AL and MW

**App lists checked:** AW's task list; AL (Tab 4 of [2410.24024](https://arxiv.org/abs/2410.24024); its Android-Instruct training data comes from the same 9 eval apps); MW (Tab 8 of [2512.19432](https://arxiv.org/abs/2512.19432)).

**MW's named apps:**
- Fossify Calendar, Camera, Chrome, Clock, Contacts, Docreader
- Files, Gallery, Mail (a Gmail clone), Google Map
- Mastodon, Mattermost, Messages, Settings, Taodian/Mall4Uni

The paper says 20 apps, so 5 are unnamed.

| Environment | id | Categories | Release, footprint, verification | Fit and overlap |
|---|---|---|---|---|
| **MobileGym** | [2605.26114](https://arxiv.org/abs/2605.26114), 2026 | 12 everyday-app clones: WeChat, RedNote, Alipay, Bilibili, Maps, 12306, WeRead, Spotify, Reddit, X, Tencent Meeting, eBay. Plus 16 system clones. 160 training and 256 test templates | Code Apache-2.0; **data CC BY-NC 4.0**. About 400 MB RAM and 3 s start per instance; runs in a browser. Deterministic judge over the app's JSON state | **Best fit.** Drop the system clones (Settings, Contacts, SMS, Calendar, Clock, Files, Gallery): they mirror MW apps and our own. Maps and Tencent Meeting mirror MW's Google Map and AL's Zoom in category |
| MobileGym++ (OpenMobile-2) | [2610.14157](https://arxiv.org/abs/2610.14157), 2026 | 35 more apps: shopping 7, productivity 9 (Mail, Slack, …), lifestyle 8, entertainment 5, travel 3, social 2 | Code Apache-2.0; data licence unverified. Checker diffs the app state; no LLM involved | The environment is usable. **Its SFT data covers AW apps: do not import it.** Mail, Slack and Taobao mirror MW's Mail, Mattermost and Taodian in category |
| MAI-Gym novel apps | [2610.20939](https://arxiv.org/abs/2610.20939), 2026 | 42 new HTML5 apps and 7 clones | MIT; 837 tasks for the new apps; verifiers are code | **Its "2,000 verified tasks" are 1,000 MW plus 1,000 OSWorld tasks: exclude them.** Clone release unverified |
| AppSim-Bench | [2609.07712](https://arxiv.org/abs/2609.07712), 2026 | 17 simulated APKs (Booking, Ctrip, JD, Amazon, YouTube, Uber Eats, …) | No licence file; built for evaluation; outcome checks on backend data | Contains Zoom, an AL app |
| GMA | [2608.27477](https://arxiv.org/abs/2608.27477), 2026 | 7 open-source APKs with self-hosted backends: Matrix chat, music, food, a mall, travel | No licence file; checks read app state through adapters | Reported to contain Mattermost and Mastodon (MW): strip them† |
| WebArena / WebArena-Verified / VisualWebArena | [2307.13854](https://arxiv.org/abs/2307.13854), [2401.13649](https://arxiv.org/abs/2401.13649) | Shop, forum, GitLab, wiki, map, classifieds | Checks match strings or the URL, or run a program over the page content. Original fuzzy checks call GPT-4; Verified is deterministic. Disk footprint is large (reported near 1 TB with map data†) | **No paper runs them from mobile Chrome.** Chrome is already one of our apps; dedupe the tasks against MW's Chrome tasks |
| TheAgentCompany | [2412.14161](https://arxiv.org/abs/2412.14161), 2024 | RocketChat, GitLab, ownCloud, Plane | MIT, at least 30 GB. Checkpoints via API, but 29% of tasks use an LLM judge, and the simulated colleagues use Claude | Workplace apps; the LLM parts would need local models |
| AppWorld / WebShop | [2407.18901](https://arxiv.org/abs/2407.18901), [2207.01206](https://arxiv.org/abs/2207.01206) | 9 apps through APIs / one shop | Unit tests on database diffs that also check collateral damage / reward function | No GUI / unrealistic UI |
| Android email client with a local mail server | — | — | No paper found | New work; MW's Mail is the same category |

**What it means for us**

- MobileGym-style apps fill the categories we lack (shopping, social, travel, video, chat) with deterministic checks, without emulators and in parallel. It is the environment MobileWeave used.
- **Licence:** the data is CC BY-NC and our models are published on HF. Generating our own rollouts with our own task programs on the Apache-2.0 code avoids most of the question; confirm which files are NC first.
- **Simulator results overstate real-app results:**
  - MAI-Gym: the gap between the train-ticket clone and the real app widened from 7.7 to 25.0 points during RL. On a real phone the RL still raised success from 28.8 to 48.1.
  - MobileGym: the 95% real-device retention comes from a 59-task subset chosen because those tasks gained in simulation.
  - Trace2World ([2610.30792](https://arxiv.org/abs/2610.30792)): environments validated against real traces kept 94.0% of the gain on real devices; self-validated ones kept 54.7%.
  - So always test simulator-trained checkpoints on real Android pool apps.

---

## 4. Fixing premature "done" and teaching recovery

| Method | id | T/I | Model | Measured effect | For our LoRA 2B |
|---|---|---|---|---|---|
| **MobileWeave recovery** | [2611.23860](https://arxiv.org/abs/2611.23860) | T | 4B / 8B, full SFT | Trigger: the policy repeats an action or a short cycle while the screen stays the same (grayscale, top 4% cropped, 216×480, pixel threshold). The teacher (a closed model) takes **one** action, then control returns; at most 3 interventions per episode. Only episodes that pass the checker are kept. Steps before the first intervention and steps inside loops are masked. 1,008 recovery steps at 4B, 25% of the mix. 8B: AW 53.4 → 56.0, AL 59.2 → 64.5, loops −44% / −31% (Tab 3) | **The closest recipe to ours.** It triggers on stalls, not on false "done" |
| **AndroidFlux** | [2610.34384](https://arxiv.org/abs/2610.34384) | T | Qwen3-VL-4B, LoRA offline GRPO, 2.4K samples | Error-state data only: clean start 20.0 → **18.5**, recovery 21.5 → 30.8. A mix of 40% ordinary, 35% at the error and 25% one step before it: clean 27.7, recovery 26.2 (Tab 6) | Recovery-only data hurts normal runs; mix it in. Its data comes from AW, so do not use it |
| OpenMobile error intervention | [2604.15093](https://arxiv.org/abs/2604.15093) | T | 7B | AW 48.3 vs 44.8 for pure expert distillation | Same idea as ours |
| DAgger revisited | [2605.12913](https://arxiv.org/abs/2605.12913) | T | 4B / 8B student, coding agent | SWE-bench Verified: 4B 27.3, +3.9 over the best SFT/RL baseline | Direct support for teacher labels on student states |
| TA-OPSD | [2611.19925](https://arxiv.org/abs/2611.19925) | T | Qwen3 1.7B / 4B / 8B, math | Trains the student's stop-vs-continue decision toward the teacher's: premature stops 12.8% → 3.1% at 1.7B (Fig 3a, reader-reported†) | The same mechanism as our post-"done" continuations |
| LiteSearch-VL | [2608.29357](https://arxiv.org/abs/2608.29357) | T | Qwen3-VL 2B / 4B, LoRA, step-DPO; one negative type is "premature answer" | Macro Pass@1: 2B 28.4 → 29.4; 4B 29.0 → 30.8. DPO with β=0.1 collapsed the 2B, so they used 0.3 | At 2B, DPO is a small refinement on top of SFT |
| VeriGUI | [2604.05477](https://arxiv.org/abs/2604.05477) | T | 3B | 30% synthetic no-effect rows: recovery 29.7 → 45.5, step SR −0.9. 50% rows hurt | Cap the recovery share |
| RoTS | [2605.29447](https://arxiv.org/abs/2605.29447) | T | 7B, OSWorld | A 10% share of reflection data was best; 30% was "worse than without" (Fig 4 only†) | The best share differs by setup, so test two levels |
| VLAA-GUI | [2604.21375](https://arxiv.org/abs/2604.21375) | I | Frontier models | Completion gate plus a judge on every "done": false DONE 105 → 91 of 361 tasks (29.1% → 25.2%), SR 68.8 → 71.7 (Sonnet 4.6). False DONE was still >86% of failures | Even frontier verifiers remove few false "done"s |
| Coati | [2611.02644](https://arxiv.org/abs/2611.02644) | I | Gemini 3.8 Flash | Audits each "done" claim against evidence recorded on the phone: false completions 8.0% → 5.4% | A model-free "done" audit is possible. It is a harness change, reported separately |
| ScopeAct | [2609.30186](https://arxiv.org/abs/2609.30186) | I | Frontier | Removing the final review drops AW 81.0 → 64.7 | Final checking matters, but needs a big model |
| SmartSnap | [2512.22322](https://arxiv.org/abs/2512.22322) | T | 8B / 32B | The agent submits evidence screenshots with its "done". AL: 10.1 → 26.8 (SFT) → 36.2 (RL). No false-done metric | "Cite the proving screen" can be trained with SFT. Trained on AL |
| V-Droid | [2503.15937](https://arxiv.org/abs/2503.15937) | I | 8B verifier | Pairwise training 47.4 vs an SFT selector 35.8 at equal data | Pairs teach discrimination |
| VIGIL | [2605.08747](https://arxiv.org/abs/2605.08747) | Eval | 20 models (embodied) | Models with similar world-state completion differ by up to 19.7 points in correct termination | **Score the final state and the "done" decision separately** |

**What it means for us**

- Our "teacher continues from the screen where Main wrongly said done" is the DAgger / TA-OPSD pattern. It is the best-supported lever for our largest failure mode.
- **Data rules from the papers:**
  - Keep only continuations that pass the checker.
  - Supervise only the teacher's actions and the student's later steps that do not loop; mask everything before the handoff.
  - Keep recovery rows at about 25–35% of the mix, with ordinary rows and rows from one step before the error (AndroidFlux).
  - Short interventions (one action, then hand back) keep later states on-policy (MobileWeave).
- **Contrastive signal for free:** a row on the screen where Main said "done" whose target is the teacher's next action is the "not done yet" example. It needs no extra screens.
- **Report four outcomes per episode** from the pool checkers:
  - Correct state and "done" (success).
  - Wrong state and "done" (false done).
  - Correct state, never said "done" (drift or out of steps).
  - Wrong state, never said "done".

  Also report the false-done share of all tasks (the VLAA-GUI metric). No ≤4B paper reports this, so our numbers would be new.

---

## 5. What most improved small (≤4B) GUI agents

| Model | id | Recipe | Scores | Data in or out of domain |
|---|---|---|---|---|
| GUI-Owl-1.5-2B / 4B | [2602.16855](https://arxiv.org/abs/2602.16855) | Qwen3-VL; synthetic-data flywheel, virtual environments, online RL (unclear whether applied at 2B and 4B) | AW 67.9 / 69.8; MW 31.3 / 32.3. AndroidReality clean rerun: 48.7 / 43.1 | Whether AW was excluded is not stated |
| UI-Venus-1.5-2B | [2602.09082](https://arxiv.org/abs/2602.09082) | ~10B-token mid-training → offline GRPO → online GRPO on a device farm → model merge | AW 39.0 → 45.3 (offline RL) → **59.8 (online RL)** → 55.6 released after the merge (Tab 7); AL 36.2 | The cleanest 2B stage ablation |
| MAI-UI-2B | [2512.22047](https://arxiv.org/abs/2512.22047) | Self-evolving SFT, then online GRPO across 35+ self-hosted apps | AW 45.1 → 49.1 | Its RL apps include Mattermost, Mastodon and Mall4Uni, so its **MW scores are in-domain** |
| **MobileWeave-4B** | [2611.23860](https://arxiv.org/abs/2611.23860) | Full SFT on 15.4K teacher steps plus 1K recovery steps in MobileGym; no RL | AW 52.9, AL 54.6, MW 22.8 | **Out of domain. The fair reference for us** |
| Infinite-Actor-2B / 4B | [2610.05861](https://arxiv.org/abs/2610.05861) | SFT only, on trajectories synthesized by an image-editing world model | 2B: AW 22.6 → 31.6, MW 5.9 → 10.5; but AndroidControl easy step SR 72.1 → 61.1 | Offline and online scores moved in opposite directions |
| PhoneBuddy-4B | [2606.23049](https://arxiv.org/abs/2606.23049) | 950,758 SFT steps → 50-step online RL on real phones plus mock apps | AW 60.3 → 77.2 → 83.2 | AW exclusion not stated; the companion PhoneWorld paper's SFT includes AW |
| Step-GUI-4B | [2512.15431](https://arxiv.org/abs/2512.15431) | 11.2M mid-training + 1.67M cold-start samples; self-evolving loop; GRPO with hints | AW 63.9 Pass@1 | Data far beyond our scale |
| Holo2-4B | HF model card | Qwen3-VL-4B-Thinking; SFT plus online GRPO | AW 64.6 vs base 45.7 | Undisclosed |
| OpenPhone-3B | [2510.22009](https://arxiv.org/abs/2510.22009) | SFT distilled from Gemini-2.5-Pro, then GRPO | AL: base 2.2, SFT 7.2, GRPO only 8.7, **SFT+GRPO 15.2** | RL needs an SFT start |
| Environment-completeness study | [2611.23946](https://arxiv.org/abs/2611.23946) | Qwen3-VL-4B, online GSPO in MobileGym | 38.7 → 51.6; a reward that accepts only one reference path costs −10.5 | The reward must accept every valid path |
| BlueLM-GUI | [2609.12394](https://arxiv.org/abs/2609.12394) | 35B MoE with 3B active | Own benchmark: SFT 74.9, + offline RL 73.9, + online RL 82.0 | Offline RL added nothing |
| No online AW number found | — | InfiGUI-R1-3B (AndroidControl only), AgentCPM-GUI (8B only), UI-TARS-2B, TongUI-3B, Smol2Operator | — | — |

**What it means for us**

- The biggest ≤4B jumps came from **online RL on large private environment pools**: +14.5 (UI-Venus-2B), +16.9 to +22.9 (PhoneBuddy-4B), +4.0 (MAI-UI-2B). We cannot afford that, and its transfer to unseen apps is small (+0 to +4 in AW-Generalization).
- The best open SFT-only result without AW data is MobileWeave-4B at **AW 52.9**: small, diverse, verified, composite data, plus recovery rows.
- The test harness alone moves the same base model by about 14 points: Qwen3-VL-2B scores AW 36.4 in MAI-UI's table and 22.6 in Infinite-Dreamer's. Compare deltas only within one harness.

---

## 6. Pitfalls

| Pitfall | Evidence | Guard in our setup |
|---|---|---|
| Training on the eval apps or templates, often unstated | **UI-Voyager-4B 53.9 → 28.6 (−25.3)** when AW-derived goals move to other apps, against an average drop of −13.3. Its drop on new templates is only −4.1, from a low 23.2 ([AnyAppBench](https://arxiv.org/abs/2609.34139)). Other in-domain cases: MAI-UI RL on MW apps; MAI-Gym's released tasks (half MW); OpenMobile-2's SFT data (AW apps); AL's Android-Instruct (its own eval apps); MobileForge (20 AW apps); SmartSnap, UI-Genie and ZeroGUI (AL apps); PhoneWorld's AW number (AW data in the mix) | Keep a package ledger for every external dataset. Dedupe task text against the AW, AL and MW tasks (n-grams plus embeddings). Never import MAI-Gym tasks, OpenMobile-2 SFT data or AnyAppBench templates |
| Harness differences | Qwen3-VL-2B: AW 36.4 vs 22.6 in two papers. GUI-Owl-1.5-2B: 67.9 in its own harness, 48.7 in a clean rerun, 23/116 in our on-device harness | Compare within one pinned harness |
| Benchmark and checker flaws | MAPLE ([2611.01351](https://arxiv.org/abs/2611.01351)) flags 13 of 116 AW tasks as flawed (string-matching validators, app bugs). ABC ([2507.02825](https://arxiv.org/abs/2507.02825)): flaws mis-estimate scores by up to 100% relative. AndroidControl-Curated ([2510.18488](https://arxiv.org/abs/2510.18488)): ambiguities and factual errors in AC, a dataset we replay | Keep the AW dispute ledger. Expect label noise in the replay half |
| Checker blind spots, or checkers that are too strict | AppWorld accepts a duplicated non-idempotent write (an extra record). WorkArena passed 21 of 23 confirmed wrong extra-field effects (NeurIPS 2026 workshop, [OpenReview uR6EWsGE48](https://openreview.net/forum?id=uR6EWsGE48)). A reward that accepts only one reference path costs −10.5 at 4B ([2611.23946](https://arxiv.org/abs/2611.23946)) | Our "only the requested change" rule catches duplicates. Also make sure checkers accept every valid end state, and whitelist harmless side effects such as timestamps and recents lists |
| Lenient judges | No judge above 70% precision (AgentRewardBench). Explorer's verifier: 14% false successes. AgentSynth accepts 12% of near-misses. The judge's recall of false claims doubles when the claim is hidden. LLM judges score AUROC ≤ 0.65 at spotting false success | Hide the claim, measure precision against our checkers, and audit a sample with Claude subagents |
| Training success rises while eval stalls | AW-Generalization; PhoneWorld's in-domain vs AW numbers | Hold out 2–3 pool apps that are never trained on, and select checkpoints on them |
| Simulator results overstate real-app results | MAI-Gym's clone-to-real gap widened from 7.7 to 25.0. MobileGym's retention comes from a hand-picked subset. Self-validated Trace2World environments kept only 54.7% of the gain | Test simulator-trained checkpoints on real Android apps |
| Offline metrics disagree with online results | Infinite-Actor-2B: AW +9 while AC step SR fell 11 points. GUI-Libra: offline step metrics are weak predictors | Select on online pool and dev results |
| Synthetic tasks that are too easy (atomic only) | MobileWeave: atomic-only training scores 9.2 on the composition split, vs 60.1 with dependency-linked composites | Generate composite tasks |
| Too much recovery or negative data | AndroidFlux error-only data: 18.5 vs base 20.0 on clean starts. VeriGUI 50% rows hurt. RoTS: 30% worse than none† | Cap recovery rows at 25–35% and test two levels |

---

## What would most improve a 2B agent like ours next, per unit of compute

Ranked by expected gain on AW, AL and MW per GPU-hour and per engineering day. The ranking is my judgment; each item lists the evidence it rests on. Emulator hours are the resource we have most of.

### 1. Make teacher continuations from the agent's own false "done" and stall states the main new data

- **Evidence:**
  - MobileWeave recovery, 8B: AW +2.6, AL +5.3, loops −44%.
  - AndroidFlux, 4B LoRA: mean SR 20.8 → 26.9, but error-only data hurts.
  - DAgger at 4B: +3.9 over the best SFT/RL baseline.
  - OpenMobile, 7B: 48.3 vs 44.8.
  - TA-OPSD, 1.7B: premature stops 12.8% → 3.1%.
  - Together they target our 57% false-done and 43% out-of-steps failures directly.
- **How:**
  1. Run the 2B on pool tasks under the device profiles.
  2. Hand control to MAI-UI-8B when the checker shows a false "done", or when the stall detector fires (repeated action on an unchanged screen; reuse MobileWeave's crop-and-threshold rule).
  3. Prefer short handoffs (1–3 teacher actions, then the 2B again) so that later states stay on-policy.
  4. Keep only episodes that pass the checker.
  5. Supervise the teacher's actions and the 2B's later steps that do not loop; mask the prefix.
  6. Mix about 25–30% recovery rows with ordinary teacher rows and rows from one step before the error.
- **Measure:** the four-outcome split from section 4 (false-done share of all tasks, out-of-steps share).
- **Cost:** emulator-bound. GPU time is only the teacher's handoff steps and one SFT run.

### 2. Add simulated apps for the missing categories (MobileGym; MobileGym++ or MAI-Gym's new apps as extras)

- **Evidence:**
  - MobileWeave-4B gained AW +8.9, AL +14.3, MW +13.7 from ~15.4K verified steps in 18 non-benchmark apps, with our input format (one screenshot plus text history).
  - MobileGym GRPO at 4B: +12.8 in the simulator.
  - Discount for the simulator-to-real gap (section 3).
- **How:**
  1. Host the Apache-2.0 MobileGym code in headless Chromium at our screen size, or full-screen in emulator Chrome if screenshots must look like Android. About 400 MB per instance and no emulator, so many can run in parallel.
  2. Map our JSON actions to touch events.
  3. Drop the system clones.
  4. Write tasks as programs (atomic plus dependency-linked composites).
  5. Collect with MAI-UI-8B and keep only runs that pass the deterministic JSON judge.
  6. Pilot about 50 tasks first to measure the teacher's success rate.
- **Cost:** CPU/RAM plus teacher inference.
- **Risks:** the NC data licence, non-Android visuals, and the unknown success rate of the 8B teacher in these apps.

### 3. More real offline apps, with tasks written as programs and one checker per app

- **Evidence:**
  - Breadth beats depth: AndroidControl's out-of-domain scaling, GUIOdyssey, AW-Generalization (+0 on unseen apps), PhoneWorld at a fixed budget, and the RL scaling exponents.
  - Composition is learnable: MobileWeave 9.2 → 40.8 → 60.1.
- **How:**
  1. For each candidate app in `results/round15/pool/candidate_apps.md` (AnkiDroid, Simple Time Tracker, MedTimer, Cavity, …), list typed capabilities, each with an SQLite/Room query: create deck, add note, tag note, and so on.
  2. Compose tasks by chaining capabilities with value dependencies.
  3. Derive both the instruction and the expected state diff from the same program. The checker is "this diff and nothing else".
  4. Hold out 2–3 apps entirely as an unseen-app dev set.
- **Cost:** a few engineering hours per app plus emulator time; almost no GPU.

### 4. Hindsight relabelling, verified by the exact state diff, to multiply tasks inside each new app

- **Evidence:**
  - OS-Genesis: AW 9.82 → 17.41 at 7B and 7.14 → 15.18 at 4B.
  - NNetNav, open models only: 4.2 → 7.2.
  - Step-level filtering: WebSTAR 27.0 → 38.4; MAI-UI keeps the longest correct prefix.
  - Judge weakness (MobileJudgeBench, AgentRewardBench) argues for an exact diff over a judge.
- **How:**
  1. MAI-UI-8B explores with loose goals.
  2. Dump state before and after.
  3. A local open model writes the instruction from the diff and the screenshots.
  4. Reset, let the teacher re-run the instruction, and accept only an identical diff.
  5. Claude subagents audit a sample of instructions for ambiguity.
- **Where an open judge is still needed** (answer tasks): hide the claim, show all frames, require k-of-n agreement, and calibrate on checker-labelled pool episodes.
- **Cost:** emulator time plus local LLM inference.

### 5. Randomize device settings and inject perturbations in every collection run

- **Evidence:**
  - AndroidReality: GUI-Owl-1.5-2B −22.4 under perturbations.
  - B-MoCA: >90% on training configurations vs <60% on test configurations.
  - Infinite-Dreamer: +4.7 AW at 4B.
  - Counter-evidence: GUI-Perturbed found perturbation-only data hurt.
- **How:** sample per attempt, in addition to the existing profiles:
  - Dark theme (`cmd uimode night yes`).
  - Font scale (`settings put system font_scale`).
  - Density and size (`wm density`, `wm size`).
  - Locale and date format.
  - Wallpaper and launcher.
  - Posted notifications, permission or update dialogs, and occasional input delays.

  Keep most rows at default settings. Score "dismiss and resume" as part of the task.
- **Cost:** nearly zero.
- **Expected gain:** AW is evaluated at default settings, so the benchmark gain is uncertain. The payoff is robustness and gains on MW and real devices.

### 6. A short preference pass on the false-"done" pairs, after the SFT run

- **Evidence:**
  - LiteSearch-VL, LoRA: 2B +1.0, 4B +1.8; DPO with β=0.1 collapsed the 2B.
  - Agentic-DPO, 2B: 0% without an SFT warm-up and −14 to −18 points without an SFT anchor (earlier project notes).
  - V-Droid: pairwise training 47.4 vs an SFT selector 35.8 at equal data.
- **How:**
  1. Take screens where the 2B said "done" and the checker says incomplete.
  2. Chosen = the teacher's next action; rejected = "done".
  3. Run DPO with β ≥ 0.3 and an SFT anchor (about 0.5), from the SFT checkpoint, for a few hundred updates.
  4. Keep it only if the pool's false-done share falls without a rise in out-of-steps failures.
- **Cost:** one short GPU run on pairs we already collect.
- **Expected gain:** small.

### Not in the top 6, and why

| Option | Reason |
|---|---|
| Online RL on the pool | It gave the largest ≤4B gains (+4 to +23), but needs 32–512 parallel environments, and its transfer to unseen apps is +0 to +4 (AW-Generalization). Revisit when budget allows; the exact checkers are already the right reward |
| Open VLM judge as the RL reward | Worse than rule rewards (36.8 vs 26.4–30.2) |
| Inference-time "done" verifier | Small cuts (Coati 8.0% → 5.4%; VLAA-GUI 29.1% → 25.2%) and an extra model call on the phone. A harness change, to be reported apart from model gains |
| Mid-training on math or chart data | Evidence is at 7B only (AW 9.0 → 21.2); untested with LoRA at 2B |
| WebArena sites through mobile Chrome | Nobody has tested it; large footprint. MobileGym covers the same categories more cheaply |
| Image-editing world-model augmentation | Needs FLUX and large VLMs; device-setting randomization gets part of the effect for free |
