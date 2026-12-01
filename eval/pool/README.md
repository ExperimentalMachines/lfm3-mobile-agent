# eval/pool/

The round 15 practice pool: Android emulators that start every task from a clean snapshot, tasks with exact checkers,
and the runners that collect attempts. What it was used for: [docs/rounds.md](../../docs/rounds.md#round-15-our-own-practice-environment-and-new-apps-2026-11-28-to-12-02).

## Tasks

| File | What it holds |
|---|---|
| `registry.py`, `tasks.py` | The 146 task types (`registry.py` collects them); `tasks.py` holds the stock-app tasks and the held-out apps Catima and openScale. Each checks the result by reading the app's data |
| `tasks_apps2.py` | AnkiDroid and Simple Time Tracker (training), MedTimer and Cavity (held out) |
| `tasks_apps3.py` | Stock apps that had no task before: Messages, Photos, Calendar, Camera |
| `tasks_sim_*.py`, `simapps_*.py`, `simui.py` | Simulated apps we wrote (shopping, travel, food, chat, dating) served to the emulator's browser |
| `tasks_web.py` | Tasks on real websites |
| `tasks_fdroid.py` | Tasks on 283 F-Droid apps; no checker, graded by the blind judge |
| `validate*.py` | Each checker must reject the untouched start, accept a scripted solution and reject listed near-misses |

## Running

| File | What it does |
|---|---|
| `run_pool.py` | Main (or any model served by llama.cpp) attempts tasks; one JSON file plus screenshots per episode |
| `run_teacher.py`, `gemini_teacher.py` | Demonstrations by a teacher model (MAI-UI-8B; Gemini was tried once) |
| `run_recovery.py` | Replays Main's run up to its mistake, then the teacher continues |
| `fdroid_tour.py` | Installs each new app, opens it, saves its first screen (used to write tasks) |
| `device.py` | Controls the emulator through adb (Android's debug bridge): reset, device profiles (screen size, font, dark mode, pop-ups), home-screen launchers |
| `pool_env.py` | Carries out the model's actions (tap, type, scroll, ...) |
| `setup_pool_avd.py` | Builds the emulator image the pool starts from |

**Typing setting:** by default, typing inserts text at the cursor, like the AndroidWorld benchmark and our [Mobile Agent](https://github.com/ExperimentalMachines/mobile-agent) app.
`POOL_TYPE_REPLACE=1` selects the field's text first, so typing replaces it. It is off by default because its test was
not finished ([round15_fb3_report.md](../../docs/round15_fb3_report.md)).
