"""Blinded success judge for app-coverage episodes (no hand-written checker), Claude Haiku 5.5 via the Anthropic API.
The judge sees the user's goal, the last screens of the episode and the final screen, the answer text for question
tasks, and (app-coverage tasks only) whether the app's data files changed. It never sees the agent's intents,
reasoning or "complete" claims. It must list every requirement of the goal with the on-screen evidence; "success" only
when every requirement is visibly met; anything unclear -> "uncertain" (treated as failure).

Calibration (run first): the same judge on checker-labelled pool episodes (exact state checkers) -> precision and
recall of "success". The API key had no credit on 2026-11-30, so the judge runs as Claude Haiku subagents: `packets`
writes the evidence (screenshot paths + text) for each episode, the subagents write verdicts with the same rules
(SYSTEM below), and `score` measures them against the checker. Usage:
  python analysis/fdroid_judge.py packets --dirs <dirs> --pool --n 60 --out results/fdroid/calib_packets.json
  python analysis/fdroid_judge.py score --packets results/fdroid/calib_packets.json --verdicts <verdict files...>
  python analysis/fdroid_judge.py calibrate --dirs <pool rollout dirs> --n 240 --out results/fdroid/judge_calibration.json
  python analysis/fdroid_judge.py judge --dirs <fdroid rollout dirs> --out results/fdroid/judged
"""
import argparse
import base64
import collections
import concurrent.futures as cf
import glob
import io
import json
import os
import random
import sys

import anthropic
from PIL import Image

MODEL = "claude-haiku-5-5"
SYSTEM = """You verify whether a phone-automation agent fully accomplished a user's request on an Android phone.
You see screenshots from the END of the agent's attempt (the last screens before it stopped, and the final screen).
You do NOT see what the agent claimed. Judge only from the evidence.

Rules:
- Break the request into its concrete requirements (every item, value, name, setting, and the final state asked for).
- A requirement is met only if a screenshot clearly shows it (e.g. the created item with the exact name/value is
  visible, the setting shows the requested value). Text typed into a form that was never saved does not count.
- Extra unrequested changes or a wrong value make it a failure.
- For a question task, the agent's answer must be correct according to information visible in the screenshots;
  if the screenshots do not show the information, the verdict is "uncertain".
- If the screens do not let you verify a requirement, mark it "unclear" and give the verdict "uncertain".
- Default to "failure" or "uncertain" when in doubt. "success" requires every requirement to be "met"."""

SCHEMA = {
    "type": "object",
    "properties": {
        "requirements": {"type": "array", "items": {"type": "object", "properties": {
            "requirement": {"type": "string"}, "evidence": {"type": "string"},
            "status": {"type": "string", "enum": ["met", "not_met", "unclear"]}},
            "required": ["requirement", "evidence", "status"], "additionalProperties": False}},
        "verdict": {"type": "string", "enum": ["success", "failure", "uncertain"]},
        "reason": {"type": "string"},
    },
    "required": ["requirements", "verdict", "reason"],
    "additionalProperties": False,
}


def client():
    key = open(os.path.expanduser("~/.config/lfm3/anthropic_key")).read().strip()
    if "=" in key and not key.startswith("sk-"):
        key = key.split("=", 1)[1].strip().strip('"')
    return anthropic.Anthropic(api_key=key, max_retries=4)


def _img_block(path, max_side=1280):
    im = Image.open(path).convert("RGB")
    if max(im.size) > max_side:
        s = max_side / max(im.size)
        im = im.resize((int(im.width * s), int(im.height * s)))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=85)
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                        "data": base64.standard_b64encode(buf.getvalue()).decode()}}


def evidence_images(e, d, n_last=3):
    imgs = [s["img"] for s in e["steps"] if s.get("img")][-n_last:]
    paths = [os.path.join(d, x) for x in imgs]
    fin = os.path.join(d, f"{e['id']}_final.jpg")
    if os.path.exists(fin):
        paths.append(fin)
    return [p for p in paths if os.path.exists(p)]


def judge(cl, e, d, answer_task, rubric=None):
    paths = evidence_images(e, d)
    if not paths:
        return {"verdict": "uncertain", "reason": "no screenshots", "requirements": []}
    content = []
    for i, p in enumerate(paths):
        label = "Final screen" if p.endswith("_final.jpg") else f"Screen {i + 1} of the last steps (before the agent's action)"
        content += [{"type": "text", "text": label + ":"}, _img_block(p)]
    text = f"User request: {e['goal']}\n"
    if answer_task:
        text += f"This is a question. The agent's answer: {json.dumps(str(e.get('answer') or ''))}\n"
    if rubric:
        text += f"Expected end state (written by the task author): {rubric}\n"
    ch = (e.get("params") or {}).get("_app_changed")
    if ch is not None and not answer_task:
        text += f"The app's stored data files changed during the attempt: {'yes' if ch else 'no'}.\n"
    text += "Judge the attempt."
    content.append({"type": "text", "text": text})
    r = cl.messages.create(model=MODEL, max_tokens=8000, system=SYSTEM, messages=[{"role": "user", "content": content}],
                           output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}})
    if r.stop_reason == "refusal":
        return {"verdict": "uncertain", "reason": "refusal", "requirements": []}
    txt = next((b.text for b in r.content if b.type == "text"), "")
    out = json.loads(txt)
    out["usage"] = {"in": r.usage.input_tokens, "out": r.usage.output_tokens}
    return out


def load(dirs):
    eps = []
    for d in dirs:
        for f in glob.glob(os.path.join(d, "*.json")):
            try:
                e = json.load(open(f))
            except Exception:
                continue
            if "steps" in e and "goal" in e:
                eps.append((e, d))
    return eps


def calibrate(a):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eval", "pool"))
    from registry import BY_NAME
    eps = [(e, d) for e, d in load(a.dirs) if e.get("success") is not None and e.get("template") in BY_NAME
           and not str(e.get("ended_by", "")).startswith("agent_error") and not e.get("recovery")]
    rng = random.Random(7)
    pos = [x for x in eps if x[0]["success"]]
    neg_done = [x for x in eps if not x[0]["success"] and str(x[0]["ended_by"]).startswith(("status:complete", "answer"))]
    neg_other = [x for x in eps if not x[0]["success"] and x not in neg_done]
    k = a.n // 2
    sample = rng.sample(pos, min(k, len(pos))) + rng.sample(neg_done, min(k * 2 // 3, len(neg_done))) + \
        rng.sample(neg_other, min(k - k * 2 // 3, len(neg_other)))
    cl = client()
    res = []

    def one(x):
        e, d = x
        try:
            j = judge(cl, e, d, BY_NAME[e["template"]].answer)
        except Exception as ex:
            j = {"verdict": "error", "reason": f"{type(ex).__name__}: {ex}"[:200]}
        return {"id": e["id"], "dir": d, "template": e["template"], "truth": bool(e["success"]),
                "ended_by": e["ended_by"], "verdict": j["verdict"], "reason": j.get("reason", ""), "usage": j.get("usage")}
    with cf.ThreadPoolExecutor(8) as ex:
        for r in ex.map(one, sample):
            res.append(r)
    c = collections.Counter((r["truth"], r["verdict"]) for r in res)
    tp, fp = c[(True, "success")], c[(False, "success")]
    fn = sum(v for (t, vd), v in c.items() if t and vd != "success")
    summ = {"n": len(res), "counts": {f"{t}|{vd}": v for (t, vd), v in c.items()},
            "precision_success": round(tp / max(1, tp + fp), 3), "recall_success": round(tp / max(1, tp + fn), 3),
            "false_success_on_false_done": sum(1 for r in res if not r["truth"] and r["verdict"] == "success"
                                               and str(r["ended_by"]).startswith(("status:complete", "answer"))),
            "tokens_in": sum((r.get("usage") or {}).get("in", 0) for r in res),
            "tokens_out": sum((r.get("usage") or {}).get("out", 0) for r in res)}
    json.dump({"summary": summ, "results": res}, open(a.out, "w"), indent=1)
    print(json.dumps(summ, indent=1))


def judge_dirs(a):
    rub = {}
    tf = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "fdroid", "tasks.json")
    if os.path.exists(tf):
        rub = {t["name"]: t for t in json.load(open(tf))}
    os.makedirs(a.out, exist_ok=True)
    todo = [(e, d) for e, d in load(a.dirs) if e.get("template", "").startswith("fd_")
            and not os.path.exists(os.path.join(a.out, e["id"] + "__" + os.path.basename(d.rstrip("/")) + ".json"))
            and not str(e.get("ended_by", "")).startswith("agent_error")]
    cl = client()

    def one(x):
        e, d = x
        spec = rub.get(e["template"], {})
        pool_fail = str(e.get("check_info", "")).startswith("EXACT FAIL")
        try:
            j = judge(cl, e, d, spec.get("kind") == "answer", spec.get("end_state")) if not pool_fail else \
                {"verdict": "failure", "reason": "pool state side effect: " + str(e.get("check_info"))[:200], "requirements": []}
        except Exception as ex:
            j = {"verdict": "error", "reason": f"{type(ex).__name__}: {ex}"[:200]}
        j.update({"id": e["id"], "dir": d, "template": e["template"]})
        json.dump(j, open(os.path.join(a.out, e["id"] + "__" + os.path.basename(d.rstrip("/")) + ".json"), "w"), indent=1)
        return j
    n = collections.Counter()
    with cf.ThreadPoolExecutor(8) as ex:
        for j in ex.map(one, todo):
            n[j["verdict"]] += 1
    print(dict(n))


def _packet(e, d, answer_task, rubric, truth=None):
    pk = {"key": e["id"] + "__" + os.path.basename(d.rstrip("/")), "goal": e["goal"],
          "screens": [os.path.abspath(p) for p in evidence_images(e, d)], "question_task": bool(answer_task)}
    if answer_task:
        pk["agent_answer"] = str(e.get("answer") or "")
    if rubric:
        pk["expected_end_state"] = rubric
    ch = (e.get("params") or {}).get("_app_changed")
    if ch is not None and not answer_task:
        pk["app_data_changed"] = bool(ch)
    if truth is not None:
        pk["_truth"], pk["_ended_by"], pk["_template"] = truth, e["ended_by"], e["template"]
    return pk


def packets(a):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eval", "pool"))
    from registry import BY_NAME
    rng = random.Random(7)
    if a.pool:  # calibration: checker-labelled pool episodes, balanced, false "complete" over-represented
        eps = [(e, d) for e, d in load(a.dirs) if e.get("success") is not None and e.get("template") in BY_NAME
               and not str(e.get("ended_by", "")).startswith("agent_error") and not e.get("recovery")]
        pos = [x for x in eps if x[0]["success"]]
        neg_done = [x for x in eps if not x[0]["success"] and str(x[0]["ended_by"]).startswith(("status:complete", "answer"))]
        neg_other = [x for x in eps if not x[0]["success"] and x not in neg_done]
        k = a.n // 2
        sample = rng.sample(pos, min(k, len(pos))) + rng.sample(neg_done, min(k * 2 // 3, len(neg_done))) + \
            rng.sample(neg_other, min(k - k * 2 // 3, len(neg_other)))
        rng.shuffle(sample)
        out = [_packet(e, d, BY_NAME[e["template"]].answer, None, bool(e["success"])) for e, d in sample]
    else:
        rub = {}
        tf = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "fdroid", "tasks.json")
        if os.path.exists(tf):
            rub = {t["name"]: t for t in json.load(open(tf))}
        out = []
        for e, d in load(a.dirs):
            if not e.get("template", "").startswith("fd_") or str(e.get("ended_by", "")).startswith("agent_error"):
                continue
            if str(e.get("check_info", "")).startswith("EXACT FAIL"):
                continue  # pool-state side effect: failure without judging
            spec = rub.get(e["template"], {})
            out.append(_packet(e, d, spec.get("kind") == "answer", spec.get("end_state")))
    json.dump(out, open(a.out, "w"), indent=1)
    print(len(out), "packets ->", a.out)


def score(a):
    pk = {p["key"]: p for p in json.load(open(a.packets))}
    v = {}
    for f in a.verdicts:
        for x in json.load(open(f)):
            v[x["key"]] = x["verdict"]
    c = collections.Counter((pk[k]["_truth"], v.get(k, "missing")) for k in pk)
    tp, fp = c[(True, "success")], c[(False, "success")]
    fn = sum(n for (t, vd), n in c.items() if t and vd != "success")
    fs_done = sum(1 for k in pk if not pk[k]["_truth"] and v.get(k) == "success" and str(pk[k]["_ended_by"]).startswith(("status:complete", "answer")))
    print(json.dumps({"n": len(pk), "counts": {f"{t}|{vd}": n for (t, vd), n in c.items()},
                      "precision_success": round(tp / max(1, tp + fp), 3), "recall_success": round(tp / max(1, tp + fn), 3),
                      "false_success_on_false_done": fs_done}, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["calibrate", "judge", "packets", "score"])
    ap.add_argument("--dirs", nargs="+", default=[])
    ap.add_argument("--pool", action="store_true")
    ap.add_argument("--packets")
    ap.add_argument("--verdicts", nargs="+", default=[])
    ap.add_argument("--n", type=int, default=240)
    ap.add_argument("--out")
    a = ap.parse_args()
    {"calibrate": calibrate, "judge": judge_dirs, "packets": packets, "score": score}[a.mode](a)
