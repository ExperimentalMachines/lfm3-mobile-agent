"""Round 15 rollouts: Main (or a candidate) attempts pool tasks on one pool emulator; every attempt is checked.

Same agent as the AndroidWorld harness (eval/androidworld/lfm_agent.LFMScreenAgent, prompt v4, 8-step history, no
guards/notes), on the adb-only PoolEnv. Each attempt: restore the `pool_base` snapshot, seed the task's start state,
go home, let the agent act until it ends (status / answer) or hits the template's step limit, then run the checker.
Per step it stores what the model saw (resized screenshot, exact user text) and what it produced, so verified attempts
turn into training rows without re-rendering. One JSON per attempt under <out>/<run_id>/.

Usage:
  python eval/pool/run_pool.py --serial emulator-5570 --server http://127.0.0.1:8122 --split train \
      --instances 2 --temps 0,0.7,0.7,0.7 --out results/round15/rollouts/main_q8
"""
import argparse
import hashlib
import json
import os
import random
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "eval", "androidworld"))
sys.path.insert(0, os.path.join(ROOT, "train"))
sys.path.insert(0, os.path.join(ROOT, "android_world"))

import agent_format as af  # noqa: E402
from device import AGENT_LABELS as LABELS, PROFILES, Dev  # noqa: E402  (stock + apps2 apps)
from lfm_agent import LFMScreenAgent  # noqa: E402
from pool_env import PoolEnv  # noqa: E402
from simapps_cfg import SIM_LABELS  # noqa: E402
from registry import BY_NAME, TEMPLATES  # noqa: E402  (all task modules)
from tasks import prepare, settle_check  # noqa: E402


class PoolAgent(LFMScreenAgent):
    """LFMScreenAgent with the pool's launcher labels as the installed-app list and per-step recording."""

    def reset(self, go_home_on_reset: bool = False):
        self.env.reset(go_home=go_home_on_reset)
        self.history = []
        self._prev_small, self._prev_type = None, None
        self._blocks = 0
        import device as _device
        self.apps = sorted(list(LABELS) + (list(SIM_LABELS) if os.environ.get("POOL_SIMAPPS") == "1" else [])
                           + list(_device.EXTRA_APPS), key=str.lower)  # simulated apps where their servers run; the
        # app-coverage task's app (tasks_fdroid.py)
        self._rec = None

    def _query(self, goal, img, extra_messages=None, question=None, **overrides):
        if extra_messages is None and question is None and self._rec is not None and "img" not in self._rec:
            self._rec["img"] = img.copy()
            self._rec["text"] = af.user_text(goal, self.history, apps=self.apps, history_steps=self.history_steps)
            self._rec["history"] = list(self.history)
        return super()._query(goal, img, extra_messages=extra_messages, question=question, **overrides)

    def step_recorded(self, goal):
        self._rec = {}
        res = super().step(goal)
        rec, self._rec = self._rec, None
        return res, rec


def pick_profile(ep_id, profiles):
    """Deterministic per INSTANCE (template + instance; all its attempts share it), so attempts of one instance stay
    comparable for fork rows (agy cross-check 2026-11-29) and a replay (run_recovery.py) can reproduce it."""
    key = ep_id.rsplit("__", 1)[0]
    return profiles[int(hashlib.md5(key.encode()).hexdigest(), 16) % len(profiles)]


def run_attempt(dev, env, agent, t, p0, temp, out_dir, ep_id, profile="default"):
    os.makedirs(out_dir, exist_ok=True)
    t0 = time.time()
    dev.restore()
    dev.apply_profile(profile)
    p = json.loads(json.dumps(p0))
    prepare(t, dev, p, random.Random(ep_id))
    goal = t.goal(p)
    agent.temperature = temp
    agent.reset(go_home_on_reset=False)
    steps, ended_by = [], "max_steps"
    for i in range(t.max_steps):
        try:
            res, rec = agent.step_recorded(goal)
        except Exception as e:
            ended_by = f"agent_error: {type(e).__name__}: {e}"
            break
        data = res.data or {}
        img_name = f"{ep_id}_s{i:02d}.jpg"
        if rec.get("img") is not None:
            rec["img"].convert("RGB").save(os.path.join(out_dir, img_name), quality=92)
        act = data.get("parsed_action")
        reasoning = data.get("model_reasoning") or ""
        steps.append({
            "i": i, "img": img_name, "text": rec.get("text"), "history": rec.get("history"),
            "content": data.get("model_content"), "reasoning": reasoning,
            "intent": agent.history[-1][0] if agent.history else "",
            "action": act, "action_str": af.action_to_str(act) if act else None,
            "error": data.get("error"), "latency_s": round(data.get("latency_s") or 0, 2),
            "open_app": env.last_open_app if act and act.get("action_type") == "open_app" else None,
        })
        if res.done:
            ended_by = data.get("ended_by") or (f"status:{act.get('goal_status', 'complete')}" if act else "done")
            break
    answer = env.interaction_cache
    try:  # the end state as the user would see it, before the checker touches anything
        from PIL import Image as _I
        _I.fromarray(env.screenshot()).resize((540, 1200)).save(os.path.join(out_dir, f"{ep_id}_final.jpg"), quality=85)
    except Exception:
        pass
    try:
        ok, info = settle_check(t, dev, p, answer)
    except Exception as e:
        ok, info = None, f"check_error: {type(e).__name__}: {e}"
    ep = {"id": ep_id, "template": t.name, "app": t.app, "split": t.split, "params": p, "goal": goal,
          "profile": profile, "temperature": temp, "ended_by": ended_by, "answer": answer, "success": ok, "check_info": info,
          "n_steps": len(steps), "max_steps": t.max_steps, "duration_s": round(time.time() - t0, 1), "steps": steps}
    json.dump(ep, open(os.path.join(out_dir, f"{ep_id}.json"), "w"), indent=1, default=str)
    return ep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--serial", default="emulator-5570")
    ap.add_argument("--server", default="http://127.0.0.1:8122")
    ap.add_argument("--split", default="train", help="train | heldout_template | heldout_app | all")
    ap.add_argument("--templates", default="", help="comma-separated names (overrides --split)")
    ap.add_argument("--exclude", default="", help="comma-separated names to skip (e.g. quarantined)")
    ap.add_argument("--instances", type=int, default=2)
    ap.add_argument("--inst_offset", type=int, default=0)
    ap.add_argument("--temps", default="0,0.7,0.7,0.7")
    ap.add_argument("--out", required=True)
    ap.add_argument("--label", default="main_q8")
    ap.add_argument("--shard", default="0/1", help="i/n: run every n-th job starting at i (parallel emulators)")
    ap.add_argument("--profiles", default="default", help="device profiles to draw from per attempt (device.PROFILES)")
    a = ap.parse_args()
    profiles = a.profiles.split(",")
    assert all(x in PROFILES for x in profiles), f"unknown profile in {profiles}"

    dev = Dev(a.serial)
    env = PoolEnv(dev)
    agent = PoolAgent(env, server_url=a.server, name=a.label, enable_thinking=True, prompt_version="v4")
    agent.transition_pause = None
    if a.templates:
        ts = [BY_NAME[n] for n in a.templates.split(",")]
    else:
        ts = [t for t in TEMPLATES if a.split == "all" or t.split == a.split]
    skip = set(filter(None, a.exclude.split(",")))
    ts = [t for t in ts if t.name not in skip]
    temps = [float(x) for x in a.temps.split(",")]
    os.makedirs(a.out, exist_ok=True)
    done = {f[:-5] for f in os.listdir(a.out) if f.endswith(".json")}
    if os.environ.get("POOL_SKIP_IDS") and os.path.exists(os.environ["POOL_SKIP_IDS"]):  # attempts done on other hosts
        done |= set(open(os.environ["POOL_SKIP_IDS"]).read().split())
    jobs = []
    for inst in range(a.inst_offset, a.inst_offset + a.instances):
        for t in ts:
            p0 = t.gen(random.Random(f"{t.name}-pool-{inst}"))
            for k, temp in enumerate(temps):
                jobs.append((t, p0, temp, f"{t.name}__i{inst}__a{k}"))
    si, sn = (int(x) for x in a.shard.split("/"))
    jobs = jobs[si::sn]
    print(f"{len(jobs)} attempts in shard {a.shard} ({len(done)} files already in {a.out}) on {a.serial}", flush=True)
    n_ok = n = 0
    for t, p0, temp, ep_id in jobs:
        if ep_id in done:
            continue
        try:
            ep = run_attempt(dev, env, agent, t, p0, temp, a.out, ep_id, pick_profile(ep_id, profiles))
        except Exception as e:
            print(f"ERR {ep_id}: {type(e).__name__}: {e}\n{traceback.format_exc()[-600:]}", flush=True)
            continue
        n += 1
        n_ok += bool(ep["success"])
        print(f"[{time.strftime('%H:%M:%S')}] {ep_id} T={temp} {ep['ended_by']} steps={ep['n_steps']} "
              f"success={ep['success']} ({ep['duration_s']}s) | {n_ok}/{n}", flush=True)


if __name__ == "__main__":
    main()
