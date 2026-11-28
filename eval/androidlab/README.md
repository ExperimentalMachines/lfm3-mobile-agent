# eval/androidlab/

[AndroidLab](https://github.com/THUDM/Android-Lab) (THUDM, MIT, @ `4bfe108`): 138 tasks on 9 apps, checked by its own
code. Held-out benchmark for our screenshot-only agents; the rules (one run at the end, 4 models, reported all tasks and
Clock/Contacts/Settings vs the other six apps) are in the
[round-15 preregistration](../../docs/preregistrations/round-15-verified-own-rollouts.md) (amendment 2026-11-29 20:12).

| File | What |
|---|---|
| `run_androidlab.py` | Runner: per task, fresh emulator → AndroidLab's setup → agent (screenshots only) → AndroidLab's checker. `--rescore` re-judges saved tasks |
| `lab_env.py` | Emulator lifecycle (`local` AVD or `docker`), the env our agents act in, the XML/adb observations the checkers read |
| `lab_bridge.py` | The only code that imports AndroidLab (run as `python -I` in `.venv-androidlab`): task export, scoring |
| `summarize.py` | Success rate: overall, Clock/Contacts/Settings vs other six apps, per app |
| `prepare_mac_avd.sh` | Builds the Mac AVD from AndroidLab's download (see "Mac setup") |
| `tasks.json` | The 138 tasks as AndroidLab's `eval.py` builds them (instruction, launch package, adb query, metric type) |
| `labels.json` | Launcher labels → packages of the AVD (written on the first boot; the installed-app list every agent gets) |

## What one task does

| Step | AndroidLab (`evaluation/auto_test.py`) | Here |
|---|---|---|
| Device | fresh emulator per task, `-no-snapshot-save` | same, plus `-read-only -no-snapshot-load` (disks never written) |
| Setup | `adb root`, geo fix −122.156 37.438, date 2024-05-10 12:00 (not map.me), open the app, wait 15 s | same (date: see notes) |
| Instruction | "You should use {APP} to complete the following task: {task}" | same |
| Agent sees | XML, or screenshot with SoM labels | **screenshot only** |
| Actions | SoM element index; Type clears the field (ADB Keyboard) | AndroidWorld semantics (`eval/pool/pool_env.py`): pixel point; typing appends, then Enter |
| Rounds | 25, 3 s apart; 6 identical actions end the task | same (+ the agent's own 1 s wait) |
| Invalid model output | ends the task (exception) | wastes the step (as in our AndroidWorld harness) |
| Scoring | its checkers on each step's XML + adb query; last recognised page decides | the same code, unchanged (`lab_bridge.py score`) |
| Question tasks (45) | LLM judge (GLM-4 or gpt-4o-2024-05-13) vs a fixed answer | `--judge rule` (deterministic stand-in), `record`, or `llm:<base_url>|<model>` with AndroidLab's prompt |

Agents keep their AndroidWorld held-out settings ([docs/evaluation.md](../../docs/evaluation.md)): Main = prompt v4,
≤ 880×880 px, 8-step history, temperature 0; GUI-Owl = 1 screenshot ≤ 1,048,576 px + app list; MAI-UI = 1 screenshot
≤ 1,048,576 px (its "Available Apps" list replaced by this device's labels).

## Scoring notes (read before reporting)

- **45 of 138 tasks are questions judged by an LLM**, not by rules. The answer judge must be fixed before the run.
- **Operation tasks are judged from the screen XML**, not app data: the last step whose page the checker recognises
  decides. Ending on another screen can fail a done task. Bluecoins edits pass on the filled form, even without saving.
- **Six identical actions in a row end the task** (e.g. six `scroll down` while searching a long list).
- **Typing appends** (our harness), where AndroidLab's Type clears the field first: same for all four models, but absolute
  numbers are not comparable with AndroidLab's leaderboard.
- **Date:** AndroidLab's `adb shell date "2024-05-10 12:00:00"` probably fails on Android 13's toybox (adb re-joins the
  words). If the clock is not on 2024-05-10 afterwards, the runner sets it with `date 051012002024.00`.
  Every task records `device_date` and `device_date_end`.
- Step screenshots are stored as 540-px JPEGs, so AndroidLab's "reasonable operation ratio" is approximate.

## Mac setup (arm64, development and smoke test)

| Step | Command |
|---|---|
| Benchmark code | `git clone https://github.com/THUDM/Android-Lab third_party/Android-Lab` (checked out at `4bfe108`) |
| Scorer venv | `uv venv .venv-androidlab --python 3.11 && uv pip install --python .venv-androidlab/bin/python "lxml==4.9.3" "backoff==2.2.1" pyyaml jsonlines numpy pillow requests xmltodict colorama levenshtein tqdm` |
| AVD (5.6 GB zip → 5.2 GB) | `eval/androidlab/prepare_mac_avd.sh` (uses the API 33 `google_apis` arm64 system image) |
| Smoke test (≤ 3 tasks, not counted) | `.venv-aw/bin/python eval/androidlab/run_androidlab.py --agent lfm --server http://127.0.0.1:8122 --label smoke_main --tasks clock_1,calendar_1,bluecoins_1 --judge rule` |

Notes:

- **Why the AVD is rebuilt:** the start state exists only in the `default_boot` snapshot inside the qcow2 overlays.
  The current emulator (37.1) cannot load that snapshot. On a cold boot it replaces the overlays, and the device comes up
  wiped. The script writes the snapshot's disk state into the base images.
- The emulator runs on console port 5580 by default (`--serial`). Only that emulator is ever stopped. The shared adb
  server is never touched.
- **RAM:** the emulator raises this 1440×3120, 560-dpi device to 4,096 MB whatever `-memory` says. A cold boot takes
  ~100 s.
- **Memory guard:** the runner stops (exit 3) if memory pressure turns critical or swap grows > 1 GB. Use
  `--no_memory_guard` on dedicated hosts.

## Linux x86_64 (full run on cloud hosts)

AndroidLab's Docker mode: an image with the SDK, an x86_64 AVD and its apps. It starts one fresh container per task.

| Need | Detail |
|---|---|
| Host | Ubuntu 24.04, nested KVM (`kvm-ok`), 4-8 vCPU; AndroidLab: ~6 GB RAM and ~9 GB disk per concurrent emulator → 1 emulator per VM (2 with ≥ 16 GB) |
| Disk | `docker-file.zip` 8.1 GB (Google Drive id `1SJ79gdO7whgUod3HnuS87aOKihRk1i-U`) + unpacked + image: plan ≥ 40 GB |
| Image | `unzip docker-file.zip`, delete the two China-mirror lines (`mirrors.ustc.edu.cn`, `pypi.tuna`) from its Dockerfile, `docker build -t android_eval:latest .`, `usermod -aG docker $USER` |
| Our side | this repo, `.venv-aw` (as for AndroidWorld), `.venv-androidlab` (above), `third_party/Android-Lab` @ `4bfe108`, model servers reachable (as for MobileWorld: GPU host + SSH tunnel) |
| Backend | `--backend docker --no_memory_guard`: `docker run -itd --privileged`, the emulator started inside it with AndroidLab's own flags, adb via `docker exec`. **Not yet tested**: on the first task, check that the home screen shows the 9 apps and Bluecoins has its May 2024 transactions (the image's AVD may have the same snapshot problem as the Mac zip) |

Full run (per model; split over emulators/VMs with `--shard i/n`; `--judge record` keeps the answers for the judge
fixed in advance, applied with `--rescore`):

```
.venv-aw/bin/python eval/androidlab/run_androidlab.py --backend docker --no_memory_guard --judge record \
    --agent lfm|guiowl|maiui --server http://127.0.0.1:<port> --label main|r15_finalist|guiowl15_2b|maiui_2b --shard 0/2
.venv-aw/bin/python eval/androidlab/run_androidlab.py --label main --rescore --judge '<judge>'
.venv-aw/bin/python eval/androidlab/summarize.py results/androidlab/main results/androidlab/r15_finalist \
    results/androidlab/guiowl15_2b results/androidlab/maiui_2b
```

Output: `results/androidlab/<label>/<task_id>.json` (success, sub-goals, steps with actions, answer, judge record,
final screenshot `<task_id>_final.jpg`) and `raw/<task_id>/` in AndroidLab's trace format (trace.jsonl, per-step XML and
screens: the input for re-scoring).
