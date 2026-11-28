"""AndroidLab summary for one or more result folders: success rate over all tasks run, split into the stock apps the
round-15 pool also uses (Clock, Contacts, Settings) vs the other six apps, and per app.

A task with no result (crash before scoring) counts as a failure; a full run must have 138 tasks.
Usage: python eval/androidlab/summarize.py results/androidlab/<label> [more labels ...] [--json out.json]
"""
import argparse
import glob
import json
import os
from collections import defaultdict


def load(d):
    recs = []
    for p in sorted(glob.glob(os.path.join(d, "*.json"))):
        r = json.load(open(p))
        if "task_id" in r:
            recs.append(r)
    return recs


def rate(rs):
    k = sum(bool(r.get("success")) for r in rs)
    return k, len(rs), (100.0 * k / len(rs) if rs else 0.0)


def summarize(d):
    rs = load(d)
    by_group, by_app = defaultdict(list), defaultdict(list)
    for r in rs:
        by_group[r["group"]].append(r)
        by_app[r["app"]].append(r)
    sub = [r["subgoal_rate"] if r.get("subgoal_rate") is not None else float(bool(r.get("success"))) for r in rs]
    return {"label": os.path.basename(d.rstrip("/")), "n_tasks": len(rs), "overall": rate(rs),
            "stock_clock_contacts_settings": rate(by_group["stock"]), "other_six_apps": rate(by_group["other"]),
            "by_app": {a: rate(v) for a, v in sorted(by_app.items())},
            "mean_subgoal_rate": (100.0 * sum(sub) / len(sub)) if sub else None,
            "unscored": [r["task_id"] for r in rs if r.get("success") is None],
            "judges": sorted({r.get("judge") for r in rs})}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    out = [summarize(d) for d in a.dirs]
    for s in out:
        f = lambda t: f"{t[0]}/{t[1]} = {t[2]:.1f}%"  # noqa: E731
        print(f"== {s['label']}  ({s['n_tasks']} tasks; answer judge: {', '.join(map(str, s['judges']))})")
        print(f"  overall                          {f(s['overall'])}")
        print(f"  Clock/Contacts/Settings (stock)  {f(s['stock_clock_contacts_settings'])}")
        print(f"  other six apps                   {f(s['other_six_apps'])}")
        for app, t in s["by_app"].items():
            print(f"    {app:16s} {f(t)}")
        if s["mean_subgoal_rate"] is not None:
            print(f"  mean sub-goal rate               {s['mean_subgoal_rate']:.1f}%")
        if s["unscored"]:
            print(f"  unscored (counted as failures): {', '.join(s['unscored'])}")
        if s["n_tasks"] != 138:
            print(f"  note: {s['n_tasks']} of 138 tasks")
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
