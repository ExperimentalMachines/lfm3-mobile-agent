"""AndroidLab (THUDM/Android-Lab @ 4bfe108, MIT) as a held-out benchmark for our screenshot-only agents.

Per task, AndroidLab's own protocol (evaluation/auto_test.py, configs/*: mode in_app, max_rounds 25, request_interval 3):
  1. boot a fresh emulator from the AndroidLab AVD (no snapshot save), `adb root`, `adb emu geo fix -122.156 37.438`,
     device date "2024-05-10 12:00:00" (except map.me tasks; see the date note in run_task), launch the task's app
     (monkey, LAUNCHER) and wait 15 s;
  2. up to 25 rounds: screenshot, then the page XML AndroidLab's checkers read (`uiautomator dump`; map.me: its
     accessibility-service dump while that service is alive) and the task's per-step adb query, then the agent acts
     (it sees only the screenshot: no XML, no SoM labels), then 3 s; 6 identical actions in a row end the task;
  3. stop the emulator; judge with AndroidLab's checker loop (eval/androidlab/lab_bridge.py score, run with python -I
     in .venv-androidlab). Query tasks need an answer judge (AndroidLab: an LLM; see --judge).
The instruction is AndroidLab's: "You should use {APP} to complete the following task: {task}".

Agents and their settings are the AndroidWorld held-out harness's (docs/evaluation.md): Main = LFMScreenAgent prompt v4,
<= 880x880 px area, 8-step history, temperature 0; GUI-Owl = 1 screenshot <= 1,048,576 px + installed-app list;
MAI-UI = 1 screenshot <= 1,048,576 px. Actions run with AndroidWorld semantics (eval/pool/pool_env.py); the
installed-app list every agent gets is this AVD's launcher labels (eval/androidlab/labels.json, read once from the
launcher's icon cache on the first boot; benchmark infrastructure apps removed).

Usage:
  .venv-aw/bin/python eval/androidlab/run_androidlab.py --agent lfm --server http://127.0.0.1:8122 \
      --label smoke_main --tasks clock_1,calendar_1,bluecoins_1
One JSON per task under results/androidlab/<label>/ (+ raw/<task_id>/ in AndroidLab's trace format).
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "eval", "androidworld"))
sys.path.insert(0, os.path.join(ROOT, "train"))
sys.path.insert(0, os.path.join(ROOT, "android_world"))

from PIL import Image  # noqa: E402

import agent_format as af  # noqa: E402
from lab_env import HOME_LABELS, LABELS_JSON, LabDevice, LabEnv  # noqa: E402

LAB_PY = os.path.join(ROOT, ".venv-androidlab", "bin", "python")
BRIDGE = os.path.join(HERE, "lab_bridge.py")
TASKS_JSON = os.path.join(HERE, "tasks.json")
STOCK_APPS = {"clock", "contacts", "settings"}  # also used by the round-15 practice pool
MAX_ROUNDS, REQUEST_INTERVAL, APP_WAIT = 25, 3.0, 15.0


def device_labels(dev):
    """The launcher labels every agent gets (same list for all models and tasks): labels.json if it exists, else read
    from this device's launcher and saved. Must contain the nine AndroidLab apps."""
    if os.path.exists(LABELS_JSON):
        return json.load(open(LABELS_JSON))
    try:
        labels = dev.launcher_labels()
    except Exception as e:
        labels = {}
        print(f"launcher icon cache unreadable: {type(e).__name__}: {e}", flush=True)
    missing = set(HOME_LABELS.values()) - set(labels.values())
    if missing:  # fall back to the home-screen labels (all nine AndroidLab apps), never to a partial list
        print(f"WARNING: icon cache lacks {sorted(missing)}; using the home-screen labels", flush=True)
        labels = dict(HOME_LABELS)
    json.dump(labels, open(LABELS_JSON, "w"), indent=1)
    return labels


# ---- agents --------------------------------------------------------------------------------------------------
def make_agent(kind, env, server, label, apps):
    if kind == "lfm":
        from lfm_agent import LFMScreenAgent

        class LabLFMAgent(LFMScreenAgent):
            def reset(self, go_home_on_reset=False):  # as eval/pool/run_pool.PoolAgent: the device's launcher labels
                self.env.reset(go_home=go_home_on_reset)
                self.history = []
                self._prev_small, self._prev_type = None, None
                self._blocks = 0
                self.apps = apps

        ag = LabLFMAgent(env, server_url=server, name=label, enable_thinking=True, prompt_version="v4",
                         max_pixels=880 * 880, history_steps=8, temperature=0.0)
    elif kind == "guiowl":
        from guiowl_agent import GUIOwlAgent

        class LabGUIOwl(GUIOwlAgent):
            def reset(self, go_home_on_reset=False):
                self.env.reset(go_home=go_home_on_reset)
                self.turns = []
                self.apps = apps

        ag = LabGUIOwl(env, server_url=server, name=label, n_images=1, max_pixels=1048576, installed_apps=True)
    elif kind == "maiui":
        import maiui_agent as mu
        system = re.sub(r"- Available Apps: `\[.*?\]`\.", "- Available Apps: `" + json.dumps(apps) + "`.",
                        mu.SYSTEM_PROMPT, flags=re.S)
        assert system != mu.SYSTEM_PROMPT, "MAI-UI app list not replaced"

        class LabMAIUI(mu.MAIUIAgent):
            def _messages(self, goal, cur):
                msgs = super()._messages(goal, cur)
                msgs[0] = {"role": "system", "content": [{"type": "text", "text": system}]}
                return msgs

        ag = LabMAIUI(env, server_url=server, name=label, history_n=1, max_pixels=1048576)
    else:
        raise SystemExit(f"unknown agent {kind}")
    ag.transition_pause = None  # as eval/androidworld/run_aw.py
    return ag


def to_lab_action(kind, data, env):
    """The agent's action in AndroidLab's executor format (trace `parsed_action`): the checkers read `action` and, for
    `finish`, kwargs.message (the answer); repeats are detected on this dict."""
    a = data.get("parsed_action")
    if not a:
        return {"operation": "do", "action": "Invalid", "kwargs": {}}
    if kind == "lfm":
        t = a.get("action_type")
        if t == "answer":
            return {"operation": "finish", "action": "finish", "kwargs": {"message": a.get("text")}}
        if t == "status":
            return {"operation": "finish", "action": "finish", "kwargs": {"message": None,
                                                                            "goal_status": a.get("goal_status")}}
        name = {"click": "Tap", "long_press": "Long Press", "double_tap": "Double Tap", "input_text": "Type",
                "scroll": "Swipe", "navigate_back": "Back", "navigate_home": "Home", "keyboard_enter": "Enter",
                "wait": "Wait", "open_app": "Launch"}.get(t, t)
        kw = {k: v for k, v in a.items() if k != "action_type"}
        if t in af.POINT_TYPES and a.get("point_2d") and env.wh:  # pixel point, as AndroidLab's kwargs.element
            kw["element"] = list(af.norm_to_px(a["point_2d"], *env.wh))
    else:  # GUI-Owl / MAI-UI tool-call arguments
        t = a.get("action")
        if t == "answer":
            return {"operation": "finish", "action": "finish", "kwargs": {"message": a.get("text")}}
        if t == "terminate":
            return {"operation": "finish", "action": "finish", "kwargs": {"message": None, "status": a.get("status")}}
        name = {"click": "Tap", "long_press": "Long Press", "double_click": "Double Tap", "type": "Type",
                "swipe": "Swipe", "drag": "Drag", "open": "Launch", "wait": "Wait"}.get(t, t)
        if t == "system_button":
            name = {"back": "Back", "home": "Home", "enter": "Enter"}.get(str(a.get("button", "")).lower(), "Button")
        kw = {k: v for k, v in a.items() if k != "action"}
    return {"operation": "do", "action": name, "kwargs": kw}


def action_str(kind, data):
    a = data.get("parsed_action")
    if not a:
        return "(invalid output)"
    return af.action_to_str(a) if kind == "lfm" else json.dumps(a, ensure_ascii=False)


# ---- memory guard (shared Mac) -------------------------------------------------------------------------------
def mem_state():
    lvl = int(subprocess.run(["sysctl", "-n", "kern.memorystatus_vm_pressure_level"], capture_output=True,
                             text=True).stdout.strip() or 0)
    sw = subprocess.run(["sysctl", "-n", "vm.swapusage"], capture_output=True, text=True).stdout
    m = re.search(r"used = ([\d.]+)M", sw)
    return lvl, (float(m.group(1)) / 1024 if m else 0.0)


class MemoryGuard:
    def __init__(self, max_swap_growth_gb, enabled=True):
        self.enabled, self.max_growth = enabled, max_swap_growth_gb
        self.base = None

    def arm(self):
        self.base = mem_state()[1]

    def check(self):
        if not self.enabled:
            return None
        lvl, swap = mem_state()
        if lvl >= 4:
            return f"memory pressure critical (swap {swap:.1f} GB)"
        if self.base is not None and swap - self.base > self.max_growth:
            return f"swap grew {swap - self.base:.1f} GB (from {self.base:.1f} to {swap:.1f} GB)"
        return None


class MemoryAbort(RuntimeError):
    pass


# ---- one task ------------------------------------------------------------------------------------------------
def save_jpg(pixels, path, width=540):
    im = Image.fromarray(pixels).convert("RGB")
    im.resize((width, round(im.height * width / im.width))).save(path, quality=85)


def score_task(raw, task_id, judge):
    """AndroidLab's checker on one recorded task, in its own interpreter (python -I, .venv-androidlab)."""
    score_json = os.path.join(raw, "lab_eval", "score.json")
    os.makedirs(os.path.dirname(score_json), exist_ok=True)
    p = subprocess.run([LAB_PY, "-I", BRIDGE, "score", "--task_id", task_id, "--task_dir", raw, "--out", score_json,
                        "--judge", judge], capture_output=True, text=True, timeout=900)
    if p.returncode != 0:
        return {"success": None, "score_error": p.stderr[-1500:], "judge": judge}
    sc = json.load(open(score_json))
    r = sc.get("result", {})
    subs = {k: v for k, v in r.items() if k not in ("complete", "judge_page")}
    return {"success": bool(r.get("complete")), "subgoals": subs,
            "subgoal_rate": (sum(bool(v) for v in subs.values()) / len(subs)) if subs else None,
            "rrr": sc.get("RRR"), "reasonable_operation_ratio": sc.get("reasonable_operation_ratio"),
            "answer_judge": sc.get("answer_judge"), "judge": judge, "score_error": None}


def run_task(t, a, dev, guard):
    out_dir = os.path.join(ROOT, "results", "androidlab", a.label)
    raw = os.path.join(out_dir, "raw", t["task_id"])
    for d in ("traces", "xml", "Screen"):
        os.makedirs(os.path.join(raw, d), exist_ok=True)
    trace_path = os.path.join(raw, "traces", "trace.jsonl")
    if os.path.exists(trace_path):
        os.remove(trace_path)
    t0 = time.time()
    rec = {"task_id": t["task_id"], "app": t["app"], "group": "stock" if t["app"].lower() in STOCK_APPS else "other",
           "instruction": t["instruction"], "metric_type": t["metric_type"], "agent": a.agent, "label": a.label,
           "server": a.server, "judge": a.judge}
    try:
        rec["boot_s"] = round(dev.start(), 1)
        # AndroidLab start_emulator(): root, location, date, open the app, wait 15 s
        dev.adb("root", timeout=30)
        dev.wait_device()
        dev.adb("emu", "geo", "fix", "-122.156", "37.438", timeout=20)
        if "map.me" not in t["instruction"]:
            # AndroidLab's command verbatim (`adb shell date "2024-05-10 12:00:00"`: adb re-joins the words, so the
            # device's toybox date may get two arguments and refuse); if the clock is not on 2024-05-10 afterwards,
            # set it in toybox's own format so every model runs on the date the tasks were written for.
            rec["date_cmd_output"] = dev.adb("shell", "date", "2024-05-10 12:00:00", timeout=20).strip()[:200]
            if not dev.sh("date +%F").strip().startswith("2024-05-10"):
                rec["date_fix_output"] = dev.sh("date 051012002024.00").strip()[:200]
        dev.sh(f"monkey -p {t['launch_package']} -c android.intent.category.LAUNCHER 1")
        time.sleep(APP_WAIT)
        rec["device_date"] = dev.sh("date").strip()
        accessibility = ("map.me" in t["instruction"] or "pimusic" in t["instruction"]) and dev.ac_alive()
        rec["xml_source"] = "accessibility" if accessibility else "uiautomator"

        labels = device_labels(dev)
        env = LabEnv(dev, labels)
        env.wh = dev.size()
        apps = sorted(labels, key=str.lower)
        agent = make_agent(a.agent, env, a.server, a.label, apps)
        agent.reset(go_home_on_reset=False)
        goal = t["instruction"]
        steps, lab_actions, ended_by = [], [], "max_rounds"
        for i in range(MAX_ROUNDS):
            why = guard.check()
            if why:
                raise MemoryAbort(why)
            st = env.get_state(wait_to_stabilize=True)
            img_path = os.path.join(raw, "Screen", f"{i}_before.jpg")
            save_jpg(st.pixels, img_path)
            xml_local = os.path.join(raw, "xml", f"{i}.xml")
            ok = dev.pull_ac_xml(xml_local) if accessibility else dev.dump_xml(xml_local)
            line = {"trace_id": t["task_id"], "index": i, "prompt": goal if i == 0 else "** XML **", "image": img_path,
                    "xml": None if accessibility else (xml_local if ok else "ERROR"),
                    "ac_xml": (xml_local if ok else "ERROR") if accessibility else None,
                    "current_activity": dev.current_activity(), "window": list(env.wh), "target": goal}
            if t.get("adb_query"):
                line["command"] = {t["adb_query"]: dev.run_lab_command(t["adb_query"])}
            env.frozen = st  # the agent sees exactly the frame taken before the XML dump
            try:
                res = agent.step(goal)
            except Exception as e:
                ended_by = f"agent_error: {type(e).__name__}: {e}"
                break
            data = res.data or {}
            lab = to_lab_action(a.agent, data, env)
            line["parsed_action"] = lab
            line["current_response"] = data.get("model_content")
            with open(trace_path, "a") as f:
                f.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
            lab_actions.append(json.dumps(lab, sort_keys=True, default=str))
            steps.append({"i": i, "screenshot": os.path.relpath(img_path, out_dir), "action": action_str(a.agent, data),
                          "lab_action": lab, "intent": (agent.history[-1][0] if a.agent == "lfm" and agent.history else
                                                        (data.get("model_content") or "")[:300]),
                          "reasoning": (data.get("model_reasoning") or "")[:500], "error": data.get("error"),
                          "latency_s": round(data.get("latency_s") or 0, 2),
                          "open_app": env.last_open_app if lab.get("action") == "Launch" else None})
            if res.done:
                ended_by = data.get("ended_by") or ("finish" if lab["action"] == "finish" else "done")
                break
            if len(lab_actions) >= 6 and len(set(lab_actions[-6:])) == 1:  # AndroidLab dectect_auto_stop
                ended_by = "auto_stop_6_repeats"
                break
            time.sleep(REQUEST_INTERVAL)
        final = os.path.join(out_dir, f"{t['task_id']}_final.jpg")
        try:
            save_jpg(env.screenshot(), final)
        except Exception:
            final = None
        rec.update(ended_by=ended_by, answer=env.interaction_cache or None, n_steps=len(steps), max_rounds=MAX_ROUNDS,
                   final_screenshot=os.path.relpath(final, ROOT) if final else None,
                   device_date_end=dev.sh("date").strip(), steps=steps)
    finally:
        dev.stop()
    rec.update(score_task(raw, t["task_id"], a.judge))
    rec["duration_s"] = round(time.time() - t0, 1)
    rec["raw_dir"] = os.path.relpath(raw, ROOT)
    json.dump(rec, open(os.path.join(out_dir, f"{t['task_id']}.json"), "w"), indent=1, ensure_ascii=False, default=str)
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", default="lfm", help="lfm | guiowl | maiui")
    ap.add_argument("--server", default="http://127.0.0.1:8122")
    ap.add_argument("--label", required=True, help="results/androidlab/<label>/")
    ap.add_argument("--tasks", default="", help="comma-separated task ids (default: all 138)")
    ap.add_argument("--shard", default="0/1", help="i/n: every n-th task starting at i (parallel emulators)")
    ap.add_argument("--serial", default="emulator-5580")
    ap.add_argument("--ram_mb", type=int, default=2048)
    ap.add_argument("--backend", default="local", help="local (AVD on this host) | docker (AndroidLab's Linux image)")
    ap.add_argument("--docker_image", default="android_eval:latest")
    ap.add_argument("--judge", default="rule", help="answer judge for query tasks: rule | record | llm:<base_url>|<model>")
    ap.add_argument("--max_swap_growth_gb", type=float, default=1.0, help="stop if swap grows more than this")
    ap.add_argument("--no_memory_guard", action="store_true", help="cloud hosts: disable the shared-Mac memory guard")
    ap.add_argument("--rescore", action="store_true", help="no device: re-judge the saved tasks of --label with --judge")
    a = ap.parse_args()
    if a.rescore:
        out_dir = os.path.join(ROOT, "results", "androidlab", a.label)
        for p in sorted(f for f in os.listdir(out_dir) if f.endswith(".json")):
            rec = json.load(open(os.path.join(out_dir, p)))
            rec.update(score_task(os.path.join(ROOT, rec["raw_dir"]), rec["task_id"], a.judge))
            json.dump(rec, open(os.path.join(out_dir, p), "w"), indent=1, ensure_ascii=False, default=str)
            print(rec["task_id"], rec["success"], rec.get("score_error") or "")
        return

    if not os.path.exists(TASKS_JSON):
        subprocess.run([LAB_PY, "-I", BRIDGE, "tasks", "--out", TASKS_JSON], check=True)
    tasks = json.load(open(TASKS_JSON))
    if a.tasks:
        want = a.tasks.split(",")
        by = {t["task_id"]: t for t in tasks}
        tasks = [by[x] for x in want]
    si, sn = (int(x) for x in a.shard.split("/"))
    tasks = tasks[si::sn]
    out_dir = os.path.join(ROOT, "results", "androidlab", a.label)
    os.makedirs(out_dir, exist_ok=True)
    dev = LabDevice(a.serial, ram_mb=a.ram_mb, backend=a.backend, docker_image=a.docker_image,
                    log_dir=os.path.join(ROOT, "logs"))
    guard = MemoryGuard(a.max_swap_growth_gb, enabled=not a.no_memory_guard)
    guard.arm()
    print(f"{len(tasks)} tasks -> {out_dir} ({a.agent} @ {a.server}, judge {a.judge}); swap at start "
          f"{guard.base:.1f} GB", flush=True)
    n = n_ok = 0
    for t in tasks:
        if os.path.exists(os.path.join(out_dir, f"{t['task_id']}.json")):
            continue
        try:
            rec = run_task(t, a, dev, guard)
        except MemoryAbort as e:
            print(f"STOPPED on {t['task_id']}: {e}; emulator shut down", flush=True)
            sys.exit(3)
        except Exception as e:
            print(f"ERR {t['task_id']}: {type(e).__name__}: {e}\n{traceback.format_exc()[-800:]}", flush=True)
            continue
        n += 1
        n_ok += bool(rec.get("success"))
        print(f"[{time.strftime('%H:%M:%S')}] {t['task_id']} {rec['ended_by']} steps={rec['n_steps']} "
              f"success={rec.get('success')} subgoals={rec.get('subgoals')} ({rec['duration_s']}s) | {n_ok}/{n}",
              flush=True)


if __name__ == "__main__":
    main()
