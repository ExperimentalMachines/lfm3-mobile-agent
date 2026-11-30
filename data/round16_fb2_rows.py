#!/usr/bin/env python3
"""FB2 training rows (prereg 2026-12-01): FB1's rows with its correction rows replaced by all verified corrections of
nights 1-3, under FB1's mixing caps (data/round15_r3_mix.py, continuations at most 12 per template, 30 rows per
template, 4 stock apps <= 35 %).

Inputs (built before this script):
  data/round16/rows_fb1/rows.parquet               FB1 (its non-correction rows are kept as they are)
  data/round16/rows_fb2_recmix_mc12/rows.parquet   corrections: round15_rows.py on all recovery folders (new-app
                                                   continuations judged blind: results/round15/judge_n3rec/), then
                                                   round15_r3_mix.py --max_cont 12 --tmpl_rows 30 --stock_cap 0.35
Filters:
  1. no row whose text, outside the "Installed apps" line, names one of the 35 held-out apps (injected wrong-app
     detours that opened a held-out app; held-out templates and packages are asserted absent);
  2. wrong-app detours (row review 2026-12-01, 3 of 120 sampled rows confirmed wrong, all this pattern): after a
     mistake that opened an app the goal does not name, drop the continuation rows until the agent leaves that app
     (navigate_home / open_app); if it never does, drop all its continuation rows.
Usage: .venv-data/bin/python data/round16_fb2_rows.py
"""
import collections
import glob
import json
import re
import sys

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, "data")
sys.path.insert(0, "eval/pool")
from registry import BY_NAME  # noqa: E402
from round15_r3_mix import app_group  # noqa: E402

R = "results/round15/rollouts"
REC_DIRS = [f"{R}/recovery_v1", f"{R}/recovery_r3_mac", f"{R}/recovery_r3_agy_cut", f"{R}/ec2/recovery_r3"] + \
    [f"{R}/rec_n3_{h}" for h in "ec2 az1 az2 az3 az4 az5".split()]

fb1 = pq.read_table("data/round16/rows_fb1/rows.parquet")
cor = pq.read_table("data/round16/rows_fb2_recmix_mc12/rows.parquet")
assert fb1.schema.equals(cor.schema, check_metadata=False)
base = fb1.filter(pa.array([k != "recovery" for k in fb1.column("kind").to_pylist()]))
out = pa.concat_tables([base, cor.cast(base.schema)])
ids = [f"{e}#{s}" for e, s in zip(out.column("episode_id").to_pylist(), out.column("step_idx").to_pylist())]
seen, keep = set(), []
for i in ids:
    keep.append(i not in seen)
    seen.add(i)
out = out.filter(pa.array(keep))
stats = collections.Counter(rows_fb1_kept=base.num_rows, rows_corrections=cor.num_rows, dup=keep.count(False))

# held-out sets
h_t = set()
for d in ("heldout2", "heldout3", "heldout_fd"):
    h_t |= {json.load(open(f))["template"] for f in glob.glob(f"results/round15/{d}/main/*.json")}
held = json.load(open("data/fdroid/heldout_apps.json"))
hp = set(held["packages"])
tasks = json.load(open("data/fdroid/tasks.json"))
app2pkg = {t["name"].rsplit("_", 1)[0]: t["pkg"] for t in tasks}
hl = {t["label"] for t in tasks if t["pkg"] in hp} | {"Catima", "openScale", "MedTimer", "Cavity", "Forkful"}
tm = out.column("template").to_pylist()
assert not [x for x in tm if x in h_t or app2pkg.get(x.rsplit("_", 1)[0]) in hp or getattr(BY_NAME.get(x), "app", None) in hl]
pat = re.compile("|".join(re.escape(x) for x in sorted(hl, key=len, reverse=True)))


def names_heldout(msgs):
    for m in msgs:
        c = m["content"] if isinstance(m["content"], str) else json.dumps(m["content"])
        if pat.search(re.sub(r"Installed apps?:[^\n]*", "", c)) or pat.search(m.get("reasoning_content") or ""):
            return True
    return False


m1 = [not names_heldout(x) for x in out.column("messages").to_pylist()]
stats["dropped_heldout_app_in_text"] = m1.count(False)
out = out.filter(pa.array(m1))

# wrong-app detours
eps = collections.defaultdict(list)
for d in REC_DIRS:
    for f in glob.glob(f"{d}/*.json"):
        try:
            e = json.load(open(f))
        except Exception:
            continue
        if e.get("recovery"):
            eps[e["id"]].append(e)
eid, si, kd = (out.column(c).to_pylist() for c in ("episode_id", "step_idx", "kind"))
drop = set()
for e_id in {x for x, k in zip(eid, kd) if k == "recovery"}:
    for e in eps.get(e_id, []):
        mm = re.search(r'"action_type":\s*"open_app",\s*"app_name":\s*"([^"]+)"', str(e["recovery"].get("mistake", "")))
        if not mm or mm.group(1).lower() in e["goal"].lower():
            continue
        ms = int(e["recovery"]["mistake_step"])
        leave = next((i for i, s in enumerate(e["steps"]) if i > ms and (s.get("action") or {}).get("action_type")
                      in ("navigate_home", "open_app")), None)
        drop |= {(e_id, i) for i in range(ms + 1, leave if leave is not None else len(e["steps"]))}
m2 = [not (k == "recovery" and (x, int(s)) in drop) for x, s, k in zip(eid, si, kd)]
stats["dropped_wrong_app_detour"] = m2.count(False)
out = out.filter(pa.array(m2))
pq.write_table(out, "data/round16/rows_fb2/rows.parquet")
tm = out.column("template").to_pylist()
man = {"rows": out.num_rows, "stats": dict(stats), "by_kind": dict(collections.Counter(out.column("kind").to_pylist())),
       "by_app_group": dict(collections.Counter(app_group(x) for x in tm)), "templates": len(set(tm)),
       "terminal_share": round(sum(out.column("is_terminal").to_pylist()) / out.num_rows, 3),
       "new_row_share_at_x5": round(out.num_rows * 5 / (out.num_rows * 5 + 92229), 3)}
json.dump(man, open("data/round16/rows_fb2/manifest.json", "w"), indent=1)
print(json.dumps(man, indent=1))
