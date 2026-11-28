VERDICT: The data pipeline and checkers achieve high quality (~95% clean rows), but scaling to 2,500 rows on the same 9 apps poses a severe overfitting risk that requires expanding to new, complex, uncontaminated offline apps with exact checkers.

### 1. Overfitting Risk and Detection
* **Risk Level:** **Very High.** A 2B model fine-tuned on 2,000–2,500 rows concentrated on just 9 apps (with >75% in Settings, Notes, Clock, and Contacts) will easily memorize specific coordinate patterns, UI hierarchies, and text anchors rather than generalizable GUI navigation policies. Replaying human data mitigates catastrophic forgetting of general UI semantics, but does not stop policy collapse on non-trained app topologies.
* **Diagnostics:**
  * *Held-out tasks (same 9 apps):* Tests in-distribution task-level generalization (unseen goals on memorized UI layouts).
  * *Held-out apps (Catima, openScale):* Tests out-of-distribution transfer under identical emulator/checker conditions without benchmark contamination.
  * *Benchmarks (AndroidWorld, AndroidLab, MobileWorld):* Tests open-domain agent capability across diverse multi-step apps.
* **Sign of App-Specific Overfitting:** High success on the 9 practice apps (both trained and held-out task types) alongside overlapping benchmark apps (stock Clock, Contacts, Settings), accompanied by flat or regressing scores on held-out apps (Catima, openScale) and zero-shot benchmark apps (e.g., Joplin, Markor, Broccoli, Cantook).

---

### 2. Complex Apps for Generalization
* **Value:** Adding complex apps is essential. The current pool is dominated by flat toggles and shallow forms. Complex apps force multi-screen navigation, deep form filling, list filtering, and recovery.
* **Constraints:** Must be strictly offline, possess inspectable local state (SQLite/Room/ContentProvider), and exclude all benchmark apps and forks (avoid Simple Mobile Tools/Fossify derivatives, note-taking apps, and expense trackers).
* **Recommended Categories & Candidates:**
  1. *Spaced Repetition / Flashcards:* **AnkiDroid** (offline SQLite database, multi-field card creation, tag management, nested decks).
  2. *Credential / Vault Managers:* **KeePassDX** (offline local file/database, hierarchical groups, multi-field entry forms, security toggles).
  3. *Survey / Structured Forms:* **ODK Collect** (multi-screen branching forms, data validation, offline SQLite/XML storage).
  4. *Offline Fitness Logging:* **OpenTraining** or **Fitotrack** (exercise routines, multi-step set logging, local database; distinct from AndroidWorld's OpenTracks).

---

### 3. Public Hugging Face Datasets & Benchmark Contamination
* **AndroidControl / GUI-Odyssey / AMEX:** Already utilized in the 50% replay mix. Human demonstrations lack exact state checkers, and prior addition of unverified offline data degraded AndroidWorld (15 $\to$ 3) due to missing/inconsistent intents and action mismatches.
* **Android-in-the-Wild (AITW):** Large (~715k episodes) but unusable without heavy filtering: high label noise, dual-point gestures, no state checkers, and heavily contaminated with benchmark apps (Settings, Chrome, Maps, YouTube).
* **AndroidWorld / AndroidLab / MobileWorld Trajectories:** Strictly contaminated (direct test-set leakage).
* **Fit Assessment:** **No public dataset fits.** None provide exact state-checker verification, and multi-app corpora either overlap with benchmarks or introduce unverified, noisy trajectories that trigger distribution shift.

---

### 4. Build vs. Buy Recommendation
* **Recommendation:** **Build in-house.**
* **Justification:** Exact state checkers are the project's primary moat (having reduced bad rows from 16% to 2%). Training on unverified external trajectories has already proven harmful. In-house development guarantees zero benchmark contamination and enforces exact state verification.
* **Cost Estimate:**
  * *App Instrumentation & Checkers:* 3–4 new open-source apps (e.g., AnkiDroid, KeePassDX, ODK Collect) with SQLite validation and near-miss test suites require **~2–3 engineering weeks**.
  * *Trajectory Generation:* MAI-UI-8B teacher rollouts and student exploration for ~2,500 trajectories (~35,000 inference steps) require **<$500 in GPU compute**.
  * Total cost is minimal relative to the reliability of clean, checker-validated trajectories.

---

### 5. Quality Validation of the 60 Sampled Rows
* **Problem Count:** **3 problematic rows** out of 60 (~5% defect rate).
* **Defect Table:**

| Row | Problem |
| :--- | :--- |
| **Row 07** | **Target intent misdescribes action:** Intent states *"Click on Sofia Kowal in the search bar"*, but the target click (`[500.0, 330.0]`) selects the contact item directly from the main contact list; no search was executed. |
| **Row 21** | **Target action is wrong:** Calls `status: complete` immediately after typing the query and waiting, without pressing Enter or tapping a search button. The search was never submitted. |
| **Row 58** | **Target action is wrong:** For the goal *"Delete the note 'Movies'"*, the target action clicks the *"Unlabeled"* category filter in the drawer menu (`[428.0, 229.0]`), which is an off-track exploration error rather than navigating to or deleting the note. |

*(Note: Row 18 contains a redundant Back click after setting screen timeout, but correctly matches its intent.)*

* **Sufficiency Assessment:** **Quality is sufficient.** An error rate of ~5% in this sample is consistent with the reported 2% post-review baseline. LoRA training with 50% replay is resilient to this level of noise; however, web templates (like Chrome in Row 21) must enforce stricter completion assertions to eliminate premature termination.
