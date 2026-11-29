# Independent reviews (agy), 2026-11-30 03:21 PHT: what we are doing wrong, biggest levers

Prompt: `agy_levers_prompt.txt` (same folder). Two models, independently, no access to the repo.

## Gemini 4 Hydrogen (xhigh)

(A) WHAT YOU ARE DOING WRONG THAT YOU DO NOT KNOW YET

1. Blindly pivoting before evaluating Candidate C and diagnosing 0.311 SOP.
Candidate C fixed near-duplicates, app skew, and dropped typing/toggle steps, yet its pool gate and AW scores are pending. Pivoting before reading C leaves you blind. Worse, Main's AC overall SOP is 0.311: multi-step tasks collapse when ~69% of single steps miss, and one AW seed cannot separate real gains from timing/seed variance.

2. Unnoticed transfer bottlenecks (Q4):
- PyTorch-to-GGUF drift: You train in PyTorch BF16, run rollouts in llama.cpp Q8_0 GGUF, and see screen differences between x86 and arm64 emulators. In 2B VLMs, Q8_0 quantization or resize/padding/coordinate-scaling mismatches between PyTorch and llama.cpp silently wreck tap grounding. You have not checked whether BF16 Main beats Q8_0 Main.
- Visual-state blindness and premature-done bias: Main sees one screenshot and 8 text lines (intent + JSON), with no before/after visual delta. Tasks >8 steps drop early context, and Main cannot detect no-op taps. Because demos end with status=complete, stalling near step 6-8 makes "complete" a high-probability prior (21/97 AW failures; jumped 25->39 in Round 1).
- Fast LoRA r64 overfitting to fixed layouts: 144 tasks on ~25 apps share rigid Settings/AOSP chrome. Variant B's AW drop (19->13) proves 1 epoch of LoRA r64 memorizes toggle coordinates over UI reading, despite 60% replay.
- Teacher/label noise and premature scaling: Mixing Gemini and MAI-UI-8B blurs reasoning and grounding calibration atop 3-4% bad rows. Jumping to hundreds of unverified F-Droid apps will flood training with false completions.


(B) BIGGEST LEVERS RANKED BY GAIN PER COMPUTE-HOUR

1. Audit Q8_0 parity and deploy zero-training runtime guards (highest gain/compute).
- Compare PyTorch BF16 vs llama.cpp Q8_0 GGUF on a small eval slice first to catch quantization or image-preprocessing bugs.
- Phone inference checks (Q3): Skip per-step VLM self-checks (too slow/hot) and "Did I succeed?" prompts (2B models rubber-stamp their own mistake). Instead:
  (a) CPU guards (<5 ms): diff screenshots t-1 and t; inject "[NO_SCREEN_CHANGE]" into history after stagnant clicks/scrolls, block repeated identical taps, and reject status=complete on steps 1-2 or right after an unchanged screen.
  (b) Single inverted VLM check ONLY on status=complete (~1 extra pass/episode): strip prior reasoning and ask "List anything in '<goal>' missing on this screen; reply VERIFIED only if none." Asking what is missing counters completion bias.

2. Tonight's online RL: Asynchronous Filtered Expert Iteration + DigiRL-style step filtering, NOT GRPO (Q1).
- Why GRPO breaks tonight: True on-policy GRPO across Colab A100 and 18 remote llama.cpp emulators fails from PyTorch-vs-Q8_0 log-prob mismatch, slow GGUF rebuild/upload latency across 18 hosts, >80% zero-reward episodes at ~16-19% baseline starving group variance (while sparse negative gradients corrupt JSON formatting), and Colab timeouts.
- Realistic loop tonight: 2 macro-iterations of offline-synced Expert Iteration:
  - Collect K=4 rollouts (temp ~0.5) on medium tasks across all 18 emulators with CPU guards active.
  - Aim MAI-UI-8B (L4) and Gemini (50 eps/hr) solely at 0/K failures and continuations from Main's mistake states (retaining Main's failed history lines so it learns Back/recovery).
  - Step filter (DigiRL-style): prune redundant loops via pixel/UI diffs while preserving typing/toggles via focus/keyboard/XML checks; turn false-complete states into corrective targets (complete -> Back/Scroll/next step).

3. Honest F-Droid rewards: deterministic diffs + OS-Genesis + blinded judge (Q2).
- Judge failure modes: VLM judges rubber-stamp agent intent text, miss hidden/off-screen state (like your Autofill leak), misread tiny UI text, and pass partial multi-part goals.
- Keep it honest: Capture UI accessibility XML dumps plus app SQLite/prefs diffs and whole-device diffs for the verifier ONLY (never Main's prompt). Feed before/after screenshots + XML/DB diff to MAI-UI-8B on L4 with agent reasoning/status stripped, grading explicit goal sub-criteria and dropping uncertain episodes. Pair with OS-Genesis reverse synthesis (explore app -> observe real DB/XML diff -> synthesize natural goal) on ~25-40 new F-Droid apps tonight, not hundreds.

4. Tonight's plan on your exact compute:
- Hrs 0-1: Evaluate Candidate C (2 AW seeds + pool gate) and check BF16 vs Q8_0 parity. Enable CPU runtime guards.
- Hrs 1-7: Run 18 emulators (K=4 Main rollouts) on train + 25-40 F-Droid apps; L4 runs MAI-UI-8B (OS-Genesis + XML/DB-grounded judge); Gemini rescues 0/K failures.
- Hrs 7-9: Train round 1 on A100 (verified successes + recovery continuations + false-complete corrections + 35-40% replay + scale/crop jitter with transformed coordinates).
- Hrs 9-11: Quantize to Q8_0 GGUF, run round 2 rollouts, retrain on A100, and evaluate on 2-seed AW, AC, and the 38 held-out task types.

## Gemini 4 Neon (xhigh)

VERDICT: Keep the owner's pivot to broad app coverage and inference-time checks, but skip online policy-gradient RL tonight; at 16% AW success it will starve or collapse.

A. WHAT YOU ARE DOING WRONG (AND LIKELY DO NOT KNOW YET)

1. Online RL breaks at 16% success on your stack (Q1). On unseen apps Main fails ~85-95% of episodes, so GRPO prompt groups get all-zero rewards and zero gradient while burning emulator hours. Episode-level negative gradients on 15-step failures also punish the first 12 valid navigation steps, eroding UI skill and pushing Main toward premature "complete". Worse, rolling out via llama.cpp Q8_0 while training in PyTorch BF16 creates silent train/serve mismatch (vision quantization, resize/letterbox drift) that breaks importance ratios and KL.

2. Observation blindness drives both loops and false "complete" (21/97 AW failures). Your prompt gives 8 text history lines plus only the current screenshot. Main cannot see whether its last tap changed the screen, so it trusts past text ("tap Save") over pixels, repeating dead clicks or stopping early. SFT compounds this by showing "complete" only on finished states, never almost-done negative states.

3. Hidden transfer killers in your setup (Q4).
Layout memorization: 1,633 rows (~14 steps/task) with 60% replay barely move 38k-base weights unless repeated; homogeneous x86 emulators, AOSP Settings builds, and differing Mac arm64 screens teach fixed coordinates (Variant B tapping where your toggles sit) instead of reading labels. Verify identical image preprocessing and normalized coordinates across x86, arm64, PyTorch, and llama.cpp.
Multi-teacher clash: Mixing Main, MAI-UI-8B, and Gemini injects three conflicting reasoning styles into a 2B model; canonicalize teacher intents to one terse template.
Detour pollution and eval noise: Whole-device diff catches side-effects (Autofill) but still trains SFT on useless detours in passing runs; Haiku checks miss off-by-15px taps. Single-seed AW (116 tasks) has ~6-task noise (95% CI), misleading pivots.

4. Naive VLM judging across hundreds of F-Droid apps will poison weights (Q2). Unconstrained VLM judges have 15-30% false positives (trusting agent text, missing unsaved/off-screen state). In RFT/RL this rewards judge-hacking and premature "complete", as Round 1 proved (25->39).

B. BIGGEST LEVERS, RANKED BY REAL GAIN PER COMPUTE-HOUR

1. Inference-time guards and screen-diff feedback (Q3; zero training compute, fastest lift).
Host-side loop guard (<5ms, zero VLM calls): Run a downsampled pixel-diff before/after each action (works on-device, even in WebViews). On no-change or repeated actions, inject "[SYSTEM: Screen unchanged; do not repeat action, try another target/scroll/back]" into history.
Triggered completion gate (1 extra pass ONLY on "complete", ~5-8% latency): Strip past intents and ask adversarially: "Assume the task is NOT done. Using ONLY current pixels vs the goal, cite visible proof for every requirement or emit the next action." Test zero-shot on AW today; if 2B is sycophantic, fine-tune it on the false-complete pairs below.
Stuck escalation: After 2 consecutive no-ops, run one re-plan prompt (identify screen, try search/menu/back).

2. Async Expert Iteration, Gemini DAgger forks, and step-level DPO, not GRPO (Q1).
Realistic RL tonight: 3-4h async collect/train/re-quantize cycles on A100 using DigiRL-style step-filtered BC plus surgical step-DPO.
Spend all 50 Gemini eps/hr ONLY on Main's failure states (false-complete screens and fork divergences), never full demos.
Prune no-op/backtrack steps from passing runs via pixel/UI-tree diff, then train LoRA with SFT plus step-DPO pairs (chosen=teacher recovery; rejected=Main's false "complete", no-op tap, or losing fork): exact credit assignment without harming valid prefixes.

3. OS-Genesis reverse synthesis and adb state filters across 150-250 F-Droid apps (Q2).
Skip hand-written tasks and raw forward judges. Explore diverse F-Droid APKs with MAI-UI-8B (L4) and Main across randomized DPI/font/dark/resolutions; keep flows mutating /data/data/<pkg> or visiting >=4 UI trees, prune no-ops, and reverse-label the achieved goal from screenshots and UI diffs (no agent intent). If using a forward VLM judge, strip agent intent, require pixel-cited rubrics plus /data/data/<pkg> mutation, and drop UNCERTAIN (>95% precision over recall). Scale to 15-30k clean steps (~25% replay) to move a 38k-base 2B model.

TONIGHT'S PLAN WITH THIS EXACT COMPUTE
Hours 0-2: Verify PyTorch vs llama.cpp Q8_0 image/coord parity on 50 screens. Ship pixel-diff feedback and completion gate; run 2-3 AW seeds for lift and variance.
Hours 2-10 (parallel): 12 emulators (10 Azure, 2 EC2) + MAI-UI-8B (L4) explore 100+ F-Droid APKs under randomized profiles, filtered by /data/data/<pkg> diffs for reverse synthesis. 6 emulators (2 EC2, 4 Mac post-parity) run Main rollouts, routing ONLY false-complete and stuck states to Gemini (~400 DAgger forks).
Hours 10-12 (A100): Train one LoRA round on pruned successes, reverse-synthesized traces, replay, and step-DPO on those ~400 forks (canonicalized intents). Re-quantize GGUF once; verify on multi-seed AW and held-out apps.
