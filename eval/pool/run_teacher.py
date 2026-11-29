"""Round 15 teacher demonstrations: a stronger open-weight GUI agent attempts the train-pool task instances that Main
never solved; only attempts the exact checker verifies are kept (then reviewed, see data/round15_rows.py / audit).

Teacher = MAI-UI (Tongyi-MAI, Apache-2.0) with its official mobile system prompt, except that the "Available Apps" list
is the pool device's real launcher labels (the official list is AndroidWorld's apps). Every teacher action is converted
to OUR action space and executed with OUR semantics (eval/pool/pool_env.py), and each step is recorded exactly as our
model would have seen it: our resized screenshot, our v4 user text (goal, installed apps, the teacher's earlier steps
as "intent -> action" lines), our action JSON and a one-line intent from the teacher's thinking. A teacher action our
model cannot produce (drag, double click, menu) ends the attempt as unusable.

Instances: train-split (template, instance) pairs with no verified success among the given Main rollout dirs.
Usage: python eval/pool/run_teacher.py --serial emulator-5570 --server http://127.0.0.1:18082 \
         --main_dirs results/round15/rollouts/main_q8_v2 --out results/round15/rollouts/teacher_maiui8b [--shard i/n]
"""
import argparse
import glob
import json
import os
import random
import re
import sys
import time
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "eval", "androidworld"))
sys.path.insert(0, os.path.join(ROOT, "train"))
sys.path.insert(0, os.path.join(ROOT, "android_world"))

import requests  # noqa: E402
from PIL import Image  # noqa: E402

import agent_format as af  # noqa: E402
import gemini_teacher as gem  # noqa: E402
import maiui_agent as mu  # noqa: E402
from device import AGENT_LABELS as LABELS, PROFILES, Dev  # noqa: E402  (stock + apps2 apps)
from pool_env import PoolEnv, resolve_label  # noqa: E402
from run_pool import pick_profile  # noqa: E402
from registry import BY_NAME  # noqa: E402  (all task modules)
from tasks import prepare, settle_check  # noqa: E402

from simapps_cfg import SIM_LABELS  # noqa: E402
APPS = sorted(list(LABELS) + (list(SIM_LABELS) if os.environ.get("POOL_SIMAPPS") == "1" else []), key=str.lower)
SYSTEM = re.sub(r"- Available Apps: `\[.*?\]`\.", "- Available Apps: `" + json.dumps(APPS) + "`.", mu.SYSTEM_PROMPT, flags=re.S)
assert "Markor" not in SYSTEM and "Habits" in SYSTEM, "app list not replaced"


class Act:  # minimal JSONAction stand-in for PoolEnv.execute_action
    def __init__(self, **kw):
        self.action_type = kw.get("action_type")
        self.x, self.y = kw.get("x"), kw.get("y")
        self.text, self.direction, self.app_name = kw.get("text"), kw.get("direction"), kw.get("app_name")


_VERB = r"(?:tap|click|open|launch|type|enter|input|scroll|swipe|press|select|choose|go back|return|navigate|long[- ]press|wait|toggle|turn|set|check|mark|save|confirm|answer)"


def intent_of(thinking: str, action: dict) -> str:
    """One short imperative intent like Main's ("Open the Calculator app."), from the teacher's thinking."""
    t = re.sub(r"\s+", " ", (thinking or "").replace("Thought:", " ")).strip()
    sents = [x.strip() for x in re.split(r"(?<=[.!?])\s+", t) if x.strip()]
    for x in reversed(sents):  # MAI-UI ends with a one-sentence summary of the next action
        m = re.search(r"(?:^|\bto |\bi'?ll |\blet me |\bwill |\bnow |\bthen |\bshould |\bmust |\bcan )(" + _VERB + r"\b[^.!?]*)", x, re.I)
        if m:
            x2 = re.split(r",? (?:to (?!the\b|a\b|an\b|my\b|its\b)(?=[a-z])[a-z]+\b|which\b|so that\b|in order to\b|because\b|progressing\b|thereby\b)", m.group(1))[0]
            x2 = x2.strip().rstrip(".,")
            return (x2[0].upper() + x2[1:] + ".")[:120]
    fallback = {"click": "Tap the element.", "long_press": "Long press the element.", "input_text": "Type the text.",
                "scroll": f"Scroll {action.get('direction', 'down')}.", "open_app": f"Open the {action.get('app_name', '')} app.",
                "navigate_back": "Go back.", "navigate_home": "Go to the home screen.", "keyboard_enter": "Press enter.",
                "wait": "Wait for the screen to load.", "answer": "Answer the question.", "status": "The task is complete."}
    return fallback.get(action.get("action_type"), "")


def to_ours(a: dict, W: int, H: int):
    """MAI-UI action json -> (our action dict, executable Act) or (None, reason)."""
    t = a.get("action")
    pt = lambda c: [max(0, min(1000, round(float(c[0]) * 1000))), max(0, min(1000, round(float(c[1]) * 1000)))]  # noqa: E731
    if t in ("click", "long_press"):
        p = pt(a["coordinate"])
        x, y = af.norm_to_px(p, W, H)
        return {"action_type": t, "point_2d": p}, Act(action_type=t, x=x, y=y)
    if t == "type":
        return {"action_type": "input_text", "text": str(a.get("text", ""))}, Act(action_type="input_text", text=str(a.get("text", "")))
    if t == "open":
        lab = resolve_label(str(a.get("text", "")))
        if lab is None:
            return None, f"unknown app {a.get('text')!r}"
        return {"action_type": "open_app", "app_name": lab}, Act(action_type="open_app", app_name=lab)
    if t == "swipe":  # MAI-UI names the finger direction; our scroll names the content direction
        d = {"up": "down", "down": "up", "left": "right", "right": "left"}.get(str(a.get("direction", "")).lower())
        if d is None:
            return None, f"bad swipe {a}"
        return {"action_type": "scroll", "direction": d}, Act(action_type="scroll", direction=d)
    if t == "system_button":
        m = {"back": "navigate_back", "home": "navigate_home", "enter": "keyboard_enter"}.get(str(a.get("button", "")).lower())
        if m is None:
            return None, f"unsupported button {a.get('button')}"
        return {"action_type": m}, Act(action_type=m)
    if t == "wait":
        return {"action_type": "wait"}, Act(action_type="wait")
    if t == "answer":
        return {"action_type": "answer", "text": str(a.get("text", ""))}, Act(action_type="answer", text=str(a.get("text", "")))
    if t == "terminate":
        st = "complete" if str(a.get("status", "success")).lower() in ("success", "complete") else "infeasible"
        return {"action_type": "status", "goal_status": st}, None
    return None, f"unsupported action {t}"


def query(server, goal, cur_png, history, temperature):
    msgs = [{"role": "system", "content": [{"type": "text", "text": SYSTEM}]},
            {"role": "user", "content": [{"type": "text", "text": goal}]}]
    for st in history:
        msgs.append({"role": "assistant", "content": [{"type": "text", "text": mu.to_response(st)}]})
    msgs.append({"role": "user", "content": [{"type": "image_url", "image_url": {"url": mu._b64(cur_png)}}]})
    for _ in range(3):
        r = requests.post(f"{server}/v1/chat/completions", json={"messages": msgs, "temperature": temperature, "top_p": 1.0,
                                                                  "max_tokens": 2048, "seed": random.randint(0, 10 ** 6)}, timeout=600)
        r.raise_for_status()
        reply = (r.json()["choices"][0]["message"].get("content") or "").strip()
        try:
            p = mu.parse(reply)
        except Exception:
            p = None
        if p is not None:
            return p, reply
    return None, reply


def run_attempt(dev, env, server, t, p0, temp, out_dir, ep_id, max_pixels=1048576, teacher="maiui8b", thinking="low",
                profile="default"):
    os.makedirs(out_dir, exist_ok=True)
    t0 = time.time()
    dev.restore()  # clean pool_base start, as run_pool.py does (missing until 2026-11-29 04:45 PST: round-1 teacher
    # attempts started from the previous attempt's leftovers; still checked against the post-setup snapshot p["_s0"])
    dev.apply_profile(profile)  # device profile (run_pool.pick_profile); teacher attempts before 11-29 21:30 PHT: default
    p = json.loads(json.dumps(p0))
    prepare(t, dev, p, random.Random(ep_id))
    env.reset()
    goal = t.goal(p)
    hist_teacher, hist_ours, steps, ended_by = [], [], [], "max_steps"
    for i in range(t.max_steps):
        st = env.get_state(wait_to_stabilize=True)
        raw = Image.fromarray(st.pixels).convert("RGB")
        H, W = st.pixels.shape[:2]
        if teacher.startswith("gemini"):  # Gemini answers in our action space with its own intent (gemini_teacher.py)
            import device as _device
            g, reply = gem.query(goal, sorted(APPS + list(_device.EXTRA_APPS), key=str.lower), hist_ours,
                                 af.resize_screenshot(raw, af.MAX_PIXELS), thinking)
            if g is None:
                ended_by = "teacher_unparseable"
                steps.append({"i": i, "teacher_error": str(reply)[:400]})
                break
            parsed = {"thinking": str(g.get("thought", "")), "action_json": g["action"]}
            gem_model = g.get("_model")
            ours, ex = gem.to_ours(g["action"], W, H, resolve_label, Act, af.norm_to_px)
            if ours is None:
                ended_by = f"unusable: {ex}"
                break
            intent = (str(g.get("intent", "")).strip()[:120]) or intent_of("", ours)
        else:
            h2, w2 = af.smart_resize(raw.height, raw.width, max_pixels=max_pixels)
            parsed, reply = query(server, goal, raw.resize((w2, h2), Image.BICUBIC), hist_teacher, temp)
            if parsed is None:
                ended_by = "teacher_unparseable"
                break
            ours, ex = to_ours(parsed["action_json"], W, H)
            if ours is None:
                ended_by = f"unusable: {ex}"
                break
            intent = intent_of(parsed.get("thinking", ""), ours)
        img_name = f"{ep_id}_s{i:02d}.jpg"
        af.resize_screenshot(raw, af.MAX_PIXELS).save(os.path.join(out_dir, img_name), quality=92)
        text = af.user_text(goal, hist_ours, apps=APPS, history_steps=af.HISTORY_STEPS)
        steps.append({"i": i, "img": img_name, "text": text, "history": list(hist_ours), "content": reply[-600:],
                      "reasoning": parsed.get("thinking", "")[-600:], "intent": intent, "action": ours,
                      "action_str": af.action_to_str(ours), "error": None, "teacher_action": parsed["action_json"],
                      "teacher_model": gem_model if teacher.startswith("gemini") else teacher})
        hist_teacher.append(parsed)
        hist_ours.append((intent, af.action_to_str(ours)))
        if ours["action_type"] == "answer" and t.answer:
            steps[-1]["teacher_answer_text"] = ours["text"]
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
    ep = {"id": ep_id, "template": t.name, "app": t.app, "split": t.split, "params": p, "goal": goal, "teacher": teacher if not teacher.startswith("gemini") else f"{gem.MODEL}/{thinking}", "profile": profile,
          "temperature": temp, "ended_by": ended_by, "answer": answer, "success": ok, "check_info": info,
          "n_steps": len(steps), "max_steps": t.max_steps, "duration_s": round(time.time() - t0, 1), "steps": steps}
    json.dump(ep, open(os.path.join(out_dir, f"{ep_id}.json"), "w"), indent=1, default=str)
    return ep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--serial", default="emulator-5570")
    ap.add_argument("--server", default="http://127.0.0.1:18082")
    ap.add_argument("--main_dirs", nargs="+", default=[])
    ap.add_argument("--fresh", default="", help="OFFSET:N = instances iOFFSET..iOFFSET+N-1 of --templates, without Main attempts "
                    "(for templates Main almost never solves, e.g. the long simulated-app tasks)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--temps", default="0,0.7")
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--teacher", default="maiui8b", help="maiui8b (server) or gemini (API, gemini_teacher.py)")
    ap.add_argument("--thinking", default="low", help="Gemini thinking level")
    ap.add_argument("--templates", default="", help="only these templates (comma-separated)")
    ap.add_argument("--profiles", default="default", help="device profiles per instance (run_pool.pick_profile)")
    a = ap.parse_args()
    profiles = a.profiles.split(",")
    assert all(x in PROFILES for x in profiles), f"unknown profile in {profiles}"
    seen = defaultdict(list)
    for d in a.main_dirs:
        for f in glob.glob(os.path.join(d, "*.json")):
            e = json.load(open(f))
            if e.get("split") == "train" and not str(e.get("ended_by", "")).startswith("agent_error"):
                seen[(e["template"], e["id"].split("__")[1])].append(bool(e.get("success")))
    todo = sorted(k for k, v in seen.items() if v and not any(v))
    if a.fresh:
        off, nn = (int(x) for x in a.fresh.split(":"))
        assert a.templates, "--fresh needs --templates"
        todo = [(tm, f"i{k}") for tm in a.templates.split(",") for k in range(off, off + nn)]  # given order (breadth-first lists)
    if a.templates:
        todo = [k for k in todo if k[0] in set(a.templates.split(","))]
    si, sn = (int(x) for x in a.shard.split("/"))
    temps = [float(x) for x in a.temps.split(",")]
    jobs = [(tm, inst, k, tp) for tm, inst in todo[si::sn] for k, tp in enumerate(temps)]  # shard by instance
    if a.limit:
        jobs = jobs[:a.limit]
    os.makedirs(a.out, exist_ok=True)
    done = {f[:-5] for f in os.listdir(a.out) if f.endswith(".json")}
    if os.environ.get("POOL_SKIP_IDS") and os.path.exists(os.environ["POOL_SKIP_IDS"]):  # attempts done on other hosts
        done |= set(open(os.environ["POOL_SKIP_IDS"]).read().split())
    print(f"{len(todo)} never-solved instances; {len(jobs)} teacher attempts in shard {a.shard}", flush=True)
    dev, n, ok = Dev(a.serial), 0, 0
    env = PoolEnv(dev)
    solved = set()
    for tm, inst, k, tp in jobs:
        ep_id = f"{tm}__{inst}__t{k}"
        if ep_id in done or (tm, inst) in solved:
            continue
        t = BY_NAME[tm]
        p0 = t.gen(random.Random(f"{t.name}-pool-{int(inst[1:])}"))   # the same instance Main attempted
        try:
            ep = run_attempt(dev, env, a.server, t, p0, tp, a.out, ep_id, teacher=a.teacher, thinking=a.thinking,
                             profile=pick_profile(ep_id, profiles))
        except Exception as e:
            print(f"ERR {ep_id}: {type(e).__name__}: {e}", flush=True)
            continue
        n += 1
        ok += bool(ep["success"])
        if ep["success"]:
            solved.add((tm, inst))
        print(f"[{time.strftime('%H:%M:%S')}] {ep_id} T={tp} {ep['ended_by']} steps={ep['n_steps']} success={ep['success']} "
              f"({ep['duration_s']}s) | {ok}/{n}", flush=True)


if __name__ == "__main__":
    main()
