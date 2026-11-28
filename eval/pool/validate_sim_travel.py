"""Validate the Wayfare (sim app "travel") checkers server-side, without any emulator.

Starts simapps/travel/server.py in a subprocess on a temporary database (port 18502, from SIMAPPS), then for every
template x K instances (gen with random.Random(f"{name}-{k}")):
  reset state == wayfare.initial_state(seed)          (server and world model agree)
  setup -> check must FAIL                             (untouched start; answer tasks: empty answer)
  setup -> scripted positive (via /api) -> PASS
  setup -> each scripted negative -> FAIL
Prints one line per case and a summary table; exits 1 if any verdict is wrong.
Usage: python eval/pool/validate_sim_travel.py [--k 3] [--only name,name] [--out results/round15/pool/validation_sim_travel.json]
"""
import argparse
import json
import os
import random
import socket
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
from simapps_base import SIMAPPS, host_url, sim_state  # noqa: E402
from tasks_sim_travel import TRAVEL_TEMPLATES, W  # noqa: E402

APP = "travel"


def port_busy(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def start_server(db):
    port = SIMAPPS[APP]["port"]
    if port_busy(port):
        sys.exit(f"port {port} is already in use: stop the other {APP} server first")
    log = open(db + ".log", "w")
    proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "simapps", APP, "server.py"), "--port", str(port),
                             "--db", db], stdout=log, stderr=subprocess.STDOUT)
    for _ in range(100):
        try:
            urllib.request.urlopen(host_url(APP, "/state"), timeout=1).read()
            return proc
        except Exception:
            if proc.poll() is not None:
                sys.exit(f"server exited early; see {db}.log")
            time.sleep(0.1)
    proc.kill()
    sys.exit("server did not come up")


def fresh(p0):
    return json.loads(json.dumps(p0))


def run_case(t, p0, kind, idx=None):
    p = fresh(p0)
    t.setup(None, p, random.Random(1234))
    ans = ""
    if kind == "positive":
        r = t.positive(None, p)
        ans = r if (t.answer and isinstance(r, str)) else ""
    elif kind == "negative":
        r = t.negatives(None, p)[idx][1]()
        ans = r if (t.answer and isinstance(r, str)) else ""
    return t.check(None, p, ans)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=3)
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default=os.path.join(ROOT, "results/round15/pool/validation_sim_travel.json"))
    a = ap.parse_args()
    only = set(filter(None, a.only.split(",")))
    tmp = tempfile.mkdtemp(prefix="travel_validate_")
    proc = start_server(os.path.join(tmp, "travel.db"))
    results, summary = {}, []
    try:
        for t in TRAVEL_TEMPLATES:
            if only and t.name not in only:
                continue
            rec = {"app": t.app, "split": t.split, "answer": t.answer, "max_steps": t.max_steps, "cases": [], "ok": True}
            n_cases = n_good = 0
            pend = 0
            for k in range(a.k):
                p0 = t.gen(random.Random(f"{t.name}-{k}"))
                try:
                    p = fresh(p0)
                    t.setup(None, p, random.Random(1234))
                    pend += int(not p["_sim0"]["onboarding"]["terms_accepted"])
                    labels = [lab for lab, _ in t.negatives(None, p)]
                    cases = [("reset state == world model", None, True), ("untouched start", "untouched", False),
                             ("scripted positive", "positive", True)]
                    cases += [(f"negative: {lab}", ("negative", i), False) for i, lab in enumerate(labels)]
                    for label, kind, want in cases:
                        if kind is None:
                            got = sim_state(APP) == W.initial_state(p0["seed"])
                            info = "server /state after reset equals wayfare.initial_state" if got else "MISMATCH"
                        elif kind == "untouched":
                            got, info = run_case(t, p0, "untouched")
                        elif kind == "positive":
                            got, info = run_case(t, p0, "positive")
                        else:
                            got, info = run_case(t, p0, "negative", kind[1])
                        good = got == want
                        n_cases += 1
                        n_good += good
                        rec["cases"].append({"k": k, "case": label, "want": want, "got": got, "good": good, "info": info[:300]})
                        rec["ok"] &= good
                        print(f"{'OK ' if good else 'BAD'} {t.name} k{k} {label}: got {got} ({info[:110]})", flush=True)
                except Exception as e:
                    rec["ok"] = False
                    n_cases += 1
                    rec["cases"].append({"k": k, "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-800:]})
                    print(f"ERR {t.name} k{k}: {type(e).__name__}: {e}", flush=True)
                    traceback.print_exc()
            results[t.name] = rec
            summary.append((t.name, a.k, pend, n_cases, n_good, rec["ok"]))
    finally:
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()
    if a.out:
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        json.dump(results, open(a.out, "w"), indent=1)
    w = max(len(s[0]) for s in summary) if summary else 10
    print(f"\n{'template':<{w}}  inst  onboarding-pending  cases  correct  verdict")
    for name, k, pend, n, g, ok in summary:
        print(f"{name:<{w}}  {k:>4}  {pend:>18}  {n:>5}  {g:>7}  {'OK' if ok else 'QUARANTINE'}")
    bad = [s[0] for s in summary if not s[5]]
    print(f"VALIDATION {len(summary) - len(bad)}/{len(summary)} templates ok; quarantined: {bad}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
