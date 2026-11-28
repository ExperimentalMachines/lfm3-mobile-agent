# eval/

Benchmark harnesses. How each benchmark is run and kept fair: [docs/evaluation.md](../docs/evaluation.md).

| Folder | What |
|---|---|
| `androidcontrol/` | Offline step-level evaluation: `generate.py` (model → predictions), `score.py` / `score_dev.py` (scoring), `sop.py` (the multi-step own-history test, round 13) |
| `androidlens/` | `score_androidlens.py`: the long-task AndroidLens English splits (evaluation only) |
| `androidworld/` | The AndroidWorld agents (`lfm_agent.py` for ours, `guiowl_agent.py`, `maiui_agent.py` + `maiui_ref/` for the comparison models), the runner `run_aw.py`, summaries (`summarize_aw.py`, `paired_aw.py`, `failure_modes.py`), `app_resolver.py` (opt-in deployment-style `open_app` resolution), the round-12 done check (`replay_done_check.py`, `test_done_check.py`), and the two patches applied to AndroidWorld / android_env |
| `androidlab/` | AndroidLab (THUDM, 138 rule- and answer-checked tasks on 9 apps), held-out: `run_androidlab.py` drives our screenshot agents on its AVD and scores with its own checkers (`lab_bridge.py`), `summarize.py`, `prepare_mac_avd.sh`; see [androidlab/README.md](androidlab/README.md) |
| `mobileworld/` | MobileWorld agents for our model and MAI-UI, and `bench_speed.py` (per-step speed on identical inputs) |
| `devicestream/` | Recording proxies for the phone speed benchmarks (symlinks into `train/` and `mobileworld/` for the shared agent code) |
| `general/` | General-knowledge retention check and its paired comparison |
| `pool/` | Round 15 practice pool on read-only emulators: `tasks.py` (51 task templates with exact-change checkers), `validate.py` (each checker rejects the untouched start, accepts a scripted solution, rejects listed near-misses), `run_pool.py` (Main attempts), `run_teacher.py` (MAI-UI-8B demonstrations), `run_recovery.py` (replay to a mistake, then the teacher continues), `device.py` / `pool_env.py` (adb device and action execution) |
| `screenspot/` | `score_screenspot.py`: ScreenSpot-v2 mobile split (501 samples), offline "tap the described element" grounding for Main, GUI-Owl and MAI-UI, each in its own format. Held-out only (round-15 amendment); `--prepare` fetches the pinned data |
