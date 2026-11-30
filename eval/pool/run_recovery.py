"""Round 15, round-2 recovery data (docs/preregistrations/round-15-verified-own-rollouts.md, amendment 2026-11-29
04:34 PST). Teaches what to do AFTER a mistake, which the round-1 data almost never shows (2 of 801 rows).

Two job kinds, both replayed on a fresh reset with the original attempt's setup seed:
  real   : a failed Main attempt F and a verified success S of the same instance share their first j actions on
           matching screens; F's action j is its first mistake. Replay F's actions 0..j (every screen must match F's
           recorded one, also the screen after the mistake), then the teacher continues.
  inject : a verified success S; replay its first k actions, then one injected wrong action (open another app, scroll,
           back or home: mistakes whose intent can be written literally), then the teacher continues.
The teacher (MAI-UI, as in run_teacher.py) gets the replayed steps as its own history, so it knows what was done.
Every step is recorded exactly as our model sees it (resized screenshot, v4 user text whose history includes the
replayed steps and the mistake). Replayed steps carry "replayed": true and are never training targets; only the
teacher's steps after the mistake can become rows, and only if the exact checker verifies the final state.

Usage: python eval/pool/run_recovery.py --serial emulator-5576 --server http://127.0.0.1:18082 --mode real \
         --main_dirs results/round15/rollouts/main_q8_v2 ... --succ_dirs <Main + teacher dirs> --out <dir> [--shard i/n]
"""
import argparse
import glob
import hashlib
import json
import os
import random
import sys
import time
from collections import defaultdict

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_teacher as rt  # noqa: E402  (sets up the other import paths)
import agent_format as af  # noqa: E402
from device import LABELS, Dev  # noqa: E402
from pool_env import PoolEnv  # noqa: E402
from registry import BY_NAME  # noqa: E402  (all task modules)
from tasks import prepare, settle_check  # noqa: E402

INV_SCROLL = {"down": "up", "up": "down", "left": "right", "right": "left"}  # our content direction -> finger swipe


def thumb_img(img):
    im = img.convert("L")
    w, h = im.size
    im = im.crop((0, int(h * 0.04), w, h))  # drop the status bar (clock, icons), as data/round15_rows.py does
    return np.asarray(im.resize((72, 160)), dtype=np.float32)


def thumb_file(path):
    return thumb_img(Image.open(path))


def same_action(x, y):
    if not x or not y or x.get("action_type") != y.get("action_type"):
        return False
    if "point_2d" in x and "point_2d" in y:
        return abs(x["point_2d"][0] - y["point_2d"][0]) <= 40 and abs(x["point_2d"][1] - y["point_2d"][1]) <= 40
    return {k: v for k, v in x.items() if k != "action_type"} == {k: v for k, v in y.items() if k != "action_type"}


def to_exec(a, W, H):
    t = a["action_type"]
    if t in ("click", "long_press"):
        x, y = af.norm_to_px(a["point_2d"], W, H)
        return rt.Act(action_type=t, x=x, y=y)
    return rt.Act(action_type=t, text=a.get("text"), direction=a.get("direction"), app_name=a.get("app_name"))


def to_teacher_step(intent, a):
    """Our action -> a MAI-UI history entry (thinking + action_json with [0,1] coordinates)."""
    t = a["action_type"]
    if t in ("click", "long_press"):
        j = {"action": t, "coordinate": [a["point_2d"][0] / 1000, a["point_2d"][1] / 1000]}
    elif t == "input_text":
        j = {"action": "type", "text": a.get("text", "")}
    elif t == "scroll":
        j = {"action": "swipe", "direction": INV_SCROLL.get(a.get("direction"), "up")}
    elif t == "open_app":
        j = {"action": "open", "text": a.get("app_name", "")}
    elif t in ("navigate_back", "navigate_home", "keyboard_enter"):
        j = {"action": "system_button", "button": {"navigate_back": "back", "navigate_home": "home", "keyboard_enter": "enter"}[t]}
    else:
        j = {"action": "wait"}
    return {"thinking": intent, "action_json": j}


VERDICTS = {}  # --verdicts: {episode id: true/false} from the blinded judge, for app-coverage (fd_) episodes without a checker


def load(dirs):
    eps = []
    for d in dirs:
        for f in glob.glob(os.path.join(d, "*.json")):
            try:
                e = json.load(open(f))
            except Exception:
                continue
            if e.get("success") is None and str(e.get("template", "")).startswith("fd_") and e.get("id") in VERDICTS:
                e["success"] = bool(VERDICTS[e["id"]])
            if e.get("split") != "train" or e.get("success") is None or str(e.get("ended_by", "")).startswith("agent_error"):
                continue
            if not all(s.get("action") and s.get("img") for s in e["steps"]):
                continue
            e["_dir"] = d
            eps.append(e)
    return sorted(eps, key=lambda e: (e["id"], e["_dir"]))  # same job order in every shard


def img_path(e, s):
    return os.path.join(e["_dir"], s["img"])


def real_jobs(main_eps, succ_eps, match):
    """(failed attempt, mistake index j): longest shared prefix with any verified success, on matching screens."""
    succ = defaultdict(list)
    for e in succ_eps:
        if e["success"] and not e.get("teacher"):  # Main paths only: teacher attempts reach apps another way (drawer
            succ[(e["template"], e["id"].split("__")[1])].append(e)  # swipe), so every split would look like a mistake
    jobs, seen = [], set()
    for f in main_eps:
        if f["success"] or f.get("teacher"):
            continue
        key = (f["template"], f["id"].split("__")[1])
        best = None
        for s in succ.get(key, []):
            j = 0
            while j < min(len(f["steps"]), len(s["steps"])) and same_action(f["steps"][j]["action"], s["steps"][j]["action"]):
                j += 1
            if j >= min(len(f["steps"]), len(s["steps"])):
                continue  # no split inside both attempts
            if float(np.abs(thumb_file(img_path(f, f["steps"][j])) - thumb_file(img_path(s, s["steps"][j]))).mean()) > match:
                continue  # different screens at the split: not the same situation
            if best is None or j > best:
                best = j
        if best is None or best + 1 >= len(f["steps"]):
            continue  # need the recorded screen after the mistake to verify the replay
        m = f["steps"][best]["action"]
        if m["action_type"] == "open_app" and str(m.get("app_name", "")).lower() == str(BY_NAME[key[0]].app).lower():
            continue  # opening the task's own app is a valid alternative path, not a mistake
        if any(same_action(m, s["steps"][best]["action"]) for s in succ[key] if len(s["steps"]) > best):
            continue  # some verified success took this same action here: not a mistake
        sig = (key, tuple(json.dumps(f["steps"][k]["action"], sort_keys=True) for k in range(best + 1)))
        if sig in seen:
            continue
        seen.add(sig)
        jobs.append({"kind": "real", "template": key[0], "inst": key[1], "src": f, "j": best})
    return jobs


def done_jobs(main_eps, per_instance):
    """Premature "done": a failed Main attempt that ended by saying done (or answering) while the checker says it is
    not done is the largest failure mode (220 of 388 failures in main_q8_v2). Replay its steps up to that point
    WITHOUT the final done/answer; the teacher continues from the same screen. A verified continuation teaches "not
    done yet: do X" on exactly the screens where Main stops too early."""
    jobs, per = [], defaultdict(int)
    for f in main_eps:  # sorted by id: the greedy attempt (a0) of an instance comes first
        if f["success"] or f.get("teacher") or not str(f["ended_by"]).startswith(("status:complete", "answer")):
            continue
        j = len(f["steps"]) - 1
        if j < 1 or f["steps"][j]["action"]["action_type"] not in ("status", "answer"):
            continue
        key = (f["template"], f["id"].split("__")[1])
        if per[key] >= per_instance:
            continue
        per[key] += 1
        jobs.append({"kind": "done", "template": key[0], "inst": key[1], "src": f, "j": j})
    return jobs


ENV_INTERRUPTS = {  # app-agnostic interruptions the AGENT did not cause (no history line): it must notice and recover
    "shade": "cmd statusbar expand-notifications",
    "quick_settings": "cmd statusbar expand-settings",
    "recents": "input keyevent KEYCODE_APP_SWITCH",
}


def env_jobs(succ_eps, per_instance, seed):
    """Environment interruptions (owner + agy review 2026-11-30: dialogs/overlays transfer across apps): replay a
    verified success for k steps, then the system opens the notification shade / quick settings / recents; the teacher
    continues. Separate from inject_jobs so its job list (and ids) stay unchanged."""
    rng = random.Random(seed)
    by = defaultdict(list)
    for e in succ_eps:
        if e["success"] and not e.get("teacher") and len(e["steps"]) >= 3:
            by[(e["template"], e["id"].split("__")[1])].append(e)
    jobs = []
    for key, es in sorted(by.items()):
        e = sorted(es, key=lambda x: x["id"])[0]
        for _ in range(per_instance):
            k = rng.randint(1, len(e["steps"]) - 2)
            jobs.append({"kind": "env", "template": key[0], "inst": key[1], "src": e, "j": k,
                         "env": rng.choice(sorted(ENV_INTERRUPTS))})
    return jobs


def inject_jobs(succ_eps, per_instance, seed):
    rng = random.Random(seed)
    by = defaultdict(list)
    for e in succ_eps:
        if e["success"] and not e.get("teacher") and len(e["steps"]) >= 3:
            by[(e["template"], e["id"].split("__")[1])].append(e)
    jobs = []
    for key, es in sorted(by.items()):
        e = sorted(es, key=lambda x: x["id"])[0]
        for _ in range(per_instance):
            k = rng.randint(1, len(e["steps"]) - 2)  # after >= 1 real step, before the last one
            t = BY_NAME[key[0]]
            others = sorted(lab for lab in LABELS if lab.lower() != str(t.app).lower())
            kind = rng.choice(["open_app", "scroll", "navigate_back", "navigate_home"])
            if kind == "open_app":
                app = rng.choice(others)
                a, intent = {"action_type": "open_app", "app_name": app}, f"Open the {app} app."
            elif kind == "scroll":
                d = rng.choice(["down", "up"])
                a, intent = {"action_type": "scroll", "direction": d}, f"Scroll {d}."
            elif kind == "navigate_back":
                a, intent = {"action_type": "navigate_back"}, "Go back."
            else:
                a, intent = {"action_type": "navigate_home"}, "Go to the home screen."
            jobs.append({"kind": "inject", "template": key[0], "inst": key[1], "src": e, "j": k, "inject": a,
                         "inject_intent": intent})
    return jobs


def _subset(want, got):
    """Every generated value is in the source attempt's params; setup() may add keys, also inside nested dicts (e.g. a
    calendar event's "day"), so plain equality rejected every such task (2026-11-29 22:10 PHT)."""
    if isinstance(want, dict):
        return isinstance(got, dict) and all(k in got and _subset(v, got[k]) for k, v in want.items())
    if isinstance(want, list):
        return isinstance(got, list) and len(want) == len(got) and all(_subset(x, y) for x, y in zip(want, got))
    return want == got


def run_job(dev, env, server, job, temp, out_dir, ep_id, match, extra_steps, teacher="maiui8b", thinking="low"):
    t = BY_NAME[job["template"]]
    src = job["src"]
    t0 = time.time()
    p0 = t.gen(random.Random(f"{t.name}-pool-{int(job['inst'][1:])}"))
    want = json.loads(json.dumps(p0, default=str))  # only the generated keys: setup() adds others (people, truth, t0)
    if not _subset(want, src["params"]):
        return None, "params differ from the source attempt"
    dev.restore()
    dev.apply_profile(src.get("profile", "default"))  # the source attempt's device profile
    p = json.loads(json.dumps(p0))
    prepare(t, dev, p, random.Random(src["id"]))  # the source attempt's setup seed: same start state
    env.reset()
    goal = t.goal(p)
    hist_teacher, hist_ours, steps = [], [], []
    n_replay = job["j"] + 1 if job["kind"] == "real" else job["j"]  # done: steps before the final done; inject: k steps
    for k in range(n_replay):  # replay the source attempt's own steps, checking every screen
        s = src["steps"][k]
        st = env.get_state(wait_to_stabilize=True)
        raw = Image.fromarray(st.pixels).convert("RGB")
        diff = float(np.abs(thumb_img(raw) - thumb_file(img_path(src, s))).mean())
        if diff > match:
            return None, f"replay screen mismatch at step {k} ({diff:.1f})"
        H, W = st.pixels.shape[:2]
        env.execute_action(to_exec(s["action"], W, H))
        time.sleep(2.0)
        steps.append({"i": k, "replayed": True, "from": src["id"], "img": None, "intent": s.get("intent", ""),
                      "action": s["action"], "action_str": af.action_to_str(s["action"])})
        hist_teacher.append(to_teacher_step(s.get("intent", ""), s["action"]))
        hist_ours.append((s.get("intent", ""), af.action_to_str(s["action"])))
    if job["kind"] in ("real", "done"):  # real: the screen after the mistake; done: the screen where F said done
        st = env.get_state(wait_to_stabilize=True)
        nxt = src["steps"][job["j"] + 1] if job["kind"] == "real" else src["steps"][job["j"]]
        diff = float(np.abs(thumb_img(Image.fromarray(st.pixels)) - thumb_file(img_path(src, nxt))).mean())
        if diff > match:
            return None, f"screen after the replay differs ({diff:.1f})"
    elif job["kind"] == "env":  # the system interrupts; not the agent's action, so no history line
        dev.sh(ENV_INTERRUPTS[job["env"]])
        time.sleep(2.0)
        steps.append({"i": len(steps), "replayed": True, "injected": True, "img": None, "intent": "",
                      "action": None, "env_interrupt": job["env"], "action_str": f"(system: {job['env']})"})
    else:  # one injected wrong action
        st = env.get_state(wait_to_stabilize=True)
        H, W = st.pixels.shape[:2]
        a = job["inject"]
        env.execute_action(to_exec(a, W, H))
        time.sleep(2.0)
        steps.append({"i": len(steps), "replayed": True, "injected": True, "img": None, "intent": job["inject_intent"],
                      "action": a, "action_str": af.action_to_str(a)})
        hist_teacher.append(to_teacher_step(job["inject_intent"], a))
        hist_ours.append((job["inject_intent"], af.action_to_str(a)))
    mistake_at = len(steps) - 1
    ended_by = "max_steps"
    budget = max(4, t.max_steps - len(steps)) + extra_steps
    for _ in range(budget):
        i = len(steps)
        st = env.get_state(wait_to_stabilize=True)
        raw = Image.fromarray(st.pixels).convert("RGB")
        H, W = st.pixels.shape[:2]
        gem_model = teacher
        if teacher == "gemini":  # Gemini sees our history format (replayed steps included), as in run_teacher.py
            g, reply = rt.gem.query(goal, rt.APPS, hist_ours, af.resize_screenshot(raw, af.MAX_PIXELS), thinking)
            if g is None:
                ended_by = "teacher_unparseable"
                steps.append({"i": i, "teacher_error": str(reply)[:400]})
                break
            parsed, gem_model = {"thinking": str(g.get("thought", "")), "action_json": g["action"]}, g.get("_model")
            ours, ex = rt.gem.to_ours(g["action"], W, H, rt.resolve_label, rt.Act, af.norm_to_px)
            if ours is None:
                ended_by = f"unusable: {ex}"
                break
            intent = (str(g.get("intent", "")).strip()[:120]) or rt.intent_of("", ours)
        else:
            h2, w2 = af.smart_resize(raw.height, raw.width, max_pixels=1048576)
            parsed, reply = rt.query(server, goal, raw.resize((w2, h2), Image.BICUBIC), hist_teacher, temp)
            if parsed is None:
                ended_by = "teacher_unparseable"
                break
            ours, ex = rt.to_ours(parsed["action_json"], W, H)
            if ours is None:
                ended_by = f"unusable: {ex}"
                break
            intent = rt.intent_of(parsed.get("thinking", ""), ours)
        img_name = f"{ep_id}_s{i:02d}.jpg"
        af.resize_screenshot(raw, af.MAX_PIXELS).save(os.path.join(out_dir, img_name), quality=92)
        text = af.user_text(goal, hist_ours, apps=rt.APPS, history_steps=af.HISTORY_STEPS)
        steps.append({"i": i, "img": img_name, "text": text, "history": list(hist_ours), "content": reply[-600:],
                      "reasoning": parsed.get("thinking", "")[-600:], "intent": intent, "action": ours,
                      "action_str": af.action_to_str(ours), "error": None, "teacher_action": parsed["action_json"],
                      "teacher_model": gem_model})
        hist_teacher.append(parsed)
        hist_ours.append((intent, af.action_to_str(ours)))
        if ours["action_type"] == "status":
            ended_by = f"status:{ours['goal_status']}"
            break
        try:
            env.execute_action(ex)
        except Exception as e:
            steps[-1]["error"] = f"execute_failed: {e}"
        time.sleep(1.0)
        if ours["action_type"] == "answer":
            ended_by = "answer"
            break
    answer = env.interaction_cache
    try:
        Image.fromarray(env.screenshot()).resize((540, 1200)).save(os.path.join(out_dir, f"{ep_id}_final.jpg"), quality=85)
    except Exception:
        pass
    try:
        ok, info = settle_check(t, dev, p, answer)
    except Exception as e:
        ok, info = None, f"check_error: {type(e).__name__}: {e}"
    if ended_by.startswith(("unusable", "teacher_unparseable")):
        ok = False
    ep = {"id": ep_id, "template": t.name, "app": t.app, "split": t.split, "params": p, "goal": goal,
          "teacher": teacher if teacher != "gemini" else f"{rt.gem.MODEL}/{thinking}",
          "profile": src.get("profile", "default"), "recovery": {"kind": job["kind"], "from": src["id"], "from_dir": src["_dir"], "mistake_step": mistake_at,
                       "mistake": ("premature " + src["steps"][job["j"]]["action_str"]) if job["kind"] == "done"
                       else steps[mistake_at]["action_str"]},
          "temperature": temp, "ended_by": ended_by, "answer": answer, "success": ok, "check_info": info,
          "n_steps": len(steps), "max_steps": t.max_steps + extra_steps, "duration_s": round(time.time() - t0, 1),
          "steps": steps}
    dst = os.path.join(out_dir, f"{ep_id}.json")  # atomic: a runner killed mid-write leaves no truncated episode
    with open(dst + ".tmp", "w") as fh:
        json.dump(ep, fh, indent=1, default=str)
    os.replace(dst + ".tmp", dst)
    return ep, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--serial", default="emulator-5576")
    ap.add_argument("--server", default="http://127.0.0.1:18082")
    ap.add_argument("--mode", choices=["real", "inject", "done", "env"], required=True)
    ap.add_argument("--main_dirs", nargs="+", required=True, help="Main rollouts (failed attempts to recover)")
    ap.add_argument("--succ_dirs", nargs="+", required=True, help="dirs with verified successes (Main and teacher)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--temps", default="0,0.7")
    ap.add_argument("--match", type=float, default=5.0, help="max mean abs diff of 72x160 grey thumbnails on replay")
    ap.add_argument("--extra_steps", type=int, default=5)
    ap.add_argument("--per_instance", type=int, default=1, help="inject: injected mistakes per solved instance")
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--teacher", default="maiui8b", choices=["maiui8b", "gemini"], help="gemini: gemini_teacher.py (API or agy)")
    ap.add_argument("--thinking", default="low")
    ap.add_argument("--templates", default="", help="comma-separated: only jobs of these templates")
    ap.add_argument("--skip_templates", default="", help="comma-separated: no jobs of these templates (deferred to a last pass)")
    ap.add_argument("--verdicts", default="", help="JSON {episode id: success bool} from the judge (app-coverage episodes)")
    a = ap.parse_args()
    if a.verdicts:
        VERDICTS.update(json.load(open(a.verdicts)))
    main_eps, succ_eps = load(a.main_dirs), load(a.succ_dirs)
    jobs = {"real": lambda: real_jobs(main_eps, succ_eps, 3.0), "inject": lambda: inject_jobs(succ_eps, a.per_instance, 15),
            "done": lambda: done_jobs(main_eps, a.per_instance), "env": lambda: env_jobs(succ_eps, a.per_instance, 23)}[a.mode]()
    if a.templates:
        keep_t = set(a.templates.split(","))
        jobs = [j for j in jobs if j["template"] in keep_t]
    if a.skip_templates:
        skip_t = set(a.skip_templates.split(","))
        jobs = [j for j in jobs if j["template"] not in skip_t]
    si, sn = (int(x) for x in a.shard.split("/"))
    jobs = jobs[si::sn][:a.limit or None]
    temps = [float(x) for x in a.temps.split(",")]
    os.makedirs(a.out, exist_ok=True)
    done = {f[:-5] for f in os.listdir(a.out) if f.endswith(".json")}
    print(f"{a.mode}: {len(jobs)} jobs in shard {a.shard}", flush=True)
    dev = Dev(a.serial)
    env = PoolEnv(dev)
    n = ok = skipped = 0
    for job in jobs:
        tag = {"real": "r", "inject": "j", "done": "d", "env": "e"}[job["kind"]]
        src_tag = hashlib.md5(job["src"]["_dir"].encode()).hexdigest()[:4]  # the same attempt id exists on several hosts
        base = f"{job['template']}__{job['inst']}__{tag}{job['src']['id'].split('__')[-1]}s{job['j']}x{src_tag}"
        for k, tp in enumerate(temps):
            ep_id = f"{base}t{k}"
            if ep_id in done:
                continue
            try:
                ep, why = run_job(dev, env, a.server, job, tp, a.out, ep_id, a.match, a.extra_steps, a.teacher, a.thinking)
            except Exception as e:
                print(f"ERR {ep_id}: {type(e).__name__}: {e}", flush=True)
                break
            if ep is None:
                skipped += 1
                print(f"SKIP {ep_id}: {why}", flush=True)
                break  # the replay does not reproduce: no point retrying at another temperature
            n += 1
            ok += bool(ep["success"])
            print(f"[{time.strftime('%H:%M:%S')}] {ep_id} T={tp} mistake={ep['recovery']['mistake']} {ep['ended_by']} "
                  f"steps={ep['n_steps']} success={ep['success']} ({ep['duration_s']}s) | {ok}/{n} skipped {skipped}", flush=True)
            if ep["success"]:
                break


if __name__ == "__main__":
    main()
