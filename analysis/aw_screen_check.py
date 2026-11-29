"""AndroidWorld run validity: the agent's screenshots must change within episodes. 2026-11-30: candidate C's Linux run
(seed 7, ma-pool-az2) passed setup and reset checks but its emulator display froze: 32 episodes all black, every other
episode one identical frame throughout -> 0/116, a harness failure, not a model result. Run this before reporting any
AndroidWorld number. A run is INVALID if more than 10 % of its multi-step episodes show one unchanged screen.
Usage: python analysis/aw_screen_check.py results/androidworld_linux/<label>_seed<seed>"""
import glob
import gzip
import io
import json
import pickle
import sys

import numpy as np
from PIL import Image

d = sorted(p for p in glob.glob(sys.argv[1].rstrip("/") + "/run_2*") if not p.endswith(".log"))[-1]
frozen = dark = multi = 0
for f in glob.glob(d + "/*.pkl.gz"):
    x = pickle.load(gzip.open(f))
    ep = x[0] if isinstance(x, list) else x
    eo = ep.get("episode_data")
    if not isinstance(eo, dict):
        continue
    th = eo.get("screenshot_thumb_jpg") or []
    if len(th) < 3:
        continue
    multi += 1
    arr = [np.asarray(Image.open(io.BytesIO(t)).convert("L"), dtype=np.int16) for t in th]
    if max(float(np.abs(a - arr[0]).mean()) for a in arr[1:]) < 0.5:
        frozen += 1
    if max(float(a.mean()) for a in arr) < 15:
        dark += 1
out = {"run": d, "multi_step_episodes": multi, "frozen_screen_episodes": frozen, "all_dark_episodes": dark,
       "valid": frozen <= 0.10 * max(1, multi)}
print(json.dumps(out))
sys.exit(0 if out["valid"] else 1)
