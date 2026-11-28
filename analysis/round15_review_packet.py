"""Build a review packet for an independent check of the pool checkers on REAL rollouts (round 15 step 1).

Per template, up to --per verified successes and --per failures (failures that ended by claiming done/answering first).
For each: the goal, the checker verdict and detail, how the attempt ended, its answer, the action list, and the image
paths of the final screen (taken before the checker ran) and the last two pre-action screens. A reviewer (a Claude Code
subagent; no paid API) judges from the screens alone whether the goal was met in full, and the disagreements are
investigated before any row from that template is trained on.
Usage: python analysis/round15_review_packet.py <rollout dirs...> --out results/round15/review/packet.json
"""
import argparse
import glob
import json
import os
import random

ap = argparse.ArgumentParser()
ap.add_argument("dirs", nargs="+")
ap.add_argument("--out", required=True)
ap.add_argument("--per", type=int, default=1)
ap.add_argument("--seed", type=int, default=15)
a = ap.parse_args()

eps = []
for d in a.dirs:
    for f in sorted(glob.glob(os.path.join(d, "*.json"))):
        e = json.load(open(f))
        e["_dir"] = os.path.abspath(d)
        if e.get("success") is not None:
            eps.append(e)
rng = random.Random(a.seed)
by_t = {}
for e in eps:
    by_t.setdefault(e["template"], []).append(e)
items = []
for t, es in sorted(by_t.items()):
    ok = [e for e in es if e["success"]]
    bad = sorted([e for e in es if not e["success"]], key=lambda e: not (e["ended_by"].startswith("status") or e["ended_by"] == "answer"))
    rng.shuffle(ok)
    for e in ok[:a.per] + bad[:a.per]:
        imgs = [os.path.join(e["_dir"], s["img"]) for s in e["steps"][-2:] if s.get("img")]
        fin = os.path.join(e["_dir"], f"{e['id']}_final.jpg")
        items.append({"id": e["id"], "template": t, "app": e["app"], "goal": e["goal"], "checker_success": e["success"],
                      "checker_info": e["check_info"][:400], "ended_by": e["ended_by"], "answer": e["answer"],
                      "actions": [s.get("action_str") for s in e["steps"]],
                      "final_screen": fin if os.path.exists(fin) else None, "last_screens": imgs})
os.makedirs(os.path.dirname(a.out), exist_ok=True)
json.dump(items, open(a.out, "w"), indent=1)
print(f"{len(items)} items from {len(by_t)} templates -> {a.out}")
