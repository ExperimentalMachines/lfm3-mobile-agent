#!/usr/bin/env python3
"""FB1 vs Main under the pre-registered rule (prereg 2026-11-30 14:31, definitions fixed 2026-12-01 01:22).

Sets (Mac, Metal, T = 0, paired by task instance):
  held-out 2      results/round15/heldout2/{main,fb1}     exact checker
  Catima/openScale results/round15/heldout3/{main,fb1}    exact checker; undecided (None) -> blind judge
  F-Droid (30 apps) results/round15/heldout_fd/{main,fb1} blind judge; a pool-state side effect (EXACT FAIL) = not solved
Solved: checker True or judge "success" ("uncertain" = not solved). False "done": unsolved and ended with the agent's own
"complete" or answer. Rule: FB1 replaces Main only if it solves more in total, no set is worse by more than 2, and the
summed false "done" is not higher. Sensitivity: the F-Droid set without tasks whose exact check fails for both models
through the app's own side effect (EXACT FAIL in both runs).
Usage: python analysis/fb1_score.py --map <blind map> --verdicts <verdict files...> --out <json>
"""
import argparse
import glob
import json
import math
import os

ap = argparse.ArgumentParser()
ap.add_argument("--map", required=True)
ap.add_argument("--verdicts", nargs="+", required=True)
ap.add_argument("--out", required=True)
a = ap.parse_args()
mp = json.load(open(a.map))
V = {}
for f in a.verdicts:
    for x in json.load(open(f)):
        V[mp[x["key"]]] = x["verdict"]
R = "results/round15"


def eps(set_dir, m):
    out = {}
    for f in glob.glob(f"{R}/{set_dir}/{m}/*.json"):
        e = json.load(open(f))
        out[(e["template"], e["id"].split("__")[1])] = e
    return out


def solved(e, m, judged_set):
    key = e["id"] + "__" + m
    if str(e.get("check_info", "")).startswith("EXACT FAIL"):
        return False, "exact_fail"
    if e.get("success") is True:
        return True, "checker"
    if e.get("success") is False and not judged_set:
        return False, "checker"
    if key in V:
        return V[key] == "success", "judge"
    return None, "missing"


def false_done(e, s):
    return (not s) and str(e.get("ended_by", "")).startswith(("status:complete", "answer"))


def mcnemar(b, c):
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


res, missing = {}, []
for name, d, judged in (("held-out 2", "heldout2", False), ("Catima/openScale", "heldout3", False), ("F-Droid 30 apps", "heldout_fd", True)):
    M, F = eps(d, "main"), eps(d, "fb1")
    keys = sorted(set(M) & set(F))
    row = {"n": len(keys), "main": 0, "fb1": 0, "only_fb1": 0, "only_main": 0, "fd_main": 0, "fd_fb1": 0, "both_exact_fail": 0}
    for k in keys:
        sm, wm = solved(M[k], "main", judged)
        sf, wf = solved(F[k], "fb1", judged)
        if sm is None or sf is None:
            missing.append((d, k, wm, wf))
            continue
        row["main"] += sm; row["fb1"] += sf
        row["only_fb1"] += sf and not sm; row["only_main"] += sm and not sf
        row["fd_main"] += false_done(M[k], sm); row["fd_fb1"] += false_done(F[k], sf)
        row["both_exact_fail"] += wm == "exact_fail" and wf == "exact_fail"
        if wm == "exact_fail" and wf == "exact_fail":
            row.setdefault("_ef_fd", [0, 0])
            row["_ef_fd"][0] += false_done(M[k], sm); row["_ef_fd"][1] += false_done(F[k], sf)
    row["p_mcnemar"] = round(mcnemar(row["only_fb1"], row["only_main"]), 3)
    res[name] = row
tot = {k: sum(r[k] for r in res.values()) for k in ("main", "fb1", "fd_main", "fd_fb1")}
worse = {s: r["main"] - r["fb1"] for s, r in res.items()}
rule = {"more_in_total": tot["fb1"] > tot["main"], "no_set_worse_by_more_than_2": all(v <= 2 for v in worse.values()),
        "false_done_not_higher": tot["fd_fb1"] <= tot["fd_main"]}
rule["FB1_replaces_Main"] = all(rule.values())
ef = res["F-Droid 30 apps"].get("_ef_fd", [0, 0])
sens = {"fd_main": tot["fd_main"] - ef[0], "fd_fb1": tot["fd_fb1"] - ef[1],
        "false_done_not_higher": tot["fd_fb1"] - ef[1] <= tot["fd_main"] - ef[0], "tasks_dropped": res["F-Droid 30 apps"]["both_exact_fail"]}
out = {"sets": res, "total": tot, "rule": rule, "sensitivity_without_both_exact_fail": sens, "missing": missing,
       "judged_keys": len(V)}
json.dump(out, open(a.out, "w"), indent=1)
print(json.dumps(out, indent=1))
