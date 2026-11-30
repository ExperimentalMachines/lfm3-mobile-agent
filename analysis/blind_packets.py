#!/usr/bin/env python3
"""Blind judge packets across models (FB1 pre-registration, 2026-11-30): the packets from analysis/fdroid_judge.py
carry the rollout folder (= the model) in their key and screenshot paths. This writes packets with random ids and
copies of the screenshots under neutral names, shuffled across models, split into parts for the judge subagents; the
id -> original key mapping stays in a separate file the judges never see.

  python analysis/blind_packets.py blind --packets a.json b.json --img_dir <dir> --out <blind.json> --map <map.json> --parts 12
  python analysis/blind_packets.py unblind --map <map.json> --verdicts <files...> --out <verdicts by original key>
"""
import argparse
import glob
import json
import os
import random
import secrets
import shutil

ap = argparse.ArgumentParser()
ap.add_argument("mode", choices=["blind", "unblind"])
ap.add_argument("--packets", nargs="+", default=[])
ap.add_argument("--img_dir")
ap.add_argument("--out", required=True)
ap.add_argument("--map", required=True)
ap.add_argument("--parts", type=int, default=1)
ap.add_argument("--verdicts", nargs="+", default=[])
a = ap.parse_args()

if a.mode == "blind":
    pk = [p for f in a.packets for p in json.load(open(f))]
    random.Random(secrets.randbits(64)).shuffle(pk)
    os.makedirs(a.img_dir, exist_ok=True)
    mp, out = {}, []
    for p in pk:
        bid = "ep_" + secrets.token_hex(4)
        mp[bid] = p["key"]
        q = {k: v for k, v in p.items() if k not in ("key", "screens")}
        q["key"] = bid
        q["screens"] = []
        for i, s in enumerate(p["screens"]):
            dst = os.path.abspath(os.path.join(a.img_dir, f"{bid}_{i}{os.path.splitext(s)[1]}"))
            shutil.copyfile(s, dst)
            q["screens"].append(dst)
        out.append(q)
    json.dump(mp, open(a.map, "w"), indent=1)
    json.dump(out, open(a.out, "w"), indent=1)
    n = len(out)
    for k in range(a.parts):
        part = out[k * n // a.parts:(k + 1) * n // a.parts]
        json.dump(part, open(a.out.replace(".json", f"_part{k}.json"), "w"), indent=1)
    print(n, "blinded packets in", a.parts, "parts ->", a.out, "| map ->", a.map)
else:
    mp = json.load(open(a.map))
    v = {}
    for f in a.verdicts:
        for x in json.load(open(f)):
            v[mp[x["key"]]] = {**x, "key": mp[x["key"]], "blind_id": x["key"]}
    json.dump(v, open(a.out, "w"), indent=1)
    print(len(v), "of", len(mp), "verdicts unblinded ->", a.out)
