VERDICT: Building 6–8 full-stack simulated web apps from scratch in 6 hours is an unrealistic operational trap that will produce brittle, low-diversity synthetic data; scoping down to 1–2 robust apps while prioritizing continuations and hindsight relabelling yields strictly higher transfer.

### 1. Value Ranking of Alternatives (Next ~6 Hours)

1. **More continuations on the 9 existing apps:** Highest immediate ROI. 2B LoRA agents predominantly fail due to compounding multi-step drift. Sampling rollouts from off-policy/teacher error states directly trains recovery policies at zero infrastructure overhead.
2. **Hindsight relabelling of teacher exploration:** High return, zero new app development. Recovers useful state-action sequences from failed teacher trajectories on already calibrated environments.
3. **1–2 scoped simulated apps (instead of 6–8):** Highly valuable if realistic. Building 6–8 apps in 6 hours guarantees broken endpoints, race conditions, and trivial DB checkers. Focus exclusively on 1–2 rich multi-step domains (e.g., flight booking with filters and multi-page checkout).
4. **Real websites with URL checks:** High visual realism, but dynamic DOM shifts, anti-bot popups, and network flakes will consume the entire 6-hour window in debugging.
5. **Proposed 6–8 apps tonight:** Lowest return. Coordinating subagents to build 8 Flask backends, mobile frontends, seed data, DB reset hooks, and task generators tonight will eat the entire window before generating a single verified row.

---

### 2. Failure Points and Concrete Mitigations

* **Realism gap (Chrome web vs. Native Android):** Web inputs, select dropdowns, and browser scroll physics differ from native Android View/Compose hierarchies.
  * *Mitigation:* Run Chrome in standalone PWA mode (`display: standalone`, URL bar hidden), inject Material 3 CSS component resets, and enforce native Android system back-gestures rather than web breadcrumbs.
* **Overfitting to design language:** LLM subagents default to identical styling (standard Tailwind/flexbox layouts and uniform DOM depths).
  * *Mitigation:* Seed subagents with radically distinct design constraints (e.g., high-density tables, card-heavy visual feeds, brutalist flat interfaces) and randomize CSS class names and component hierarchies.
* **Leaking MobileWorld (Benchmaxing):** Cloning Taodian, Gmail-like mail, or Mattermost directly replicates benchmark distributions, violating the anti-benchmaxing mandate.
  * *Mitigation:* Blacklist MobileWorld schemas and layouts; pick orthogonal workflows (e.g., B2B inventory tracking, medical appointment booking) and audit field names against benchmark tasks.
* **Teacher weakness on synthetic apps:** MAI-UI-8B may stumble on bespoke web layouts, clicking ungrounded CSS containers or looping.
  * *Mitigation:* Run a 10-task canary test per app to confirm baseline teacher completion (>70%) before running batch generation; impose strict step caps and fallback prompts.
* **Task-generator bias:** Programmatic generation often produces rigid slot-filling templates (e.g., "Find [X] and book for [Y]").
  * *Mitigation:* Use LLM-based paraphrasing with distractor entities sharing partial attributes (same destination, different time/price) to force visual parsing over keyword matching.
* **Checker leniency:** Verifying only the target DB row ignores unintended side effects (e.g., agent cancelled a previous booking or altered user settings).
  * *Mitigation:* Full DB snapshot diffing (assert $\Delta \text{DB} \equiv \text{expected\_delta}$) combined with UI visual confirmation checks (e.g., confirmation modal present).

---

### 3. Transfer Design Rules and Effective Scale

* **Transfer design rules:**
  * **Complex interaction primitives:** Bottom sheets with swipe dismiss, date/time wheels/pickers, infinite scrolling lists, sticky filter headers, tab navigation, and multi-step forms with client-side validation blockers.
  * **Dependent subgoal state:** Prior actions must dictate subsequent action spaces (e.g., selecting "Round Trip" dynamically inserts a return date picker; selecting a filter restricts subsequent list items).
* **Effective scale:** For a 2B LoRA model (which has limited parameter capacity compared to 4B full SFT), sheer volume risks catastrophic forgetting. **3–4 diverse apps** generating **2,500–4,000 multi-step (6–12 step) trajectory steps** with verified dependent subgoals are sufficient to induce compositional transfer without overfitting.

---

### 4. Keeping Held-Out Simulated Apps a Fair Test

* **Disjoint functional categories:** Train on shopping, food delivery, and social feeds; hold out flights, hotel booking, and maps. Evaluating on reskinned clones of training categories tests visual memorization, not task generalization.
* **Independent generation stack:** Use a different frontend framework/CSS paradigm and a completely disjoint prompt template for the held-out task generator.
* **Compositional primitive evaluation:** Ensure held-out tasks evaluate whether the agent can compose known UI primitives (e.g., search filter $\to$ bottom sheet selector $\to$ confirmation dialog) in an entirely unseen domain.
