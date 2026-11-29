"""App coverage, step 1: for each selected F-Droid app, install it on a pool emulator, open it, wait, screenshot its
first screen, record whether it installs/launches, uninstall. The screenshots ground the task proposals
(analysis/fdroid_propose.py). Usage: python eval/pool/fdroid_tour.py --serial emulator-5570 --shard 0/4 --out results/fdroid/tour"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from device import Dev  # noqa: E402
from tasks_fdroid import apk_path  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ap = argparse.ArgumentParser()
ap.add_argument("--serial", required=True)
ap.add_argument("--shard", default="0/1")
ap.add_argument("--out", default="results/fdroid/tour")
ap.add_argument("--apps", default="apps250.json", help="file in data/fdroid/")
a = ap.parse_args()
apps = json.load(open(os.path.join(ROOT, "data", "fdroid", a.apps)))
si, sn = (int(x) for x in a.shard.split("/"))
os.makedirs(a.out, exist_ok=True)
d = Dev(a.serial)
for x in apps[si::sn]:
    pkg = x["pkg"]
    rec_path = os.path.join(a.out, pkg + ".json")
    if os.path.exists(rec_path):
        continue
    rec = {"pkg": pkg, "name": x["name"]}
    t0 = time.time()
    try:
        apk = apk_path(pkg)
        out = d.adb("install", "-r", apk, timeout=240) if apk else "no apk"
        rec["install"] = "ok" if "Success" in out else out.strip()[-200:]
        if rec["install"] == "ok":
            act = d.sh(f"cmd package resolve-activity --brief -c android.intent.category.LAUNCHER {pkg}").strip().splitlines()
            rec["launcher"] = act[-1].strip() if act and "/" in act[-1] else None
            if rec["launcher"]:
                d.sh(f"am start -W -n {rec['launcher']}", timeout=40)
                time.sleep(5.0)
                png = d.adb_bytes("exec-out", "screencap", "-p", timeout=30)
                open(os.path.join(a.out, pkg + ".png"), "wb").write(png)
                rec["top"] = d.sh("dumpsys activity activities | grep -m1 -E 'topResumedActivity|mResumedActivity'").strip()[:200]
                rec["running"] = pkg in rec["top"]
            d.sh(f"am force-stop {pkg}")
            d.sh(f"pm uninstall {pkg}", timeout=60)
    except Exception as e:
        rec["error"] = f"{type(e).__name__}: {e}"[:300]
    rec["s"] = round(time.time() - t0, 1)
    json.dump(rec, open(rec_path, "w"))
    print(f"[{time.strftime('%H:%M:%S')}] {pkg} install={rec.get('install')} launcher={bool(rec.get('launcher'))} "
          f"running={rec.get('running')} {rec['s']}s", flush=True)
