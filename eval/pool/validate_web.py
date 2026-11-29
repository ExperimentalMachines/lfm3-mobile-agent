"""Validate the web checkers (eval/pool/tasks_web.py) before any rollout: validate.py's three checks.

For each template and K parameter draws, each on a freshly restored device (Dev.restore(), as validate.py):
  setup -> check must be FALSE (untouched start)
  setup -> scripted positive -> check must be TRUE
  setup -> the scripted near-miss negatives -> check must be FALSE, and every near-miss URL must be in History
Differences from validate.py, all because a web check is `any(recorded URL matches)` over Chrome's History:
  * The near-misses of one draw share one restore: the check is monotone in the set of recorded URLs, so FALSE with
    all near-miss URLs recorded implies FALSE for each one alone. Each near-miss is still reported on its own line,
    and one whose URL is missing from History counts as a failure (its FALSE would prove nothing).
  * A case is decided by ONE tasks.full_check after a 2 s settle (validate.py's settle_check re-checks after 3 s for
    async app writes; a web check already polls History for --url-wait s, and History commits 5-6 s after Chrome
    goes home, measured 2026-11-29).
  * The positive's info carries the page title Chrome recorded, so a bot wall or error page shows in the JSON.
Usage: python eval/pool/validate_web.py --serial emulator-5570 --out results/round15/pool/validation_web.json [--k 3]
       [--only name,name] [--ks 1,2] [--url-wait 10]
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
from tasks import chrome_urls, full_check, prepare  # noqa: E402
import tasks_web  # noqa: E402
from tasks_web import WEB_TEMPLATES, parse  # noqa: E402


def settle(t, d, p, answer, wait=2.0):
    time.sleep(wait)
    return full_check(t, d, p, answer)


def same_page(h, u):
    a, b = parse(h), parse(u)
    return a.host == b.host and a.path.rstrip("/") == b.path.rstrip("/")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--serial", default="emulator-5570")
    ap.add_argument("--k", type=int, default=3)
    ap.add_argument("--ks", default="", help="comma-separated draw indices to run (default: 0..k-1)")
    ap.add_argument("--only", default="")
    ap.add_argument("--url-wait", type=float, default=10.0)
    ap.add_argument("--out", default="results/round15/pool/validation_web.json")
    a = ap.parse_args()
    tasks_web.URL_WAIT = a.url_wait

    d = Dev(a.serial)
    only = set(filter(None, a.only.split(",")))
    ks = [int(x) for x in a.ks.split(",") if x.strip()] or list(range(a.k))
    results = json.load(open(a.out)) if os.path.exists(a.out) and (only or a.ks) else {}

    def fresh(t, p0):
        d.restore()
        p = json.loads(json.dumps(p0))
        prepare(t, d, p, random.Random(1234))  # web setup waits for the network
        return p

    for t in WEB_TEMPLATES:
        if only and t.name not in only:
            continue
        rec = results.get(t.name) or {}
        rec.update({"app": t.app, "site": t.site, "split": t.split})
        rec["cases"] = [c for c in rec.get("cases", []) if c.get("k") not in ks]
        for k in ks:
            p0 = t.gen(random.Random(f"{t.name}-{k}"))
            t0 = time.time()
            out = []
            try:
                p = fresh(t, p0)
                got, info = settle(t, d, p, "")
                out.append(("untouched start", False, got, info))

                p = fresh(t, p0)
                t.positive(d, p)
                got, info = settle(t, d, p, "")
                out.append(("scripted positive", True, got, info))

                p = fresh(t, p0)
                negs = [(lab, fn) for lab, fn in t.negatives(d, p) if lab not in ("untouched", "empty")]
                for _, fn in negs:
                    fn()
                got, info = settle(t, d, p, "")
                hist = chrome_urls(d, wait=1.0)
                urls = dict(t.neg_urls(p))
                for lab, _ in negs:
                    seen = any(same_page(h, urls[lab]) for h in hist)
                    out.append((f"negative: {lab}", False, got if seen else None,
                                info if seen else f"near-miss URL not in History: {urls[lab][:120]}"))
            except Exception as e:
                out.append(("error", None, f"{type(e).__name__}: {e}", traceback.format_exc()[-800:]))
            for label, want, got, info in out:
                good = want is not None and got == want
                rec["cases"].append({"k": k, "params": p0, "case": label, "want": want, "got": got, "good": good,
                                     "info": str(info)[:400]})
                print(f"{'OK ' if good else 'BAD'} {t.name} k{k} {label}: got {got} ({str(info)[:140]})", flush=True)
            print(f"--- {t.name} k{k} {time.time() - t0:.0f} s", flush=True)
        by_k = {}
        for c in rec["cases"]:
            by_k.setdefault(c["k"], []).append(c["good"])
        rec["runs_ok"] = sum(all(v) and len(v) >= 3 for v in by_k.values())
        rec["runs"] = len(by_k)
        rec["ok"] = rec["runs_ok"] == rec["runs"]
        results[t.name] = rec
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        json.dump(results, open(a.out, "w"), indent=1, ensure_ascii=False)

    bad = [n for n, r in results.items() if not r["ok"]]
    for n, r in results.items():
        print(f"{n:30s} {r['split']:12s} {r['runs_ok']}/{r['runs']} runs ok")
    print(f"VALIDATION {len(results) - len(bad)}/{len(results)} templates ok; quarantined: {bad}")


if __name__ == "__main__":
    main()
