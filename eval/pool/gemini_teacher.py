"""Round 15: Gemini (API) as a teacher for pool tasks, next to MAI-UI (run_teacher.py --teacher gemini).

Gemini sees the goal, the installed apps, its own earlier steps ("intent -> action") and the current screenshot, and
answers in OUR action space directly (JSON), with a one-line intent. Points are asked in Gemini's native convention
([y, x], 0-1000) and converted to our point_2d ([x, y], 0-1000). Every action runs through OUR executor
(pool_env.py); the exact checker decides success, exactly as for MAI-UI.

Keys: ~/.config/lfm3/gemini_key, then ~/.config/lfm3/gemini_key2 when the first is out of quota (never logged).
Backend GEMINI_BACKEND=agy: the same prompt through the Antigravity CLI (`agy`, the owner's account quota, not the
free-tier API keys); agy views the screenshot as a file (screen.jpg in a fresh temp dir) with its file tool, in plan
mode and sandboxed, one call per step. Models then name agy models without the thinking suffix (default
gemini-4-hydrogen, then gemini-3.8-flash).
"""
import base64
import io
import json
import re
import os
import random
import time

import shutil
import subprocess
import tempfile

import requests

# 3.8 first; 3.6 when 3.8 is overloaded (503 "high demand" / no reply, seen 2026-11-29 14:55 PHT). Each step records
# the model that produced it.
MODELS = os.environ.get("GEMINI_TEACHER_MODELS", "gemini-3.8-flash,gemini-3.6-flash").split(",")
MODEL = MODELS[0]
_DOWN = {}  # model -> time until which it is skipped after a 503 / no reply (re-probed after 5 min)
URL = "https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent"
KEY_FILES = [os.path.expanduser("~/.config/lfm3/gemini_key"), os.path.expanduser("~/.config/lfm3/gemini_key2")]

SYSTEM = """You operate an Android phone to complete the user's goal, one action per turn.
Each turn you get the goal, the installed apps, your previous steps, and a screenshot of the current screen.
Reply with ONE JSON object: {"thought": "<short reasoning about the screen and the next step>",
 "intent": "<one short imperative sentence describing this action, e.g. 'Open the Settings app.'>",
 "action": <one action>}
Actions (points are [y, x] normalized to 0-1000 over the screenshot):
 {"type": "click", "point": [y, x]}                tap an element
 {"type": "long_press", "point": [y, x]}           press and hold an element (1 s)
 {"type": "input_text", "text": "..."}             type into the FOCUSED field, then press Enter (tap the field first;
                                                   it does not clear existing text)
 {"type": "scroll", "direction": "up|down|left|right"}  "down" reveals content below, "up" content above
 {"type": "open_app", "app_name": "<exact name from the installed apps>"}
 {"type": "navigate_back"} | {"type": "navigate_home"} | {"type": "keyboard_enter"} | {"type": "wait"}
 {"type": "answer", "text": "..."}                 the final answer, when the goal asks a question
 {"type": "status", "goal_status": "complete|infeasible"}  end the task
Rules: act only on what the screenshot shows; never guess hidden content. Before "complete", make sure the screen shows
the goal achieved (saved, applied, sent). Do not do anything the goal did not ask for. If a step had no effect, try a
different way instead of repeating it. Output only the JSON object."""


BACKEND = os.environ.get("GEMINI_BACKEND", "api")
if BACKEND == "agy":
    MODELS = os.environ.get("GEMINI_TEACHER_MODELS", "gemini-4-hydrogen,gemini-3.8-flash").split(",")
    MODEL = "agy:" + MODELS[0]
AGY = shutil.which("agy") or os.path.expanduser("~/.local/bin/agy")


def _user_text(goal, apps, history):
    hist = "\n".join(f"{i + 1}. {it} -> {a}" for i, (it, a) in enumerate(history)) or "(none)"
    return f"Goal: {goal}\nInstalled apps: {', '.join(apps)}\nPrevious steps:\n{hist}\nWhat is the next action?"


def _parse(text):
    obj = json.loads(text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip())
    if isinstance(obj, list):
        obj = obj[0]
    return obj if isinstance(obj.get("action"), dict) and obj["action"].get("type") else None


def query_agy(goal, apps, history, img, thinking="low"):
    """One step through the agy CLI. -> (parsed, raw) or (None, error)."""
    d = tempfile.mkdtemp(prefix="agyteach_")
    try:
        img.convert("RGB").save(os.path.join(d, "screen.jpg"), "JPEG", quality=90)
        prompt = (SYSTEM + "\n\n" + _user_text(goal, apps, history) + "\n\nThe current screen is the image file "
                  "screen.jpg in the current directory: view it with your file viewing tool (do not run shell commands). "
                  "Output only the JSON object.")
        last = ""
        for model in [m for m in MODELS for _ in range(2)]:
            if _DOWN.get(model, 0) > time.time() and model != MODELS[-1]:
                continue
            try:
                r = subprocess.run([AGY, "--model", f"{model}-{thinking}", "--mode", "plan", "--sandbox", "--output-format",
                                    "json", "--print-timeout", "150s", "-p", prompt], cwd=d, capture_output=True,
                                   text=True, timeout=200, stdin=subprocess.DEVNULL)
                out = json.loads(r.stdout.strip().splitlines()[-1])
            except Exception as e:
                last = f"{model} agy error {type(e).__name__}: {(locals().get('r').stdout or '')[-200:] if locals().get('r') else ''}"
                _DOWN[model] = time.time() + 300
                continue
            if out.get("status") != "SUCCESS":
                last = f"{model} agy status {out.get('status')}: {str(out)[:200]}"
                if "quota" in str(out.get("error", "")).lower():  # account-wide: wait for the reset, then retry the step
                    m = re.search(r"Resets in (?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", str(out.get("error", "")))
                    wait = (int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)) if m else 1800
                    wait = min(max(wait, 60) + 30, 6 * 3600)
                    print(f"agy quota reached; sleeping {wait} s until it resets", flush=True)
                    time.sleep(wait)
                    return query_agy(goal, apps, history, img, thinking)
                continue
            try:
                obj = _parse(out.get("response", ""))
            except Exception:
                obj = None
            if obj is not None:
                obj["_usage"] = out.get("usage", {})
                obj["_model"] = "agy:" + model
                return obj, out.get("response", "")
            last = f"{model} unparseable: {out.get('response', '')[:200]}"
        return None, last
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _keys():
    out = []
    for f in KEY_FILES:
        if os.path.exists(f):
            k = open(f).read().strip()
            if k:
                out.append(k)
    return out


def _b64_jpeg(img):
    b = io.BytesIO()
    img.convert("RGB").save(b, "JPEG", quality=90)
    return base64.b64encode(b.getvalue()).decode()


def query(goal, apps, history, img, thinking="low", temperature=None):
    """-> (parsed dict with thought/intent/action, raw text) or (None, raw/error)."""
    if BACKEND == "agy":
        return query_agy(goal, apps, history, img, thinking)
    hist = "\n".join(f"{i + 1}. {it} -> {a}" for i, (it, a) in enumerate(history)) or "(none)"
    user = f"Goal: {goal}\nInstalled apps: {', '.join(apps)}\nPrevious steps:\n{hist}\nWhat is the next action?"
    gen = {"responseMimeType": "application/json", "thinkingConfig": {"thinkingLevel": thinking}}
    if temperature is not None:
        gen["temperature"] = temperature
    body = {"systemInstruction": {"parts": [{"text": SYSTEM}]},
            "contents": [{"role": "user", "parts": [{"inline_data": {"mime_type": "image/jpeg", "data": _b64_jpeg(img)}},
                                                    {"text": user}]}],
            "generationConfig": gen}
    last = ""
    keys = _keys()
    ki = 0
    plan = [m for m in MODELS for _ in range(3)] + [MODELS[-1]] * 3
    for model in plan:
        if _DOWN.get(model, 0) > time.time() and model != MODELS[-1]:
            continue
        k = keys[ki % len(keys)] if keys else ""
        try:
            r = requests.post(URL.format(m=model), json=body, headers={"x-goog-api-key": k},
                              timeout=45 if model != MODELS[-1] else 120)
        except requests.RequestException as e:
            last = f"{model} request error {type(e).__name__}"
            _DOWN[model] = time.time() + 300
            continue
        if r.status_code == 429:  # this key's quota: try the other key
            ki += 1
            last = f"{model} http 429"
            time.sleep(5)
            continue
        if r.status_code in (500, 503):
            last = f"{model} http {r.status_code}"
            _DOWN[model] = time.time() + 300
            time.sleep(3 + 4 * random.random())
            continue
        if r.status_code != 200:
            return None, f"http {r.status_code}: {r.text[:300]}"
        d = r.json()
        try:
            text = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"] if not p.get("thought"))
        except (KeyError, IndexError):
            last = f"no candidate: {json.dumps(d)[:300]}"
            continue
        try:
            obj = json.loads(text.strip().removeprefix("```json").removesuffix("```"))
            if isinstance(obj, list):
                obj = obj[0]
            if isinstance(obj.get("action"), dict) and obj["action"].get("type"):
                obj["_usage"] = d.get("usageMetadata", {})
                obj["_model"] = model
                return obj, text
        except Exception:
            pass
        last = text[:400]
    return None, last


def to_ours(a, W, H, resolve_label, Act, norm_to_px):
    """Gemini action -> (our action dict, executable Act) or (None, reason)."""
    t = a.get("type")

    def pt():
        y, x = (float(v) for v in a["point"][:2])
        return [max(0, min(1000, round(x))), max(0, min(1000, round(y)))]
    if t in ("click", "long_press"):
        p = pt()
        x, y = norm_to_px(p, W, H)
        return {"action_type": t, "point_2d": p}, Act(action_type=t, x=x, y=y)
    if t == "input_text":
        s = str(a.get("text", ""))
        return {"action_type": "input_text", "text": s}, Act(action_type="input_text", text=s)
    if t == "scroll":
        d = str(a.get("direction", "")).lower()
        if d not in ("up", "down", "left", "right"):
            return None, f"bad scroll {a}"
        return {"action_type": "scroll", "direction": d}, Act(action_type="scroll", direction=d)
    if t == "open_app":
        lab = resolve_label(str(a.get("app_name", "")))
        if lab is None:
            return None, f"unknown app {a.get('app_name')!r}"
        return {"action_type": "open_app", "app_name": lab}, Act(action_type="open_app", app_name=lab)
    if t in ("navigate_back", "navigate_home", "keyboard_enter", "wait"):
        return {"action_type": t}, Act(action_type=t)
    if t == "answer":
        s = str(a.get("text", ""))
        return {"action_type": "answer", "text": s}, Act(action_type="answer", text=s)
    if t == "status":
        st = "complete" if str(a.get("goal_status", "complete")).lower() in ("complete", "success") else "infeasible"
        return {"action_type": "status", "goal_status": st}, None
    return None, f"unsupported action {t}"
