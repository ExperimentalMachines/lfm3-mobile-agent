"""Round 15, round 3: build the training mix from reviewed row builds (data/round15_rows.py outputs) with explicit
distribution rules, so the mix is broad and non-repetitive (variant B: 80 % of rows from 4 stock apps, 84 distinct goals
over 259 episodes, one goal in 13 episodes).

Rules (applied to whole episodes, deterministic):
  1. no held-out template (asserted);
  2. exact duplicate rows (same screenshot + same action) dropped;
  3. demonstrations (own successes, teacher demos): at most 1 episode per (template, instance) and per distinct goal
     text; the shortest verified one is kept (fewest steps, then id);
  4. at most --max_inst demonstration episodes per template;
  5. continuations (real-mistake, injected, premature-done) and forks: at most --max_cont per template;
  6. at most --tmpl_rows rows per template (absolute, so the cap does not shrink with the mix);
  7. the 4 most-trained stock apps (Settings, Clock, NotallyX, Contacts) at most --stock_cap of all rows, and the
     simulated apps at most --sim_cap (long episodes in our own visual style), trimming the largest such template while
     it keeps more than --min_tmpl_rows; if a cap cannot be reached the manifest says so (stock_cap_reached).
Rules 6-7 drop whole episodes (demonstrations before continuations) from the most-represented templates first. The manifest reports the distribution by kind,
app group, app and template.
Usage: python data/round15_r3_mix.py <out_dir> <build_dir> [<build_dir> ...] [--max_inst 3] [--tmpl_rows 30] [--stock_cap 0.35]
"""
import argparse
import collections
import json
import os
import sys

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eval", "pool"))
from registry import BY_NAME  # noqa: E402

STOCK4 = {"Settings", "Clock", "NotallyX", "Contacts"}
DEMO = {"success", "teacher"}


def rkind(r):
    if r["kind"] != "recovery":
        return r["kind"]
    return {"r": "recovery_real", "j": "recovery_inject", "d": "recovery_done", "e": "recovery_env"}.get(r["episode_id"].split("__")[-1][0], "?")


def app_group(template):
    """By the template's module (an app such as Chrome has both stock and web templates)."""
    t = BY_NAME[template]
    if t.app in STOCK4:
        return "stock4"
    mod = type(t).__module__
    return {"tasks_web": "web", "tasks_apps2": "fdroid_apps2", "tasks_apps3": "stock_new", "tasks_fdroid": "fdroid_new"}.get(
        mod, "simulated" if mod.startswith("tasks_sim") else "stock_other")


def goal_of(r):
    for m in r["messages"]:
        if m["role"] != "user":
            continue
        c = m["content"] if isinstance(m["content"], str) else " ".join(
            (x.get("text") or "") for x in m["content"] if isinstance(x, dict))
        if "Goal:" in c:
            return c.split("Goal:")[1].split("\n")[0].strip()
    return ""


def act_key(r):
    return r["gt_action"] if isinstance(r["gt_action"], str) else json.dumps(r["gt_action"], sort_keys=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("builds", nargs="+")
    ap.add_argument("--max_inst", type=int, default=3)
    ap.add_argument("--max_cont", type=int, default=6)
    ap.add_argument("--tmpl_rows", type=int, default=30)
    ap.add_argument("--min_tmpl_rows", type=int, default=8)
    ap.add_argument("--stock_cap", type=float, default=0.35)
    ap.add_argument("--sim_cap", type=float, default=0.25, help="simulated apps: long episodes, our own visual style")
    a = ap.parse_args()
    rows, schema = [], None
    for b in a.builds:
        t = pq.read_table(os.path.join(b, "rows.parquet"))
        schema = schema or t.schema
        rows += t.to_pylist()
    n_in = len(rows)
    held = [r["template"] for r in rows if BY_NAME.get(r["template"]) is None or BY_NAME[r["template"]].split != "train"]
    assert not held, f"held-out or unknown templates in the builds: {sorted(set(held))[:10]}"
    seen, uniq = set(), []
    for r in sorted(rows, key=lambda r: (r["episode_id"], r["step_idx"])):  # rule 2
        k = (r["img_sha"], act_key(r))
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    eps = collections.OrderedDict()
    for r in uniq:
        eps.setdefault(r["episode_id"], []).append(r)
    info = {e: {"kind": rkind(rs[0]), "template": rs[0]["template"], "inst": e.split("__")[1] if "__" in e else e,
                "goal": goal_of(rs[0]), "n": len(rs)} for e, rs in eps.items()}
    keep, by_inst, by_goal, per_t_demo, per_t_cont = [], set(), set(), collections.Counter(), collections.Counter()
    for e in sorted(eps, key=lambda e: (info[e]["template"], info[e]["n"], e)):  # rules 3-5, shortest first
        i = info[e]
        if i["kind"] in DEMO:
            if (i["template"], i["inst"]) in by_inst or i["goal"] in by_goal or per_t_demo[i["template"]] >= a.max_inst:
                continue
            by_inst.add((i["template"], i["inst"]))
            by_goal.add(i["goal"])
            per_t_demo[i["template"]] += 1
        else:
            if per_t_cont[i["template"]] >= a.max_cont:
                continue
            per_t_cont[i["template"]] += 1
        keep.append(e)

    def total(es):
        return sum(len(eps[e]) for e in es)
    stock_cap_reached = True
    for _ in range(100000):  # rules 6-7: drop the last episode of the largest offending template
        n = total(keep)
        per_t = collections.Counter()
        for e in keep:
            per_t[info[e]["template"]] += len(eps[e])
        stock = sum(v for t, v in per_t.items() if BY_NAME[t].app in STOCK4)
        sim = sum(v for t, v in per_t.items() if app_group(t) == "simulated")
        over = [t for t, v in per_t.items() if v > a.tmpl_rows]
        if not over and stock <= a.stock_cap * n and sim <= a.sim_cap * n:
            break
        pool = over or [t for t in per_t if per_t[t] > a.min_tmpl_rows and (
            (stock > a.stock_cap * n and BY_NAME[t].app in STOCK4) or (sim > a.sim_cap * n and app_group(t) == "simulated"))]
        if not pool:
            stock_cap_reached = False
            break
        worst = max(pool, key=lambda t: (per_t[t], t))
        victim = max((e for e in keep if info[e]["template"] == worst), key=lambda e: (info[e]["kind"] in DEMO, e))
        keep.remove(victim)
    out_rows = [r for e in keep for r in eps[e]]
    os.makedirs(a.out, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(out_rows, schema=schema), os.path.join(a.out, "rows.parquet"))
    N = len(out_rows)
    C = collections.Counter
    pct = lambda c: {k: f"{v} ({v / max(1, N):.0%})" for k, v in c.most_common()}  # noqa: E731
    man = {"rows_in": n_in, "rows": N, "episodes": len(keep), "builds": a.builds, "rules": vars(a),
           "stock_cap_reached": stock_cap_reached,
           "by_kind": pct(C(rkind(r) for r in out_rows)),
           "by_app_group": pct(C(app_group(r["template"]) for r in out_rows)),
           "by_app": pct(C(BY_NAME[r["template"]].app for r in out_rows)),
           "templates": len({r["template"] for r in out_rows}),
           "distinct_goals": len({info[e]["goal"] for e in keep}),
           "max_rows_per_template": C(r["template"] for r in out_rows).most_common(3)}
    json.dump(man, open(os.path.join(a.out, "manifest.json"), "w"), indent=1)
    print(json.dumps(man, indent=1))


if __name__ == "__main__":
    main()
