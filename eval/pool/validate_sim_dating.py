"""Validate the Kindred (simapp "dating") checkers server-side only: no emulator, no adb.

Starts simapps/dating/server.py in a subprocess on a temporary database and a free port (never the live 18505), then for
each template x K instances, each case from a fresh setup(d=None, p, rng) (= POST /reset with the instance's seed):
  untouched start           -> check must FAIL   (answer tasks: empty answer)
  scripted positive (/api)  -> check must PASS
  each scripted negative    -> check must FAIL
Prints a table, optionally writes JSON (--out), exits non-zero on any wrong verdict or error.
Flask must be importable by this interpreter (the server runs with the same one), e.g.
  uv run --no-project --with flask python eval/pool/validate_sim_dating.py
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

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import simapps_base  # noqa: E402
from tasks_sim_dating import DATING_TEMPLATES  # noqa: E402

SERVER = os.path.join(HERE, "..", "..", "simapps", "dating", "server.py")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_server(port, db):
    log = open(db + ".log", "w")
    proc = subprocess.Popen([sys.executable, SERVER, "--port", str(port), "--db", db], stdout=log, stderr=subprocess.STDOUT)
    t0 = time.time()
    while time.time() - t0 < 20:
        if proc.poll() is not None:
            raise RuntimeError(f"server exited with {proc.returncode}; see {db}.log")
        try:
            simapps_base.sim_state("dating")
            return proc
        except OSError:
            time.sleep(0.3)
    proc.terminate()
    raise RuntimeError("server did not answer /state within 20 s")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=3, help="instances per template")
    ap.add_argument("--only", default="", help="comma-separated template names")
    ap.add_argument("--port", type=int, default=0, help="0 = a free port")
    ap.add_argument("--out", default="", help="optional JSON results path")
    a = ap.parse_args()
    only = set(filter(None, a.only.split(",")))
    port = a.port or free_port()
    simapps_base.SIMAPPS["dating"]["port"] = port  # host_url() reads this at call time
    tmp = tempfile.mkdtemp(prefix="datingval-")
    proc = start_server(port, os.path.join(tmp, "dating.db"))
    rows, results, bad = [], {}, 0

    def case(t, p0, fn):
        p = json.loads(json.dumps(p0))
        t.setup(None, p, random.Random(1234))
        ans = fn(t, p)
        return t.check(None, p, ans if (t.answer and isinstance(ans, str)) else "")

    try:
        for t in DATING_TEMPLATES:
            if only and t.name not in only:
                continue
            rec = {"app": t.app, "split": t.split, "ok": True, "cases": []}
            for k in range(a.k):
                p0 = t.gen(random.Random(f"{t.name}-{k}"))
                mode = "onboarding" if p0["seed"] % 2 else "ready"
                try:
                    probe = json.loads(json.dumps(p0))
                    t.setup(None, probe, random.Random(1234))
                    labels = [lab for lab, _ in t.negatives(None, probe)]
                    goal = t.goal(probe)
                    cases = [("untouched start", False, lambda t, p: None), ("scripted positive", True, lambda t, p: t.positive(None, p))]
                    cases += [(f"negative: {lab}", False, (lambda i: lambda t, p: t.negatives(None, p)[i][1]())(i))
                              for i, lab in enumerate(labels) if lab not in ("untouched", "empty")]
                    for label, want, fn in cases:
                        try:
                            got, info = case(t, p0, fn)
                        except Exception as e:  # an /api call refused = the script is wrong, not the checker
                            got, info = None, f"ERROR {type(e).__name__}: {getattr(e, 'read', lambda: b'')().decode()[:160] or e}"
                        good = got == want
                        bad += not good
                        rec["ok"] &= good
                        rec["cases"].append({"k": k, "seed": p0["seed"], "mode": mode, "case": label, "want": want,
                                             "got": got, "good": good, "info": info[:300]})
                        rows.append((t.name, k, mode, label, want, got, good, info))
                        print(f"{'OK ' if good else 'BAD'} {t.name} k{k} [{mode}] {label}: want {want} got {got}"
                              + ("" if good else f"  ({info[:160]})"), flush=True)
                    rec.setdefault("goals", []).append(goal)
                except Exception as e:
                    bad += 1
                    rec["ok"] = False
                    rec["cases"].append({"k": k, "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-800:]})
                    print(f"ERR {t.name} k{k}: {type(e).__name__}: {e}\n{traceback.format_exc()[-800:]}", flush=True)
            results[t.name] = rec
    finally:
        proc.terminate()
        proc.wait(timeout=10)

    print("\n%-30s %-5s %-11s %5s %5s" % ("template", "inst", "modes", "cases", "ok"))
    for name, rec in results.items():
        cs = [c for c in rec["cases"] if "case" in c]
        modes = sorted({c["mode"] for c in cs})
        print("%-30s %-5d %-11s %5d %5s" % (name, len({c["k"] for c in rec["cases"]}), "+".join(m[:5] for m in modes),
                                            len(cs), "yes" if rec["ok"] else "NO"))
    n_ok = sum(r["ok"] for r in results.values())
    print(f"VALIDATION {n_ok}/{len(results)} templates ok, {sum(len(r['cases']) for r in results.values())} cases, "
          f"{bad} wrong verdicts or errors")
    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        json.dump(results, open(a.out, "w"), indent=1)
    sys.exit(1 if bad or not results else 0)


if __name__ == "__main__":
    main()
