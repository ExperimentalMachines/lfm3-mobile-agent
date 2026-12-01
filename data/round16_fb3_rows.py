#!/usr/bin/env python3
"""FB3 training rows (prereg 2026-12-01 08:32): more apps and tasks + "not finished yet" without extra stop targets.

  1. FB1's non-correction rows, unchanged (data/round16/rows_fb1/rows.parquet minus kind recovery);
  2. batch d (112 new F-Droid apps, 448 tasks): data/round15_rows.py on the bd_* rollout folders with the blind judge's
     verdicts (teacher demonstrations and Main's own successes), mixed with FB1's caps (data/round15_r3_mix.py defaults)
     -> data/round16/rows_bd_mix/rows.parquet (built before this script);
  3. corrections of nights 1-3 (FB2's capped set, data/round16/rows_fb2_recmix_mc12) WITHOUT their final stop row
     (FB2 lesson: each correction ends with the teacher's "complete"; FB2's stop targets rose 16.0 % -> 18.6 %);
  4. the same held-out and wrong-app-detour filters as FB2 (data/round16_fb2_rows.py);
  5. asserted: share of stop targets (status/answer) <= FB1's 16.0 %; no held-out template, package or app.
Usage: .venv-data/bin/python data/round16_fb3_rows.py
"""
import collections

import json
import sys

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, "data")
sys.path.insert(0, "eval/pool")
from round15_r3_mix import app_group  # noqa: E402

# 2026-12-01 independent review (results/agy/fb3_review/stand_in_review.md): keep the final stop row of FALSE-"DONE"
# corrections (the paired contrast: "keep going" on the screen Main stopped at, "complete" where the task is really
# done); drop it for the other correction modes; stop targets must stay in a band near FB1's 16.0 %.
STOP_BAND = (0.130, 0.165)
fb1 = pq.read_table("data/round16/rows_fb1/rows.parquet")
base = fb1.filter(pa.array([k != "recovery" for k in fb1.column("kind").to_pylist()]))
bd = pq.read_table("data/round16/rows_bd_mix/rows.parquet").cast(base.schema)
cor = pq.read_table("data/round16/rows_fb2_recmix_mc12/rows.parquet").cast(base.schema)
is_stop = lambda t: ['"status"' in a or '"answer"' in a for a in t.column("gt_action").to_pylist()]
done_mode = [e.split("__")[-1][:1] == "d" for e in cor.column("episode_id").to_pylist()]
cor_nostop = cor.filter(pa.array([(not s) or d for s, d in zip(is_stop(cor), done_mode)]))
# row review 2026-12-01 (results/round15/review/rows_bd): confirmed-wrong rows; whole episodes where the judge was wrong
review = json.load(open("results/round15/review/rows_bd/confirmed_wrong.json"))
bad_rows = {(x["episode_id"], int(x["step_idx"])) for x in review["rows"]}
bad_eps = set(review["episodes"])
bad_tm = set(review.get("templates_excluded", []))
bd = bd.filter(pa.array([(e, int(s)) not in bad_rows and e not in bad_eps and t not in bad_tm for e, s, t in
                         zip(bd.column("episode_id").to_pylist(), bd.column("step_idx").to_pylist(), bd.column("template").to_pylist())]))
carve = set(json.load(open("results/fdroid/heldout_apps_bd.json"))["tasks"])
assert not [t for t in bd.column("template").to_pylist() if t in carve], "carve-out task in batch-d rows"
out = pa.concat_tables([base, bd, cor_nostop])
ids = [f"{e}#{s}" for e, s in zip(out.column("episode_id").to_pylist(), out.column("step_idx").to_pylist())]
seen, keep = set(), []
for i in ids:
    keep.append(i not in seen)
    seen.add(i)
out = out.filter(pa.array(keep))
stats = collections.Counter(rows_fb1_kept=base.num_rows, rows_batch_d=bd.num_rows, rows_corrections=cor.num_rows,
                            corrections_stop_rows_dropped=cor.num_rows - cor_nostop.num_rows, dup=keep.count(False))

# FB2's held-out and wrong-app filters (same rules as data/round16_fb2_rows.py)
import glob as _g, re as _re  # noqa: E401,E402
h_t = set()
for d in ("heldout2", "heldout3", "heldout_fd"):
    h_t |= {json.load(open(f))["template"] for f in _g.glob(f"results/round15/{d}/main/*.json")}
held = json.load(open("data/fdroid/heldout_apps.json"))
hp = set(held["packages"])
tasks = json.load(open("data/fdroid/tasks.json"))
app2pkg = {t["name"].rsplit("_", 1)[0]: t["pkg"] for t in tasks}
hl = {t["label"] for t in tasks if t["pkg"] in hp} | {"Catima", "openScale", "MedTimer", "Cavity", "Forkful"}
from registry import BY_NAME  # noqa: E402
tm = out.column("template").to_pylist()
bad = [x for x in tm if x in h_t or app2pkg.get(x.rsplit("_", 1)[0]) in hp or getattr(BY_NAME.get(x), "app", None) in hl]
assert not bad, f"held-out rows: {sorted(set(bad))[:5]}"
pat = _re.compile("|".join(_re.escape(x) for x in sorted(hl, key=len, reverse=True)))


def names_heldout(msgs):
    for m in msgs:
        c = m["content"] if isinstance(m["content"], str) else json.dumps(m["content"])
        if pat.search(_re.sub(r"Installed apps?:[^\n]*", "", c)) or pat.search(m.get("reasoning_content") or ""):
            return True
    return False


m1 = [not names_heldout(x) for x in out.column("messages").to_pylist()]
stats["dropped_heldout_app_in_text"] = m1.count(False)
out = out.filter(pa.array(m1))
wrong = {tuple(x) for x in json.load(open("results/round15/review/rows_fb2/wrong_app_dropped.json"))}
m2 = [not (k == "recovery" and (e, int(s)) in wrong) for e, s, k in
      zip(out.column("episode_id").to_pylist(), out.column("step_idx").to_pylist(), out.column("kind").to_pylist())]
stats["dropped_wrong_app_detour"] = m2.count(False)
out = out.filter(pa.array(m2))

stop_share = sum(is_stop(out)) / out.num_rows
assert STOP_BAND[0] <= stop_share <= STOP_BAND[1], f"stop targets {stop_share:.3f} outside {STOP_BAND}"
assert not [t for t in out.column("template").to_pylist() if t in carve], "carve-out task in FB3 rows"
pq.write_table(out, "data/round16/rows_fb3/rows.parquet")
tm = out.column("template").to_pylist()
man = {"rows": out.num_rows, "stats": dict(stats), "stop_share": round(stop_share, 3),
       "by_kind": dict(collections.Counter(out.column("kind").to_pylist())),
       "by_app_group": dict(collections.Counter(app_group(x) for x in tm)), "templates": len(set(tm)),
       "fdroid_apps": len({x.rsplit("_", 1)[0] for x in tm if x.startswith("fd_")}),
       "new_row_share_at_x5": round(out.num_rows * 5 / (out.num_rows * 5 + 92229), 3)}
json.dump(man, open("data/round16/rows_fb3/manifest.json", "w"), indent=1)
print(json.dumps(man, indent=1))
