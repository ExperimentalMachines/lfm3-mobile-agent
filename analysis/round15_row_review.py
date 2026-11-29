"""Export a stratified sample of round-15 training rows for an independent review (owner request 2026-11-29).

Every fork row (the riskiest kind: its target comes from another attempt on a matching screen) plus a stratified
sample of success/teacher rows (every template; first, middle and final steps). For each row: the screenshot the model
sees with the target drawn on it (red circle for a tap; caption for other actions), and a JSON record with the goal,
the history lines the model sees, the target action and intent, and for fork rows the action Main actually took there.
Usage: python analysis/round15_row_review.py <rows_dir> <rollout_dirs...> --out results/round15/review/rows_v1 [--n_success 100]
"""
import argparse
import glob
import io
import json
import os
import random
import sys
from collections import defaultdict

import pyarrow.parquet as pq
from PIL import Image, ImageDraw

ap = argparse.ArgumentParser()
ap.add_argument("rows_dir")
ap.add_argument("rollouts", nargs="+")
ap.add_argument("--out", required=True)
ap.add_argument("--n_success", type=int, default=100)
ap.add_argument("--seed", type=int, default=29)
ap.add_argument("--per_kind", type=int, default=0,
                help="round 3: instead, N rows per row kind (success, teacher, fork, recovery_real/_done/_inject), "
                     "spread over app groups and task types")
a = ap.parse_args()

rows = pq.read_table(os.path.join(a.rows_dir, "rows.parquet")).to_pylist()
eps = {}
for d in a.rollouts:
    for f in glob.glob(os.path.join(d, "*.json")):
        e = json.load(open(f))
        eps[e["id"]] = e
rng = random.Random(a.seed)
forks = [r for r in rows if r["kind"] == "fork"]
succ = [r for r in rows if r["kind"] in ("success", "teacher")]
by_t = defaultdict(list)
for r in succ:
    by_t[r["template"]].append(r)
pick = []
per = max(1, a.n_success // max(1, len(by_t)))
for t, rs in sorted(by_t.items()):
    rs = sorted(rs, key=lambda r: r["step_idx"])
    cand = [rs[0], rs[len(rs) // 2], rs[-1]] + rng.sample(rs, min(len(rs), per))
    seen = set()
    for r in cand:
        k = (r["episode_id"], r["step_idx"])
        if k not in seen and len([x for x in pick if x["template"] == t]) < per + 1:
            seen.add(k)
            pick.append(r)
sample = forks + pick
if a.per_kind:  # round 3 (2026-11-29 22:50 PHT): every kind, round-robin over app groups, then task types
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"))
    from round15_r3_mix import app_group, rkind
    sample = []
    for kind in sorted({rkind(r) for r in rows}):
        rs = [r for r in rows if rkind(r) == kind]
        groups = defaultdict(lambda: defaultdict(list))
        for r in rs:
            groups[app_group(r["template"])][r["template"]].append(r)
        order = []
        for g in groups.values():
            for t in g.values():
                rng.shuffle(t)
            ts = sorted(g)
            rng.shuffle(ts)
            g["_order"] = ts
        k = 0
        while len(order) < min(a.per_kind, len(rs)):
            added = False
            for gname in sorted(groups):
                g = groups[gname]
                ts = g["_order"]
                if not ts:
                    continue
                t = ts[k % len(ts)]
                if g[t]:
                    order.append(g[t].pop())
                    added = True
                if len(order) >= min(a.per_kind, len(rs)):
                    break
            k += 1
            if not added and all(not any(g[t] for t in g["_order"]) for g in groups.values()):
                break
        sample += order
os.makedirs(a.out, exist_ok=True)
items = []
for n, r in enumerate(sample):
    rid = f"r{n:03d}_{r['kind']}"
    img = Image.open(io.BytesIO(r["images"][0]["bytes"])).convert("RGB")
    act = json.loads(r["gt_action"])
    dr = ImageDraw.Draw(img)
    W, H = img.size
    if "point_2d" in act:
        x, y = act["point_2d"][0] * W / 1000, act["point_2d"][1] * H / 1000
        dr.ellipse([x - 22, y - 22, x + 22, y + 22], outline=(255, 0, 0), width=5)
        dr.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(255, 0, 0))
    else:
        dr.rectangle([0, H - 60, W, H], fill=(0, 0, 0))
        dr.text((10, H - 50), json.dumps(act)[:90], fill=(255, 255, 0))
    img.save(os.path.join(a.out, rid + ".png"))
    user = r["messages"][1]["content"]
    rec = {"row": rid, "image": os.path.abspath(os.path.join(a.out, rid + ".png")), "kind": r["kind"], "template": r["template"],
           "step_idx": r["step_idx"], "goal": user.split("\n")[0][len("Goal: "):],
           "history_seen_by_model": user.split("Previous steps:\n", 1)[1].rsplit("\nWhat is the next action?", 1)[0],
           "target_action": r["messages"][2]["content"], "target_intent": r["messages"][2]["reasoning_content"],
           "episode_id": r["episode_id"]}
    if r["kind"] == "fork":
        e = eps.get(r["episode_id"])
        if e:
            st = next((s for s in e["steps"] if s["i"] == r["step_idx"]), None)
            rec["main_actually_did_here"] = (st or {}).get("action_str")
            rec["main_attempt_ended_by"] = e["ended_by"]
            rec["main_attempt_check"] = str(e["check_info"])[:200]
        rec["target_taken_from_successful_attempt"] = r["src_episode"]
    else:
        e = eps.get(r["episode_id"].split("~")[0])
        if e:
            rec["episode_steps"] = e["n_steps"]
            rec["episode_actions"] = [s["action_str"] for s in e["steps"]]
            if e.get("recovery"):
                rec["recovery"] = {k: e["recovery"].get(k) for k in ("kind", "mistake", "mistake_step")}
    items.append(rec)
json.dump(items, open(os.path.join(a.out, "items.json"), "w"), indent=1)
print(f"{len(items)} rows exported -> {a.out}: " + json.dumps(dict(__import__("collections").Counter(x["kind"] for x in items))))
