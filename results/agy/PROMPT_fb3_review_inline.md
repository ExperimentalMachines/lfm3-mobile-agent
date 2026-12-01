# Review request: app expansion (batch d) and the FB3 training-data design (read-only; answer from the material below)

You are reviewing an Android GUI-agent project (a 2B vision-language model, "Main", LoRA-trained). Be adversarial: look
for flaws that would make FB3 fail or make its evaluation misleading, and for benchmark overfitting ("benchmaxing").

## Facts so far
- FB1 (retrain from base + 9 % new diverse rows) vs Main on three held-out sets: solved 58 vs 53 (within noise in every
  set), false "done" 60 vs 46 -> Main stays.
- FB2 (FB1 + 4x more correction rows, 1,138 vs 288) on held-out 2: solved 10 vs Main 13 / FB1 14; false "done" 26 vs 14 /
  22. Cause found in the rows: every verified correction ends with the teacher's own "complete"; stop targets rose
  16.0 % -> 18.6 % of rows, while each false-"done" correction adds only one "keep going here" row.
- Batch d: 327 new F-Droid apps toured, 227 run, 112 got 448 tasks (Claude Haiku wrote them from first-screen
  screenshots under fixed rules). Three launcher profiles added to the device-profile rotation. First judged wave
  (blind Claude Haiku judge, calibrated precision 0.97 / recall 0.91 on checker-labelled episodes): Main 63/212 (30 %)
  solved on these never-seen apps, MAI-UI-8B teacher 45/92 (49 %). Main's failures: 70 false "complete", 21 wrong
  answers, 58 ran out of steps.

## Pre-registration entries (FB2 result and batch-d plan)
```

**2026-12-01 07:07 PHT: correction collection stopped** (owner asked whether more episodes would matter). Reasons: the mixing
caps already drop 41 % of built correction rows (4 stock apps at their 35 % ceiling, 29 task types capped), so more
pool-app corrections mostly never reach training; the three held-out sets (219 tasks) cannot resolve small effects; only
new-app corrections (all kept) add diversity. Night 3 total: 1,866 attempts; pool apps 725 verified (detour 306/412,
environment 181/275, false "done" 132/614, real mistake 106/158); new apps 407 (241 judged before the FB2 cut, 139
verified; 150 after the cut, not judged). az2 (05:52) and az4 (06:40) were deallocated when their queues ran out; at 07:06
runners stopped, all hosts synced, Azure deallocated, both teacher sessions stopped. EC2 left running only because the
AWS login had expired (to stop once renewed). FB2's evaluation continues on the Mac.

**2026-12-01 07:41 PHT: FB2 result: Main stays; the rule is decided on the first set, remaining FB2 runs stopped.**

| Held-out 2 (69) | Main | FB1 | FB2 |
|---|---|---|---|
| Solved | 13 | 14 | 10 |
| False "done" | 14 | 22 | 26 |
| Ran out of steps | 42 | 33 | 33 |

FB2 vs Main 2 / 5 (p = 0.45); FB2 vs FB1 4 / 8 (p = 0.39). Held-out 2 is worse than Main by 3 (> 2), so the rule fails
whatever the other two sets show; their runs were stopped at 07:41 before any episode finished (Mac freed).
Reading: 4x more corrections did not reduce premature "done"; it rose again. Every verified correction ends with the
teacher's own "complete", so FB2 gained 204 stop targets (293 -> 497, 16.0 % -> 18.6 % of rows) while each false-"done"
correction adds only one "keep going here" row (checked: that row is kept; the builder skips only replayed steps).
Lesson for the next round: "not finished yet" needs rows whose target continues on screens that look done, without
adding stop targets; corrections as built here shift the balance the other way.

**2026-12-01 08:32 PHT: app expansion, batch d (owner: "more different apps & tasks", "not finished yet"; before any
batch-d result).**
- Apps: the 327 selected F-Droid apps never toured (`data/fdroid/apps250c.json`): 227 install and run on the pool
  emulator, 220 got task packets, 112 got tasks (108 skipped by the fixed rules: server/account clients). 448 new tasks
  (2 short, 2 long, >= 1 question per app; same Haiku rules as before), merged with the 684 existing ones unchanged:
  1,132 tasks over 283 apps. None on a held-out app.
- Launchers: three home screens as device profiles (`launcher_murine` grid + clock widget, `launcher_milki`
  search-first, `launcher_pie` empty home + pie menu; F-Droid APKs sha-checked), added to the profile rotation of this
  batch. Wallpaper images cannot be set from the shell on this Android 13 image (`cmd wallpaper` only dims): not done.
- Rollouts: Main (Mac, Metal, 6 slots, T = 0.7, one attempt per task) on EC2 + az5 (6 emulators); MAI-UI-8B teacher
  (Colab L4, T = 0) on az1-az4 (8 emulators). Judged blind as before.
- FB3 (planned; final rows fixed before training): Main's recipe from base on FB1's non-correction rows + batch-d
  verified rows (teacher demonstrations, Main's judged successes) + corrections WITHOUT their final stop row, with the
  share of stop targets at most FB1's 16.0 %. Same three held-out sets and the same rule.
```

## FB3 row builder
```python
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

STOP_MAX = 0.160
fb1 = pq.read_table("data/round16/rows_fb1/rows.parquet")
base = fb1.filter(pa.array([k != "recovery" for k in fb1.column("kind").to_pylist()]))
bd = pq.read_table("data/round16/rows_bd_mix/rows.parquet").cast(base.schema)
cor = pq.read_table("data/round16/rows_fb2_recmix_mc12/rows.parquet").cast(base.schema)
is_stop = lambda t: ['"status"' in a or '"answer"' in a for a in t.column("gt_action").to_pylist()]
cor_nostop = cor.filter(pa.array([not s for s in is_stop(cor)]))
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
assert stop_share <= STOP_MAX, f"stop targets {stop_share:.3f} > {STOP_MAX}"
pq.write_table(out, "data/round16/rows_fb3/rows.parquet")
tm = out.column("template").to_pylist()
man = {"rows": out.num_rows, "stats": dict(stats), "stop_share": round(stop_share, 3),
       "by_kind": dict(collections.Counter(out.column("kind").to_pylist())),
       "by_app_group": dict(collections.Counter(app_group(x) for x in tm)), "templates": len(set(tm)),
       "fdroid_apps": len({x.rsplit("_", 1)[0] for x in tm if x.startswith("fd_")}),
       "new_row_share_at_x5": round(out.num_rows * 5 / (out.num_rows * 5 + 92229), 3)}
json.dump(man, open("data/round16/rows_fb3/manifest.json", "w"), indent=1)
print(json.dumps(man, indent=1))
```

## Questions
1. Will FB3's design (FB1 base rows + verified teacher demonstrations and Main's own judged successes on 112 new apps +
   corrections without their final stop row, stop targets <= 16 %) plausibly reduce false "done" and improve unseen-app
   success? What is the strongest reason it would not?
2. Is anything in the pipeline leaking held-out information or tuning to the held-out sets?
3. Removing the corrections' final stop row: could this teach the model never to stop, or create other side effects?
   Should the stop-share bound be different?
4. What single change to FB3 (before training) would most raise the chance of a real, measurable gain?

## Output
Start with `VERDICT: OK | CONCERNS | BLOCKING`, then a findings table (severity, where, finding, fix), then short answers.
