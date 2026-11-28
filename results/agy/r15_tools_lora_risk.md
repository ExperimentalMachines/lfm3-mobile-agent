VERDICT: Prioritize data deduplication, atomic text-clearing, and staged recovery training to resolve the 57% premature-done and 43% step-exhaustion failures, while deferring tool use and full fine-tuning which add unsustainable runtime and training overhead to a 2B on-device model.

---

### (a) Tool Use
* **Recommendation:** Defer.
* **Requirements:** 
  * *Format:* Dual-schema output supporting both UI actions and structured tool calls (e.g., `tool_call: {name, args}`).
  * *Runtime:* A background network/API execution engine inside the Android app to intercept tool calls, execute requests, and inject results back into context.
  * *Data & Verification:* Synthetic multi-turn trajectories with verified tool outputs and negative examples teaching *when not* to call tools.
  * *Evaluation:* Non-GUI benchmark suites, since AndroidWorld, AndroidLab, and MobileWorld are GUI-only and penalize or fail on non-UI actions.
* **Failure Modes & Evidence:** Small (2B) models suffer from severe format interference, mode collapse (calling tools as an escape hatch when UI grounding fails), and hallucinated tool responses. There is no empirical evidence that a 2B VLM can reliably balance visual grounding, single-step UI action sequencing, and external tool orchestration without heavy task regression.
* **Main Risk:** Format degradation and decision deadlock (over-calling tools to escape difficult UI states), while breaking compatibility with GUI-only benchmarks.
* **Cheapest Test:** Offline zero-shot evaluation on 50 logged stuck-state screenshots with an injected prompt allowing tool calls; measure tool hallucination, syntax error rates, and loss of valid UI action outputs.

---

### (b) `input_text.clear_text`
* **Recommendation:** Include now.
* **Analysis:** Relying on UI-level clearing (identifying clear buttons, double/triple tap, or select-all plus backspace) requires 3–5 additional UI actions. With 43% of failed runs already exhausting step budgets, multi-step clearing introduces compounded error rates across fragmented Android UI patterns. Because AndroidWorld's executor already supports an optional `clear_text` boolean flag, updating your model schema to `input_text: {"text": "...", "clear_text": true}` provides an atomic, single-step recovery mechanism.
* **Main Risk:** Shortcut bias where the policy sets `clear_text: true` indiscriminately (erasing desired prefixes or phone numbers when appending is intended), or silent execution failure on custom Android views that do not support accessibility text replacement.
* **Cheapest Test:** Benchmark 20 synthetic text-correction tasks in AndroidWorld comparing `clear_text: true` against multi-step backspacing; measure step count reduction and target field accuracy.

---

### (c) Failure Modes & Targeted Recovery Data
* **Recommendation:** Include now (for a high-value subset); Reject/Defer the rest.
* **Triage:**
  * *Include Now:*
    * `stuck -> go back`: Critical for preventing the 43% step-exhaustion loops; verifiably measured by activity stack/screen delta.
    * `wrong input -> clear/backspace`: Directly fixes typing errors; verifiably measured by input field value delta.
    * `clicking the wrong thing`: Essential recovery from misclicks (dismissing wrong sheets/dialogs); verifiably measured by returning to the prior target hierarchy.
  * *Reject / Defer:*
    * `removing background apps` / `long-press to remove app`: **Reject**. The app lacks a "recent apps" action; destructive and irrelevant to GUI benchmarks.
    * `going home` / `going deep into settings`: **Defer**. High risk of inducing navigational drift and endless loops unless explicitly required by the prompt.
* **Data Generation:** Use in-flight teacher continuations on Main's logged error states, generating paired `(error_state, recovery_action)` tuples validated with automated screen-state assertion checks.
* **Main Risk:** Reinforcing cyclical looping policies (model clicks wrong element, navigates back, and repeats without forward progress).
* **Cheapest Test:** Inject 30 synthetic error states (e.g., unintended modal opened) into AndroidWorld and measure recovery rate versus termination.

---

### (d) LoRA r=64 Capacity & Training Strategy
* **Recommendation:** Include now (retain LoRA r=64 with staged training; do not move to full fine-tuning).
* **Capacity Analysis:** LoRA r=64 on a 2B model provides sufficient rank capacity for an 11-action UI policy, basic recovery, and stop discipline. However, attempting to absorb external tool use simultaneously will cause parameter interference and catastrophic forgetting of spatial grounding. Staged training (Stage 1: core UI grounding on deduplicated data; Stage 2: teacher-guided recovery and premature-stop discipline) prevents gradient conflicts. Avoid full fine-tuning, which degrades LiteRT int8 post-training quantization on mobile GPUs.
* **Capacity Limit vs. Data Limit:**
  * *Capacity Limit:* Training loss plateaus well above zero, or improving stop discipline causes direct Pareto degradation (negative transfer) on UI action grounding.
  * *Data Limit:* Training loss approaches zero while validation loss spikes (overfitting to the 9 apps), or conflicting demonstrations cause high loss on identical visual states.
* **Main Risk:** Incorrectly attributing memorization and conflicting demonstration issues to LoRA rank limits rather than dirty/duplicate data.
* **Cheapest Test:** Train LoRA r=32 vs. r=64 vs. r=128 on 1,000 clean, balanced demonstration steps for 300 steps; if validation loss and action accuracy show no gain at r=128, rank capacity is not the bottleneck.

---

### (e) De-duplication and Re-weighting
* **Recommendation:** Include now.
* **Strategy:**
  * Cluster rows by `(app_id, perceptual_image_hash, action_type, quantized_bbox)`.
  * Cap duplicate state-action pairs to a maximum of 1–2 per task cluster.
  * Downsample boilerplate "open the app" steps from 17% to ~3–5%.
  * Re-weight identical screens only when different user intents require distinct actions (teaching intent-conditioned grounding rather than visual memorization).
  * Backfill the freed dataset capacity with teacher-guided recovery transitions and hard negative examples.
* **Impact:** Eliminates memorized coordinate shortcuts on the 9 apps, directly attacking both the 57% premature "done" (false confidence) and 43% step-exhaustion failure modes without sacrificing generalizable UI navigation patterns.
* **Main Risk:** Over-pruning common UI idioms (e.g., standard "OK" or "Submit" dialog clicks), reducing prediction confidence on standard transitions.
* **Cheapest Test:** Train on a 50% deduplicated dataset split versus the raw baseline; compare validation loss and success rates on held-out apps in AndroidWorld.
