"""Round 15 diagnostic variants (prereg 2026-11-29 07:42 PHT) from one reviewed build of data/round15_rows.py.
A: all premature-done continuation rows + all forks (= target share) + real-mistake continuation rows (whole attempts,
   fixed order) up to the rest; no plain successes, teacher demos or injected-mistake rows.
B: every row of the build.
Usage: python data/round15_r2_variants.py <build_dir> <out_A_dir> <out_B_dir> [--share 0.35]
"""
import argparse
import json
import math
import os
import shutil

import pyarrow as pa
import pyarrow.parquet as pq

ap = argparse.ArgumentParser()
ap.add_argument("build")
ap.add_argument("out_a")
ap.add_argument("out_b")
ap.add_argument("--share", type=float, default=0.35)
a = ap.parse_args()

tab = pq.read_table(os.path.join(a.build, "rows.parquet"))
rows = tab.to_pylist()


def rkind(r):
    if r["kind"] != "recovery":
        return r["kind"]
    return {"r": "recovery_real", "j": "recovery_inject", "d": "recovery_done"}.get(r["episode_id"].split("__")[-1][0], "?")


done = [r for r in rows if rkind(r) == "recovery_done"]
fork = [r for r in rows if rkind(r) == "fork"]
real = [r for r in rows if rkind(r) == "recovery_real"]
n_total = math.floor((len(done) + len(fork)) / a.share)
n_real = n_total - len(done) - len(fork)
by_ep = {}
for r in sorted(real, key=lambda r: (r["episode_id"], r["step_idx"])):
    by_ep.setdefault(r["episode_id"], []).append(r)
picked = []
for ep in sorted(by_ep):  # whole attempts, fixed order (episode id)
    if len(picked) + len(by_ep[ep]) > n_real:
        continue
    picked += by_ep[ep]
rows_a = done + fork + picked
for out, rs in ((a.out_a, rows_a), (a.out_b, rows)):
    os.makedirs(out, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rs, schema=tab.schema), os.path.join(out, "rows.parquet"))
    kinds = {}
    for r in rs:
        kinds[rkind(r)] = kinds.get(rkind(r), 0) + 1
    json.dump({"rows": len(rs), "by_kind": kinds, "source_build": a.build,
               "done_fork_share": round((kinds.get("recovery_done", 0) + kinds.get("fork", 0)) / max(1, len(rs)), 3)},
              open(os.path.join(out, "manifest.json"), "w"), indent=1)
    print(out, len(rs), kinds)
shutil.copy(os.path.join(a.build, "manifest.json"), os.path.join(a.out_b, "build_manifest.json"))
