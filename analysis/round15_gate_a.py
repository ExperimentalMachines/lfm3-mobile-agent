"""Round 15 gate A (docs/preregistrations/round-15-verified-own-rollouts.md, step 5): Main vs the candidate, greedy, on the
held-out pool, paired by (template, instance). Pass rule (fixed before training): candidate >= Main + 10 points on the
held-out templates (same apps), not worse on the held-out apps, and false "done" not higher.
Usage: python analysis/round15_gate_a.py results/round15/gate_a/gateA_main results/round15/gate_a/gateA_cand [--json out]
"""
import argparse
import glob
import json
import os
from math import comb

ap = argparse.ArgumentParser()
ap.add_argument("main")
ap.add_argument("cand")
ap.add_argument("--json", default="")
a = ap.parse_args()


def load(d):
    out = {}
    for f in glob.glob(os.path.join(d, "*.json")):
        e = json.load(open(f))
        if e.get("success") is None or str(e.get("ended_by", "")).startswith("agent_error"):
            continue
        out[(e["template"], e["id"].split("__")[1])] = e
    return out


def false_done(e):
    return not e["success"] and (e["ended_by"].startswith("status:complete") or e["ended_by"] == "answer")


def mcnemar(b, c):
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, k) for k in range(0, min(b, c) + 1)) / 2 ** n)


M, C = load(a.main), load(a.cand)
keys = sorted(set(M) & set(C))
res = {}
for split in ("heldout_template", "heldout_app"):
    ks = [k for k in keys if M[k]["split"] == split]
    m = sum(bool(M[k]["success"]) for k in ks)
    c = sum(bool(C[k]["success"]) for k in ks)
    only_c = sum(1 for k in ks if C[k]["success"] and not M[k]["success"])
    only_m = sum(1 for k in ks if M[k]["success"] and not C[k]["success"])
    res[split] = {"pairs": len(ks), "main": m, "cand": c, "main_rate": m / max(1, len(ks)), "cand_rate": c / max(1, len(ks)),
                  "only_cand": only_c, "only_main": only_m, "mcnemar_p": mcnemar(only_c, only_m),
                  "false_done_main": sum(false_done(M[k]) for k in ks), "false_done_cand": sum(false_done(C[k]) for k in ks),
                  "per_template": {t: [sum(bool(M[k]["success"]) for k in ks if k[0] == t), sum(bool(C[k]["success"]) for k in ks if k[0] == t),
                                       sum(1 for k in ks if k[0] == t)] for t in sorted({k[0] for k in ks})}}
def cluster_ci(ks, n_boot=4000, seed=7):
    """95% CI of (candidate - Main) success rate, resampling TEMPLATES with replacement (instances of a template are
    correlated). Reporting only; the gate rule below is unchanged."""
    import random as _r
    rng = _r.Random(seed)
    by = {}
    for k in ks:
        by.setdefault(k[0], []).append(bool(C[k]["success"]) - bool(M[k]["success"]))
    ts = sorted(by)
    if not ts:
        return None
    ds = []
    for _ in range(n_boot):
        pick = [rng.choice(ts) for _ in ts]
        vals = [v for t in pick for v in by[t]]
        ds.append(sum(vals) / len(vals))
    ds.sort()
    return [round(ds[int(0.025 * n_boot)], 3), round(ds[int(0.975 * n_boot)], 3)]


for split in ("heldout_template", "heldout_app"):
    res[split]["diff_ci95_template_clustered"] = cluster_ci([k for k in keys if M[k]["split"] == split])
ht, ha = res["heldout_template"], res["heldout_app"]
fd_m = ht["false_done_main"] + ha["false_done_main"]
fd_c = ht["false_done_cand"] + ha["false_done_cand"]
rule = {"heldout_template_plus_10pts": ht["cand_rate"] - ht["main_rate"] >= 0.10,
        "heldout_app_not_worse": ha["cand_rate"] >= ha["main_rate"],
        "false_done_not_higher": fd_c <= fd_m}
res["rule"] = rule
res["PASS"] = all(rule.values())
for split in ("heldout_template", "heldout_app"):
    r = res[split]
    print(f"{split}: pairs {r['pairs']}  Main {r['main']} ({r['main_rate']:.0%})  candidate {r['cand']} ({r['cand_rate']:.0%})  "
          f"only cand {r['only_cand']} / only Main {r['only_main']} (p={r['mcnemar_p']:.3f})  false done {r['false_done_main']} -> {r['false_done_cand']}"
          f"  diff 95% CI (template-clustered) {r['diff_ci95_template_clustered']}")
    for t, (m, c, n) in r["per_template"].items():
        print(f"   {t:34s} Main {m}/{n}  cand {c}/{n}")
print("rule:", rule, "=> GATE A", "PASS" if res["PASS"] else "FAIL")
if a.json:
    json.dump(res, open(a.json, "w"), indent=1)
