"""App coverage, step 2: task proposals. Writes proposal packets (one per toured app that installs and opens: name,
F-Droid summary and description, its first-screen screenshot) for Claude Haiku subagents, which write 4 tasks per app
under fixed rules; then merges their outputs into data/fdroid/tasks.json (one template per task, tasks_fdroid.py).
Usage: python analysis/fdroid_propose.py packets --out results/fdroid/propose_packets.json [--skip_done]
       python analysis/fdroid_propose.py merge --inputs results/fdroid/proposals_*.json"""
import argparse
import glob
import hashlib
import html
import json
import os
import re

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOUR = os.path.join(ROOT, "results", "fdroid", "tour")


def packets(a):
    idx = json.load(open(os.path.join(ROOT, "data", "fdroid", "index-v2.json")))["packages"]
    apps = {x["pkg"]: x for f in ("apps250.json", "apps250b.json", "apps250c.json") if os.path.exists(os.path.join(ROOT, "data", "fdroid", f))
            for x in json.load(open(os.path.join(ROOT, "data", "fdroid", f)))}
    done = set()
    if a.skip_done:
        for f in glob.glob(os.path.join(ROOT, "results", "fdroid", "proposals_*.json")):
            done |= {t["pkg"] for t in json.load(open(f))} | set(json.load(open(f + ".covered")) if os.path.exists(f + ".covered") else [])
    out = []
    for f in sorted(glob.glob(os.path.join(TOUR, "*.json"))):
        r = json.load(open(f))
        png = os.path.join(TOUR, r["pkg"] + ".png")
        if r.get("install") != "ok" or not r.get("running") or not os.path.exists(png) or r["pkg"] in done:
            continue
        jpg = os.path.join(TOUR, r["pkg"] + ".jpg")
        if not os.path.exists(jpg):
            try:
                im = Image.open(png).convert("RGB")
            except Exception:  # a truncated screencap: the app is left out
                continue
            im.resize((im.width // 2, im.height // 2)).save(jpg, quality=85)
        m = idx[r["pkg"]]["metadata"]
        desc = re.sub(r"<[^>]+>", " ", html.unescape((m.get("description") or {}).get("en-US", "")))
        out.append({"pkg": r["pkg"], "name": apps[r["pkg"]]["name"], "categories": apps[r["pkg"]]["cats"],
                    "summary": apps[r["pkg"]]["summary"], "description": " ".join(desc.split())[:700],
                    "first_screen": jpg})
    json.dump(out, open(a.out, "w"), indent=1)
    print(len(out), "apps ->", a.out)


def merge(a):
    apps = {x["pkg"]: x for f in ("apps250.json", "apps250b.json", "apps250c.json") if os.path.exists(os.path.join(ROOT, "data", "fdroid", f))
            for x in json.load(open(os.path.join(ROOT, "data", "fdroid", f)))}
    tasks, seen = [], set()
    for f in a.inputs:
        for t in json.load(open(f)):
            if t.get("pkg") not in apps or not t.get("goal") or t["goal"] in seen:
                continue
            seen.add(t["goal"])
            k = sum(1 for x in tasks if x["pkg"] == t["pkg"])
            short = re.sub(r"[^a-z0-9]+", "_", t["pkg"].split(".")[-1].lower())[:24]
            h = hashlib.md5(t["pkg"].encode()).hexdigest()[:4]  # stable across runs (str hash() is salted)
            tasks.append({"name": f"fd_{short}_{h}_{k}", "pkg": t["pkg"],
                          "label": " ".join(re.sub(r"[\ufeff\u200b-\u200f\u202a-\u202e]", "", apps[t["pkg"]]["name"]).split()),
                          "goal": t["goal"].strip(), "kind": t.get("kind", "action"),
                          "end_state": t.get("end_state", ""), "difficulty": t.get("difficulty", "")})
    json.dump(tasks, open(os.path.join(ROOT, "data", "fdroid", "tasks.json"), "w"), indent=1)
    print(len(tasks), "tasks over", len({t["pkg"] for t in tasks}), "apps -> data/fdroid/tasks.json")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["packets", "merge"])
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "fdroid", "propose_packets.json"))
    ap.add_argument("--inputs", nargs="+", default=[])
    ap.add_argument("--skip_done", action="store_true")
    a = ap.parse_args()
    packets(a) if a.mode == "packets" else merge(a)
