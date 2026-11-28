"""Validate the Forkful (simulated food-delivery app) checkers on the server alone: no emulator, no adb.

Starts simapps/food/server.py on a temporary database, then for every template x K instances:
  setup -> check must FAIL            (untouched start; answer tasks: empty answer)
  setup -> scripted positive -> PASS  (the same /api calls the UI makes)
  setup -> each scripted negative -> FAIL
plus: the same seed twice gives the same /state, and the UI routes answer. Prints a table; exits 1 on any wrong verdict.
Usage: python eval/pool/validate_sim_food.py [--k 3] [--only name,name] [--python PY_WITH_FLASK] [--out FILE.json]
"""
import argparse
import copy
import json
import os
import random
import socket
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simapps_base  # noqa: E402
from tasks_sim_food import FOOD_TEMPLATES  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SERVER = os.path.join(ROOT, "simapps", "food", "server.py")


def port_busy(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def get(url):
    with urllib.request.urlopen(url, timeout=10) as f:
        return f.status, f.read().decode()


def start_server(py, port, db):
    log = open(db + ".log", "w")
    proc = subprocess.Popen([py, SERVER, "--port", str(port), "--db", db], stdout=log, stderr=subprocess.STDOUT)
    t0 = time.time()
    while time.time() - t0 < 20:
        if proc.poll() is not None:
            raise SystemExit(f"server exited early (code {proc.returncode}); log: {db}.log\n" + open(db + ".log").read()[-2000:])
        try:
            get(f"http://127.0.0.1:{port}/state")
            return proc
        except Exception:
            time.sleep(0.3)
    proc.kill()
    raise SystemExit("server did not come up in 20 s")


def run_case(t, p0, kind, idx=None):
    p = copy.deepcopy(p0)
    t.setup(None, p, random.Random(1234))
    ans = ""
    if kind == "positive":
        r = t.positive(None, p)
        ans = r if t.answer else ""
    elif kind == "negative":
        r = t.negatives(None, p)[idx][1]()
        ans = r if (t.answer and isinstance(r, str)) else ""
    return t.check(None, p, ans)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=3)
    ap.add_argument("--only", default="")
    ap.add_argument("--python", default=sys.executable, help="interpreter with Flask for the server")
    ap.add_argument("--port", type=int, default=simapps_base.SIMAPPS["food"]["port"])
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    if subprocess.run([a.python, "-c", "import flask"], capture_output=True).returncode != 0:
        raise SystemExit(f"{a.python} cannot import flask: pass --python with a Flask-enabled interpreter")
    if port_busy(a.port):
        raise SystemExit(f"port {a.port} is already in use (a running Forkful server?): stop it or pass --port")
    simapps_base.SIMAPPS["food"]["port"] = a.port
    only = set(filter(None, a.only.split(",")))
    tmp = tempfile.mkdtemp(prefix="forkful_validate_")
    db = os.path.join(tmp, "food.db")
    proc = start_server(a.python, a.port, db)
    base = f"http://127.0.0.1:{a.port}"
    results, bad_total = {}, 0
    try:
        # ---- preflight: UI routes and determinism
        pre = []
        for path in ["/", "/static/app.js", "/static/app.css", "/data/catalog", "/data/user"]:
            st, body = get(base + path)
            pre.append((path, st == 200 and len(body) > 100))
        for seed in (11, 4242):
            s1 = (simapps_base.sim_reset("food", seed), simapps_base.sim_state("food"))[1]
            s2 = (simapps_base.sim_reset("food", seed), simapps_base.sim_state("food"))[1]
            pre.append((f"seed {seed} deterministic", s1 == s2))
        pre_ok = all(ok for _, ok in pre)
        print("preflight:", ", ".join(f"{n} {'ok' if ok else 'FAIL'}" for n, ok in pre))
        bad_total += 0 if pre_ok else 1

        for t in FOOD_TEMPLATES:
            if only and t.name not in only:
                continue
            t.settle = 0.0
            rec = {"split": t.split, "max_steps": t.max_steps, "cases": [], "pending": 0, "ok": True}
            for k in range(a.k):
                p0 = t.gen(random.Random(f"{t.name}-{k}"))
                rec["pending"] += int(p0["pending"])
                try:
                    p = copy.deepcopy(p0)
                    t.setup(None, p, random.Random(1234))
                    got, info = t.check(None, p, "")
                    negs = [(i, lab) for i, (lab, _) in enumerate(t.negatives(None, p)) if lab not in ("untouched", "empty")]
                    cases = [("untouched start", False, (got, info)), ("scripted positive", True, None)]
                    cases += [(f"negative: {lab}", False, i) for i, lab in negs]
                    for label, want, how in cases:
                        if isinstance(how, tuple):
                            got, info = how
                        elif how is None:
                            got, info = run_case(t, p0, "positive")
                        else:
                            got, info = run_case(t, p0, "negative", how)
                        good = got == want
                        rec["cases"].append({"k": k, "seed": p0["seed"], "pending": p0["pending"], "case": label,
                                             "want": want, "got": got, "good": good, "info": info[:400]})
                        rec["ok"] &= good
                        if not good:
                            print(f"BAD {t.name} k{k} seed={p0['seed']} {label}: got {got} ({info[:300]})", flush=True)
                except urllib.error.HTTPError as e:
                    rec["ok"] = False
                    rec["cases"].append({"k": k, "error": f"HTTP {e.code}: {e.read().decode()[:300]}"})
                    print(f"ERR {t.name} k{k}: HTTP {e.code} {rec['cases'][-1]['error']}", flush=True)
                except Exception as e:
                    rec["ok"] = False
                    rec["cases"].append({"k": k, "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-1200:]})
                    print(f"ERR {t.name} k{k}: {type(e).__name__}: {e}\n{traceback.format_exc()[-1200:]}", flush=True)
            results[t.name] = rec
    finally:
        proc.terminate()
        proc.wait(timeout=10)

    w = max(len(n) for n in results) if results else 10
    print(f"\n{'template':<{w}}  inst  pending  cases  wrong  max_steps  status")
    for n, r in results.items():
        wrong = sum(1 for c in r["cases"] if not c.get("good", False))
        print(f"{n:<{w}}  {a.k:>4}  {r['pending']:>7}  {len(r['cases']):>5}  {wrong:>5}  {r['max_steps']:>9}  "
              f"{'OK' if r['ok'] else 'QUARANTINE'}")
    bad = [n for n, r in results.items() if not r["ok"]]
    print(f"\nVALIDATION {len(results) - len(bad)}/{len(results)} templates ok; preflight {'ok' if pre_ok else 'FAILED'}; "
          f"quarantined: {bad}")
    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        json.dump({"preflight": pre, "templates": results}, open(a.out, "w"), indent=1)
    sys.exit(1 if (bad or bad_total) else 0)


if __name__ == "__main__":
    main()
