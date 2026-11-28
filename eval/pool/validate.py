"""Validate every checker before any rollout (round 15 step 1).

For each template and K parameter draws, on a freshly restored device:
  setup -> check must be FALSE (untouched start)          [answer tasks: empty answer must be FALSE]
  setup -> scripted positive -> check must be TRUE
  setup -> each scripted negative -> check must be FALSE
A template with any wrong verdict is quarantined (not used for rollouts). Writes results/round15/pool/validation.json.
Usage: python eval/pool/validate.py --serial emulator-5570 [--k 2] [--only name,name]
"""
import argparse
import json
import os
import random
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(__file__))
from device import Dev  # noqa: E402
from tasks import TEMPLATES, prepare, settle_check  # noqa: E402

def main():
    global a, d, only, results
    ap = argparse.ArgumentParser()
    ap.add_argument("--serial", default="emulator-5570")
    ap.add_argument("--k", type=int, default=2)
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default="results/round15/pool/validation.json")
    a = ap.parse_args()

    d = Dev(a.serial)
    only = set(filter(None, a.only.split(",")))
    results = json.load(open(a.out)) if os.path.exists(a.out) and only else {}


    def run_case(t, p0, label, fn_name, neg_index=None):
        d.restore()
        p = json.loads(json.dumps(p0))
        rng = random.Random(1234)
        prepare(t, d, p, rng)
        ans = ""
        if fn_name == "positive":
            r = t.positive(d, p)
            ans = r if t.answer else ""
        elif fn_name == "negative":
            r = t.negatives(d, p)[neg_index][1]()
            ans = r if (t.answer and isinstance(r, str)) else ""
        return settle_check(t, d, p, ans)


    for t in TEMPLATES:
        if only and t.name not in only:
            continue
        rec = {"app": t.app, "split": t.split, "cases": [], "ok": True}
        for k in range(a.k):
            p0 = t.gen(random.Random(f"{t.name}-{k}"))
            try:
                # case 1: untouched start (also yields the negative labels from a set-up state)
                d.restore()
                p = json.loads(json.dumps(p0))
                prepare(t, d, p, random.Random(1234))
                got, info = settle_check(t, d, p, "")
                negs = [i for i, (lab, _) in enumerate(t.negatives(d, p)) if lab not in ("untouched", "empty")]
                labels = {i: lab for i, (lab, _) in enumerate(t.negatives(d, p))}
                cases = [("untouched start", None, False, (got, info)), ("scripted positive", "positive", True, None)]
                cases += [(f"negative: {labels[i]}", i, False, None) for i in negs]
                for label, fn, want, pre in cases:
                    if pre is not None:
                        got, info = pre
                    elif fn == "positive":
                        got, info = run_case(t, p0, label, "positive")
                    else:
                        got, info = run_case(t, p0, label, "negative", fn)
                    good = got == want
                    rec["cases"].append({"k": k, "case": label, "want": want, "got": got, "good": good, "info": info[:300]})
                    rec["ok"] &= good
                    print(f"{'OK ' if good else 'BAD'} {t.name} k{k} {label}: got {got} ({info[:120]})", flush=True)
            except Exception as e:
                rec["ok"] = False
                rec["cases"].append({"k": k, "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-800:]})
                print(f"ERR {t.name} k{k}: {type(e).__name__}: {e}", flush=True)
        results[t.name] = rec
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        json.dump(results, open(a.out, "w"), indent=1)

    bad = [n for n, r in results.items() if not r["ok"]]
    print(f"VALIDATION {len(results) - len(bad)}/{len(results)} templates ok; quarantined: {bad}")


if __name__ == "__main__":
    main()
