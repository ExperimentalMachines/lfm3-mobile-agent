VERDICT: The plan will cure low-level execution pathologies (premature stops and loops) but will not produce genuine cross-app generalization because it over-indexes on stock AOSP patterns, uses fragile web verifiers, and distills unverified benchmark priors from the teacher.

### 1. Generalization, Gaps, Waste, and Component Ranking
**Will it generalize?** No, not to genuinely novel third-party apps. A 2B parameter model fine-tuned via LoRA on ~2,500 rows cannot learn open-world semantics or unfamiliar design languages. It will, however, generalize *policy discipline*—specifically learning when not to emit `complete` and how to break loops.
- **What is missing:** Cross-app interaction (ShareSheets, system file pickers), runtime system permissions/interstitials, complex custom controls (date range wheels, custom canvas sliders, bottom sheets), and IME/soft-keyboard handling.
- **What is wasteful:** Adding more task types to the existing 9 pool apps (reinforces stock memorization) and custom wallpapers/launchers (apps run full-screen, rendering wallpapers irrelevant, while non-standard launchers add noise to `open_app` without improving in-app navigation).
- **What should be dropped:** Wallpapers, custom launchers, and any additional tasks on the 6 stock system apps.

| Rank | Component | Gain / Compute | Rationale |
|---|---|---|---|
| 1 | Premature-done continuations | Very High | Directly targets 57% of failures; repairs stopping policy across all apps with minimal compute. |
| 2 | Real-mistake continuations | High | Targets 43% of failures; teaches backtracking from actual model-generated error states. |
| 3 | Complex offline apps (AnkiDroid, Simple Time Tracker) | High | Introduces genuine non-stock UI hierarchies, nested navigation, and complex forms with deterministic SQLite checkers. |
| 4 | Visual diversity (DPI, screen size, font) | Moderate | Trivial overhead across emulators; prevents overfitting to fixed coordinate grids. |
| 5 | Web tasks via recorded Chrome URL | Low | Extremely noisy, high maintenance, and easily corrupted by client-side state changes. |
| 6 | New task types on 9 pool apps | Very Low | Severe diminishing returns; deepens memorization of stock app layouts. |
| 7 | Wallpapers & custom launchers | Negative | Pure compute sink; zero transfer to in-app execution. |

---

### 2. Unaddressed Failure Modes & Verifiable Data
1. **System & In-App Interstitials (Permissions, Rating Dialogs, Cookie Banners):**
   - *Failure:* Unfamiliar apps frequently throw runtime permission requests or modal overlays that trap the agent in loops.
   - *Verifiable Data:* Inject permission prompts or dialog overlays mid-trajectory. Verifier checks dismissal via accessibility dump (`dumpsys window`) and verifies target task completion via exact app state.
2. **Soft Keyboard Occlusion & IME Actions:**
   - *Failure:* The soft keyboard stays open, obscuring target buttons, or the flow requires an IME action key ("Search"/"Next") rather than an in-app button.
   - *Verifiable Data:* Collect episodes where the keyboard is explicitly focused (`dumpsys input_method` confirms `mInputShown=true`). Verifier checks field commit and keyboard dismissal via exact DB state.
3. **Dirty Input Overwriting:**
   - *Failure:* When editing existing fields, the agent appends new text to pre-existing text instead of clearing/replacing (as detected in `contacts_edit_phone`).
   - *Verifiable Data:* Tasks initialized with dirty pre-filled strings requiring "select-all + delete". Verifier checks exact string equality in backend storage (`val == target`, not `val.contains(target)`).
4. **Deep Dynamic/Virtualized Lists:**
   - *Failure:* The agent fails to scroll or repeatedly scrolls past target items in lazy-loaded `RecyclerView` widgets.
   - *Verifiable Data:* Seed databases with 50+ items where target is at index 35+. Verifier checks mutation of target record ID.

---

### 3. Web Tasks via Chrome Recorded URL
- **Risks:** 
  1. *SPAs / Client-side routing:* Modern sites update DOM without updating URL parameters or use hash fragments that Chrome history truncates.
  2. *Interstitials & Bot-walls:* Cloudflare challenges, geo-IP blocks, currency modals, and cookie banners break headless execution.
  3. *URL Parameter Churn:* Dynamic session IDs, tracking tokens (`utm_*`, `gclid`), and non-deterministic parameter orders cause false negative checks.
- **Robustness:** Strip all non-essential query parameters and normalize order before matching; inject pre-configured Chrome user profiles with pre-accepted cookies; and pair URL matching with Chrome DevTools Protocol (CDP) DOM checks (verifying key element presence or page text).
- **Site Value vs. Benchmaxing:**
  - *High Value:* Public documentation, Wikipedia/Wikivoyage, government portals, and local static e-commerce mocks (zero botwalls, deterministic content, standard web widgets).
  - *Benchmaxing:* Live commercial travel (Booking.com, Skyscanner) and retail (Amazon) sites. These mirror the exact environments of WebArena, VisualWebArena, and AndroidWorld web wrappers, giving the illusion of generalization through benchmark-adjacent training.

---

### 4. Evaluation Design & Statistical Requirements
- **Sufficiency:** Insufficient. Adding 2 complex offline apps, 2 owner apps, and a few web tasks yields at most ~40–50 evaluation instances. With binary pass/fail metrics, a 5-task swing (~10%) is well within random noise and cannot establish true generalization.
- **Required Statistics & Protocol:**
  - *Scale:* Minimum of 15–20 held-out apps with ≥10 validated task templates each (total $N \ge 150\text{--}200$ evaluation instances).
  - *Paired Testing:* All comparisons between Main and candidates must run on identical initial seeds and device snapshots.
  - *Statistics:* Report paired differences with 95% confidence intervals clustered by task template (e.g., clustered bootstrap or Agresti-Caffo), accompanied by McNemar’s exact test. Non-inferiority must be rejected at $p < 0.05$.
  - *Disaggregation:* Separately report scores on: (a) pool system apps, (b) novel offline third-party apps, and (c) web environments.

---

### 5. Quiet Benchmaxing and Leakage
1. **Stock AOSP App Overlap:** The pool relies heavily on Settings, Clock, Contacts, Phone, Chrome, and Files. These identical apps constitute the vast majority of AndroidWorld and AndroidLab tasks. Even with novel templates, the model overfits to stock AOSP design heuristics.
2. **Teacher Model (MAI-UI-8B) Contamination:** MAI-UI-8B was pretrained on web and mobile trajectories that likely include AndroidWorld and OS-World environments. Distilling its demonstrations implicitly transfers benchmark navigation shortcuts into Main.
3. **AndroidLab "Held-out" Benchmark Leakage:** AndroidLab contains Clock, Contacts, and Settings tasks. Evaluating on all 138 tasks conflates stock app familiarity with transfer.
4. **ScreenSpot-v2 Grounding Leakage:** ScreenSpot mobile splits share icon sets and standard Android UI widgets with the training pool.
5. **Subagent Task Generator Bias:** LLMs generating "new task templates" without external domain constraints default to standard benchmark archetypes (e.g., creating calendar events, toggling Wi-Fi, setting alarms).
