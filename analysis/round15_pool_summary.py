"""Summaries of round-15 pool rollouts (docs/preregistrations/round-15-verified-own-rollouts.md).

Per run directory (or several, pooled): attempts, success by split / template, greedy vs sampled, pass@k per task
instance, the share of instances with MIXED outcomes (the yield-pilot gate: >= 25% of train instances), how attempts
ended (false "done" = ended by status complete / answer and the checker says no), and verified successes per app.
Usage: python analysis/round15_pool_summary.py results/round15/rollouts/<run> [...] [--json out.json]
"""
import argparse
import glob
import json
import os
from collections import Counter, defaultdict

ap = argparse.ArgumentParser()
ap.add_argument("dirs", nargs="+")
ap.add_argument("--json", default="")
a = ap.parse_args()

eps = []
for d in a.dirs:
    for f in sorted(glob.glob(os.path.join(d, "*.json"))):
        eps.append(json.load(open(f)))
n_infra = sum(1 for e in eps if str(e.get("ended_by", "")).startswith("agent_error"))
eps = [e for e in eps if e.get("success") is not None and not str(e.get("ended_by", "")).startswith("agent_error")]
print(f"excluded {n_infra} attempts that ended on an infrastructure error (adb/server), not a model decision")

out = {"attempts": len(eps)}
by_split = defaultdict(list)
for e in eps:
    by_split[e["split"]].append(e)

def rate(xs):
    return f"{sum(bool(x['success']) for x in xs)}/{len(xs)}" if xs else "0/0"

print(f"attempts with a verdict: {len(eps)}")
for sp, xs in sorted(by_split.items()):
    g = [x for x in xs if x["temperature"] == 0]
    s = [x for x in xs if x["temperature"] > 0]
    inst = defaultdict(list)
    for x in xs:
        inst[(x["template"], x["id"].split("__")[1])].append(bool(x["success"]))
    mixed = sum(any(v) and not all(v) for v in inst.values())
    anyok = sum(any(v) for v in inst.values())
    ends = Counter(x["ended_by"].split(":")[0] + (":" + x["ended_by"].split(":")[1] if x["ended_by"].startswith("status") else "")
                   for x in xs)
    false_done = sum(1 for x in xs if not x["success"] and (x["ended_by"].startswith("status:complete") or x["ended_by"] == "answer"))
    apps = Counter(x["app"] for x in xs if x["success"])
    print(f"\n== {sp}: attempts {len(xs)}; success greedy {rate(g)}, sampled {rate(s)}")
    print(f"   instances {len(inst)}: pass@k (any success) {anyok} ({anyok / max(1, len(inst)):.0%}); "
          f"mixed {mixed} ({mixed / max(1, len(inst)):.0%})")
    print(f"   ended: {dict(ends)}; false done/answer: {false_done}")
    print(f"   verified successes per app: {dict(apps)}")
    tm = defaultdict(list)
    for x in xs:
        tm[x["template"]].append(x)
    for t, ys in sorted(tm.items()):
        print(f"   {t:38s} {rate(ys):>7s}  greedy {rate([y for y in ys if y['temperature'] == 0]):>5s}  "
              f"median steps {sorted(y['n_steps'] for y in ys)[len(ys) // 2]:>2d}  "
              f"false-done {sum(1 for y in ys if not y['success'] and (y['ended_by'].startswith('status:complete') or y['ended_by'] == 'answer'))}")
    out[sp] = {"attempts": len(xs), "greedy": rate(g), "sampled": rate(s), "instances": len(inst), "pass_at_k": anyok,
               "mixed": mixed, "false_done": false_done, "ends": dict(ends), "success_apps": dict(apps),
               "templates": {t: rate(ys) for t, ys in tm.items()}}
if a.json:
    json.dump(out, open(a.json, "w"), indent=1)
