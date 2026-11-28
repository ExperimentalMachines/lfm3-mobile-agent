"""ScreenSpot-v2, mobile split: offline grounding ("tap the described element"). HELD-OUT ONLY.

Rules: docs/preregistrations/round-15-verified-own-rollouts.md, amendment 2026-11-29 20:12 ("two more held-out
benchmarks"): never used to choose a checkpoint, recipe or prompt; one run at the end for Main, the round-15 finalist,
GUI-Owl-1.5-2B and MAI-UI-2B in this harness, with the image budgets of docs/evaluation.md; every result reported.

| Item | Setting |
|---|---|
| Data | OS-Copilot/ScreenSpot-v2 @ 5efbb1f1 (Apache-2.0): `screenspot_mobile_v2.json` (501 samples: 290 text, 211 icon; sources ios / android / shop) + the mobile images of `screenspotv2_image.zip`, both sha256-checked |
| Target | `bbox` = [x, y, w, h] in pixels of the original screenshot; hit = predicted point inside it (edges included) |
| Request | one screenshot, resized like the model's AndroidWorld agent (smart_resize, factor 32, <= the model's pixel budget), temperature 0, one request at a time |
| Score | first tap point of the reply (click / long_press; GUI-Owl's grounding prompt: left_click / mouse_move, its only two actions), mapped to pixels with the model's own grid; a non-tap or unparseable reply is a miss |

Per-model input (each model's OWN format; `--prompt` overrides the default):

| --model | default prompt | What is sent | Grid -> pixels | Budget |
|---|---|---|---|---|
| main | agent (only) | `SYSTEM_PROMPT_V4`; user = `user_text("Tap <instruction>.", [], apps=v4_app_list(...))` (empty history; app list as in every offline eval); thinking on, 512 tokens, 1 parse retry (as `lfm_agent.py`) | point_2d 0-1000, `norm_to_px` | 880x880 px area |
| guiowl | grounding | GUI-Owl-1.5's official ScreenSpot-v2 prompt (X-PLUG/MobileAgent @ c4cd0a8, `Mobile-Agent-v3.5/grounding_and_kb/eval_grounding_benchmarks.py`: `only_two_action_system_prompt`; user = [image, instruction]); 2048 tokens, no retry | 0-1000, as `guiowl_agent.py` | 1,048,576 px |
| guiowl | agent | `guiowl_system_prompt.txt` + its first-step user text (goal "Tap <instruction>.", "No previous action.") | same | same |
| maiui | grounding | MAI-UI's official grounding agent (Tongyi-MAI/MAI-UI @ 3deabf1, `src/mai_grounding_agent.py`: `MAI_MOBILE_SYS_PROMPT_GROUNDING`; user = [instruction + "\\n", image]); 2048 tokens, top_p 1, seed 42, up to 3 attempts | 0-999, as `maiui_agent.py` | 1,048,576 px |
| maiui | agent | `MAI_MOBILE_SYS_PROMPT` (navigation) + goal "Tap <instruction>." + screenshot, as `maiui_agent.py` step 1 | same | same |

Usage (run from the repo root; any venv with requests + Pillow, e.g. .venv-aw):
  python -I eval/screenspot/score_screenspot.py --prepare             # download + verify + extract (once)
  python -I eval/screenspot/score_screenspot.py --model main --server http://127.0.0.1:8122 --label main_q8
Output: results/screenspot_v2/<label>/predictions.jsonl (one line per sample; resumable), meta.json, summary.json.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import math
import os
import re
import sys
import time
import zipfile
from collections import Counter
from pathlib import Path

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "train"))
import agent_format as af  # noqa: E402

REPO = "OS-Copilot/ScreenSpot-v2"
REVISION = "5efbb1f1b5463a575f2eb7bc30fe29e49c15f93c"
SHA256 = {"screenspot_mobile_v2.json": "fdd1595b64179e31407eed5929fa12e80adc6ba2ee372a3802d36da379ea1825",
          "screenspotv2_image.zip": "750555b8b06e3898634c610cd904600feb7ec7ca530e625a00c1416a73d829ee"}
ZIP_DIR = "screenspotv2_image/"
DATA_DIR = ROOT / "data" / "screenspot_v2"
APP_POOL = ROOT / "data" / "v4work" / "app_pool.json"

# GUI-Owl-1.5 grounding system prompt, verbatim from X-PLUG/MobileAgent @ c4cd0a8f9ddedad24dd8a3daf3a56ca69343849f
# Mobile-Agent-v3.5/grounding_and_kb/eval_grounding_benchmarks.py (only_two_action_system_prompt; MIT)
GUIOWL_GROUNDING_PROMPT = '# Tools\n\nYou may call one or more functions to assist with the user query.\n\nYou are provided with function signatures within <tools></tools> XML tags:\n<tools>\n{"type": "function", "function": {"name": "computer_use", "description": "Use a mouse to interact with a computer.\n* The screen\'s resolution is 1000x1000.\n* Make sure to click any buttons, links, icons, etc with the cursor tip in the center of the element. Don\'t click boxes on their edges unless asked.\n* don\'t use any other computer use tool like type, key, scroll, left_click_drag and so on.\n* you can only use the left_click and mouse_move action to interact with the computer. if you can\'t find the element, you should terminate the task and report the failure.", "parameters": {"properties": {"action": {"description": "The action to perform. The available actions are:\n* `mouse_move`: Move the cursor to a specified (x, y) pixel coordinate on the screen.\n* `left_click`: Click the left mouse button with coordinate (x, y) pixel coordinate on the screen.", "enum": ["mouse_move", "left_click"], "type": "string"}, "coordinate": {"description": "(x, y): The x (pixels from the left edge) and y (pixels from the top edge) coordinates to move the mouse to. Required only by `action=mouse_move` and `action=left_click`.", "type": "array"}}, "required": ["action"], "type": "object"}}}\n</tools>\n\nFor each function call, return a json object with function name and arguments within <tool_call></tool_call> XML tags:\n<tool_call>\n{"name": <function-name>, "arguments": <args-json-object>}\n</tool_call>\n'
GUIOWL_AGENT_PROMPT = (ROOT / "eval/androidworld/guiowl_system_prompt.txt").read_text()
GUIOWL_FIRST_USER = ("Please generate the next move according to the UI screenshot, instruction and previous actions.\n\n"
                     "Instruction: {goal}\n\nPrevious actions:\n{history}")  # = guiowl_agent.FIRST_USER
_MAI_REF = (ROOT / "eval/androidworld/maiui_ref/prompt.py").read_text()  # Tongyi-MAI/MAI-UI @ 3deabf1, src/prompt.py
MAIUI_AGENT_PROMPT = re.search(r'MAI_MOBILE_SYS_PROMPT = """(.*?)""".strip\(\)', _MAI_REF, re.S).group(1).strip()
MAIUI_GROUNDING_PROMPT = re.search(r'MAI_MOBILE_SYS_PROMPT_GROUNDING = """(.*?)""".strip\(\)', _MAI_REF, re.S).group(1).strip()

MODELS = {  # default prompt, pixel budget (docs/evaluation.md), max_tokens, attempts per sample
    "main": {"prompts": ("agent",), "max_pixels": af.MAX_PIXELS, "max_tokens": 512, "attempts": 2},
    "guiowl": {"prompts": ("grounding", "agent"), "max_pixels": 1048576, "max_tokens": 2048, "attempts": 1},
    "maiui": {"prompts": ("grounding", "agent"), "max_pixels": 1048576, "max_tokens": 2048, "attempts": 3},
}


def sha256_file(p) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


# ---------------------------------------------------------------- data
def _download(name: str, dest: Path):
    url = f"https://huggingface.co/datasets/{REPO}/resolve/{REVISION}/{name}"
    part = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        with open(part, "wb") as f:
            for b in r.iter_content(1 << 20):
                f.write(b)
    part.rename(dest)


def prepare(data_dir: Path, keep_zip: bool):
    data_dir.mkdir(parents=True, exist_ok=True)
    js = data_dir / "screenspot_mobile_v2.json"
    if not js.exists():
        _download(js.name, js)
    assert sha256_file(js) == SHA256[js.name], f"{js} does not match the pinned revision"
    names = sorted({s["img_filename"] for s in json.load(open(js))})
    img_dir = data_dir / "images"
    missing = [n for n in names if not (img_dir / n).is_file()]
    if missing:
        zp = data_dir / "screenspotv2_image.zip"
        if not zp.exists():
            print(f"downloading {zp.name} (1.33 GB) ...", flush=True)
            _download(zp.name, zp)
        assert sha256_file(zp) == SHA256[zp.name], f"{zp} does not match the pinned revision"
        img_dir.mkdir(exist_ok=True)
        with zipfile.ZipFile(zp) as z:
            members = set(z.namelist())
            for n in missing:  # only the mobile images the JSON names; plain file names, no paths from the archive
                assert re.fullmatch(r"mobile_[\w.-]+\.(png|jpe?g)", n) and ZIP_DIR + n in members, n
                with z.open(ZIP_DIR + n) as src, open(img_dir / n, "wb") as dst:
                    dst.write(src.read())
        if not keep_zip:
            zp.unlink()
    print(f"{len(names)} mobile images in {img_dir}")


def load_samples(data_dir: Path) -> list[dict]:
    js = data_dir / "screenspot_mobile_v2.json"
    assert js.exists() and sha256_file(js) == SHA256[js.name], "run --prepare first"
    rows = json.load(open(js))
    return [{"id": f"{i:03d}", **r} for i, r in enumerate(rows)]


def subset(samples: list[dict], limit: int) -> list[dict]:
    """--limit N: N evenly spaced samples (deterministic; spans all three sources). Smoke tests only."""
    if not limit or limit >= len(samples):
        return samples
    return [samples[i * len(samples) // limit] for i in range(limit)]


# ---------------------------------------------------------------- requests
def _b64(img: Image.Image) -> str:
    b = io.BytesIO()
    img.save(b, format="PNG")
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


def prep_image(path: Path, max_pixels: int):
    img = Image.open(path).convert("RGB")
    W, H = img.size
    h, w = af.smart_resize(H, W, max_pixels=max_pixels)  # same call as lfm/guiowl/maiui agents
    sent = img.resize((w, h), Image.BICUBIC) if (w, h) != (W, H) else img
    return sent, W, H


def goal_of(instruction: str) -> str:
    """"Tap <instruction>."; an instruction that already starts with "tap" / "click" (23 of 501) keeps one verb."""
    t = instruction.strip().rstrip(".")
    t = re.sub(r"^(tap|click)\s+", "", t, flags=re.I)
    return f"Tap {t}."


def build_payload(model: str, prompt: str, s: dict, img_url: str, max_tokens: int, apps):
    instr = s["instruction"].strip()
    if model == "main":
        text = af.user_text(goal_of(instr), [], apps=apps)
        msgs = [{"role": "system", "content": af.PROMPTS["v4"]},
                {"role": "user", "content": [{"type": "image_url", "image_url": {"url": img_url}},
                                             {"type": "text", "text": text}]}]
        return {"messages": msgs, "temperature": 0.0, "max_tokens": max_tokens,
                "chat_template_kwargs": {"enable_thinking": True}}
    if model == "guiowl" and prompt == "grounding":
        msgs = [{"role": "system", "content": [{"type": "text", "text": GUIOWL_GROUNDING_PROMPT}]},
                {"role": "user", "content": [{"type": "image_url", "image_url": {"url": img_url}},
                                             {"type": "text", "text": instr}]}]
        return {"messages": msgs, "temperature": 0.0, "max_tokens": max_tokens}
    if model == "guiowl":
        text = GUIOWL_FIRST_USER.format(goal=goal_of(instr), history="No previous action.")
        msgs = [{"role": "system", "content": [{"type": "text", "text": GUIOWL_AGENT_PROMPT}]},
                {"role": "user", "content": [{"type": "text", "text": text},
                                             {"type": "image_url", "image_url": {"url": img_url}}]}]
        return {"messages": msgs, "temperature": 0.0, "max_tokens": max_tokens}
    if prompt == "grounding":  # maiui
        msgs = [{"role": "system", "content": [{"type": "text", "text": MAIUI_GROUNDING_PROMPT}]},
                {"role": "user", "content": [{"type": "text", "text": instr + "\n"},
                                             {"type": "image_url", "image_url": {"url": img_url}}]}]
    else:
        msgs = [{"role": "system", "content": [{"type": "text", "text": MAIUI_AGENT_PROMPT}]},
                {"role": "user", "content": [{"type": "text", "text": goal_of(instr)}]},
                {"role": "user", "content": [{"type": "image_url", "image_url": {"url": img_url}}]}]
    return {"messages": msgs, "temperature": 0.0, "top_p": 1.0, "max_tokens": max_tokens, "seed": 42}


# ---------------------------------------------------------------- parsing: (action, raw point, pixel point) or reason
def _tool_calls(text: str) -> list[dict]:
    out = []
    for blob in re.findall(r"<tool_call>(.*?)(?:</tool_call>|$)", text, re.S):
        try:
            call = json.loads(blob.strip().strip('"'))
            args = call["arguments"] if isinstance(call["arguments"], dict) else json.loads(call["arguments"])
            out.append(args)
        except Exception:
            continue
    return out


def _xy(c):
    if not isinstance(c, (list, tuple)) or len(c) not in (2, 4):
        return None
    try:
        v = [float(t) for t in c]
    except Exception:
        return None
    if not all(math.isfinite(t) for t in v):
        return None
    return v if len(v) == 2 else [(v[0] + v[2]) / 2, (v[1] + v[3]) / 2]


def parse_reply(model: str, prompt: str, content: str, W: int, H: int) -> dict:
    """{"action", "point" (model grid), "px"} for a tap; {"action", "error"} otherwise. First tap action only."""
    if model == "main":
        a = af.parse_action(content)  # lenient harness parser of lfm_agent.py (first valid JSON action)
        if a is None:
            return {"action": None, "error": "unparseable"}
        if a["action_type"] not in af.POINT_TYPES:
            return {"action": a["action_type"], "error": "non_tap"}
        return {"action": a["action_type"], "point": a["point_2d"], "px": list(af.norm_to_px(a["point_2d"], W, H))}
    if model == "guiowl":
        taps = ("left_click", "mouse_move") if prompt == "grounding" else ("click", "long_press")
        calls = _tool_calls(content)
        if not calls:
            return {"action": None, "error": "unparseable"}
        a = calls[0]
        act = str(a.get("action", "")).replace("tap", "click")
        if act not in taps:
            return {"action": act, "error": "non_tap"}
        p = _xy(a.get("coordinate"))
        if p is None:
            return {"action": act, "error": "bad_coordinate"}
        p = [min(max(p[0], 0), 1000), min(max(p[1], 0), 1000)]
        return {"action": act, "point": p, "px": [round(p[0] / 1000 * (W - 1)), round(p[1] / 1000 * (H - 1))]}
    # maiui: coordinates on 0-999 -> fraction -> pixel, as maiui_agent.py
    if prompt == "grounding":  # official parse_grounding_response
        m = re.search(r"<answer>(.*?)</answer>", content, re.S)
        if not m:
            return {"action": None, "error": "unparseable"}
        try:
            c = json.loads(m.group(1).strip()).get("coordinate", [])
        except Exception:
            return {"action": None, "error": "unparseable"}
        if not isinstance(c, list) or len(c) != 2:
            return {"action": "answer", "error": "bad_coordinate"}
        act, p = "answer", _xy(c)
    else:  # official parse_tagged_text (navigation)
        text = content
        if "</think>" in text and "</thinking>" not in text:
            text = "<thinking>" + text.replace("</think>", "</thinking>")
        m = re.search(r"<thinking>(.*?)</thinking>.*?<tool_call>(.*?)</tool_call>", text, re.S)
        try:
            a = json.loads(m.group(2).strip().strip('"'))["arguments"] if m else None
        except Exception:
            a = None
        if not isinstance(a, dict):
            return {"action": None, "error": "unparseable"}
        act = str(a.get("action", ""))
        if act not in ("click", "long_press"):
            return {"action": act, "error": "non_tap"}
        p = _xy(a.get("coordinate"))
    if p is None:
        return {"action": act, "error": "bad_coordinate"}
    fx, fy = p[0] / 999, p[1] / 999
    return {"action": act, "point": p, "px": [min(max(int(fx * W), 0), W - 1), min(max(int(fy * H), 0), H - 1)]}


def hit(px, bbox) -> bool:
    x, y, w, h = bbox
    return x <= px[0] <= x + w and y <= px[1] <= y + h


# ---------------------------------------------------------------- run
def query(server: str, payload: dict) -> dict:
    t0 = time.time()
    r = requests.post(f"{server}/v1/chat/completions", json=payload, timeout=900)
    r.raise_for_status()
    out = r.json()
    msg = out["choices"][0]["message"]
    content = msg.get("content") or ""
    if "<tool_call>" not in content and msg.get("tool_calls"):  # server-side tool-call parsing (not expected)
        content += "".join(f'<tool_call>{{"name":"{c["function"]["name"]}","arguments":{c["function"]["arguments"]}}}</tool_call>'
                           for c in msg["tool_calls"])
    return {"content": content, "reasoning": msg.get("reasoning_content") or "", "latency_s": round(time.time() - t0, 3),
            "usage": out.get("usage", {})}


def wilson(k: int, n: int, z: float = 1.96):
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    hw = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * (c - hw), 1), round(100 * (c + hw), 1)]


def summarize(rows: list[dict], meta: dict) -> dict:
    def acc(rs):
        k = sum(r["hit"] for r in rs)
        return {"n": len(rs), "hits": k, "accuracy": round(100 * k / len(rs), 1) if rs else None, "ci95_wilson": wilson(k, len(rs))}
    return {
        **acc(rows),
        "by_type": {t: acc([r for r in rows if r["data_type"] == t]) for t in ("text", "icon")},
        "by_source": {s: acc([r for r in rows if r["data_source"] == s]) for s in ("ios", "android", "shop")},
        "misses_by_reason": dict(Counter(r.get("error") or "outside_bbox" for r in rows if not r["hit"])),
        "actions": dict(Counter(str(r["action"]) for r in rows)),
        "retried": sum(r["attempts"] > 1 for r in rows),
        "mean_latency_s": round(sum(r["latency_s"] for r in rows) / len(rows), 2) if rows else None,
        "complete": len(rows) == meta["n_selected"],
        "meta": meta,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--prepare", action="store_true", help="download the pinned files, verify sha256, extract mobile images")
    ap.add_argument("--keep_zip", action="store_true", help="--prepare: keep the 1.33 GB zip after extraction")
    ap.add_argument("--data_dir", default=str(DATA_DIR))
    ap.add_argument("--model", choices=sorted(MODELS))
    ap.add_argument("--prompt", default="", help="agent | grounding (default: the model's first entry in MODELS)")
    ap.add_argument("--server", default="http://127.0.0.1:8122")
    ap.add_argument("--label", help="output dir name under results/screenspot_v2/")
    ap.add_argument("--limit", type=int, default=0, help="N evenly spaced samples (smoke tests; not a benchmark result)")
    ap.add_argument("--max_pixels", type=int, default=0, help="override the model's pixel budget (not for reported runs)")
    ap.add_argument("--app_pool", default=str(APP_POOL), help="main: installed-app pool for v4_app_list")
    a = ap.parse_args()
    data_dir = Path(a.data_dir)
    if a.prepare:
        prepare(data_dir, a.keep_zip)
        if not a.model:
            return
    assert a.model and a.label, "--model and --label are required"
    cfg = MODELS[a.model]
    prompt = a.prompt or cfg["prompts"][0]
    assert prompt in cfg["prompts"], f"{a.model} supports --prompt {cfg['prompts']}"
    max_pixels = a.max_pixels or cfg["max_pixels"]
    server = a.server.rstrip("/")
    samples = subset(load_samples(data_dir), a.limit)
    pool = json.load(open(a.app_pool)) if a.model == "main" else None

    try:
        props = requests.get(f"{server}/props", timeout=10).json()
    except Exception:
        props = {}
    meta = {
        "dataset": {"repo": REPO, "revision": REVISION, "split": "mobile", "sha256": SHA256},
        "model": a.model, "prompt": prompt, "max_pixels": max_pixels, "max_tokens": cfg["max_tokens"],
        "attempts": cfg["attempts"], "server": server, "server_model_path": props.get("model_path"),
        "server_build": props.get("build_info"), "limit": a.limit, "n_selected": len(samples),
        "app_pool_sha256": sha256_file(a.app_pool) if pool is not None else None,
        "script_sha256": sha256_file(__file__), "agent_format_sha256": sha256_file(af.__file__),
        "note": ("subset (--limit): harness check only, not a benchmark result" if a.limit else
                 "held-out: never used to choose a checkpoint, recipe or prompt"),
    }
    out = ROOT / "results" / "screenspot_v2" / a.label
    out.mkdir(parents=True, exist_ok=True)
    pred_path, meta_path = out / "predictions.jsonl", out / "meta.json"
    key = ("dataset", "model", "prompt", "max_pixels", "max_tokens", "attempts", "server_model_path", "limit", "app_pool_sha256")
    if meta_path.exists():
        old = json.load(open(meta_path))
        diff = [k for k in key if old.get(k) != meta.get(k)]
        assert not diff, f"{out} holds a run with different settings {diff}; use another --label"
        meta["started_utc"] = old["started_utc"]
    else:
        meta["started_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    json.dump(meta, open(meta_path, "w"), indent=1)

    done = {}
    if pred_path.exists():
        for line in open(pred_path):
            if line.strip():
                r = json.loads(line)
                done[r["id"]] = r
    todo = [s for s in samples if s["id"] not in done]
    print(f"{a.label}: {len(samples)} samples, {len(done)} done, {len(todo)} to run ({a.model}, prompt {prompt}, "
          f"<= {max_pixels} px, server model {meta['server_model_path']})", flush=True)
    with open(pred_path, "a") as fh:
        for j, s in enumerate(todo):
            sent, W, H = prep_image(data_dir / "images" / s["img_filename"], max_pixels)
            apps = af.v4_app_list(f"screenspot_v2/{s['id']}", [], pool) if pool is not None else None
            payload = build_payload(a.model, prompt, s, _b64(sent), cfg["max_tokens"], apps)
            tries, res, resp = 0, None, None
            for tries in range(1, cfg["attempts"] + 1):
                resp = query(server, payload)
                res = parse_reply(a.model, prompt, resp["content"], W, H)
                if res.get("error") not in ("unparseable", "bad_coordinate"):
                    break
            ok = "px" in res and hit(res["px"], s["bbox"])
            row = {"id": s["id"], "img_filename": s["img_filename"], "data_type": s["data_type"],
                   "data_source": s["data_source"], "instruction": s["instruction"], "bbox_xywh": s["bbox"],
                   "image_wh": [W, H], "sent_wh": list(sent.size), "action": res.get("action"),
                   "point_model": res.get("point"), "point_px": res.get("px"), "hit": ok, "error": res.get("error"),
                   "attempts": tries, "content": resp["content"], "reasoning": resp["reasoning"][:400],
                   "latency_s": resp["latency_s"], "usage": resp["usage"]}
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.flush()
            done[s["id"]] = row
            if (j + 1) % 25 == 0 or j + 1 == len(todo):
                k = sum(r["hit"] for r in done.values())
                print(f"  {len(done)}/{len(samples)}  hits {k}", flush=True)
    rows = [done[s["id"]] for s in samples if s["id"] in done]
    summ = summarize(rows, meta)
    json.dump(summ, open(out / "summary.json", "w"), indent=1)
    print(json.dumps({k: summ[k] for k in ("n", "hits", "accuracy", "ci95_wilson", "by_type", "misses_by_reason")}))


if __name__ == "__main__":
    main()
