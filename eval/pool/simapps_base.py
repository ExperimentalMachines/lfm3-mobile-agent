"""Round 15 overnight (prereg 2026-11-29): simulated apps for the pool. Each is a small web app (Flask + SQLite) that
runs on the emulator's HOST machine and is opened in the emulator's Chrome at http://10.0.2.2:<port>/ (the host as the
emulator sees it). `open_app("<Label>")` opens it like an installed app (pool_env.py). Checkers read the server's state
from the host side (http://127.0.0.1:<port>/state) and compare it EXACTLY with the state the task expects.

Contract every app server implements (simapps/<key>/server.py, `python server.py --port N --db PATH`):
  POST /reset   {"seed": int}  -> rebuild the database deterministically from the seed (same seed = same data)
  GET  /state                  -> JSON of ALL mutable user-visible data, canonical (lists sorted by id), no timestamps
                                  that change by themselves (store times the user chose, not wall-clock times)
  GET  /                       -> the app UI (mobile layout); every change goes through the UI's own forms/fetch calls
  POST /api/<action>           -> the same changes the UI makes, used ONLY by scripted positives/negatives in validation
No external network, no accounts. Ports: SIMAPPS below.
"""
import copy
import json
import time
import urllib.request

from tasks import T

EMU_HOST = "10.0.2.2"      # the host machine, as seen from the Android emulator
SIMAPPS = {                # key -> launcher label (what the agent's open_app uses), port, split
    "shop": {"label": "Cartwheel", "port": 18501, "split": "train"},
    "travel": {"label": "Wayfare", "port": 18502, "split": "train"},
    "food": {"label": "Forkful", "port": 18503, "split": "heldout_app"},
}
SIM_LABELS = {v["label"]: k for k, v in SIMAPPS.items()}


def host_url(app, path="/"):
    return f"http://127.0.0.1:{SIMAPPS[app]['port']}{path}"


def emu_url(app, path="/"):
    return f"http://{EMU_HOST}:{SIMAPPS[app]['port']}{path}"


def _req(url, payload=None, timeout=20):
    data = None if payload is None else json.dumps(payload).encode()
    r = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"},
                               method="GET" if payload is None else "POST")
    with urllib.request.urlopen(r, timeout=timeout) as f:
        return json.loads(f.read().decode() or "null")


def sim_state(app):
    return _req(host_url(app, "/state"))


def sim_reset(app, seed):
    return _req(host_url(app, "/reset"), {"seed": int(seed)})


def sim_api(app, action, payload):
    return _req(host_url(app, f"/api/{action}"), payload)


def open_in_chrome(d, app, path="/"):
    d.sh(f"am start -a android.intent.action.VIEW -d '{emu_url(app, path)}' com.android.chrome")


class SimTask(T):
    """A task in a simulated app. Subclasses set `simapp` and implement gen / goal / expected(p, s0) (the exact state the
    task should leave, computed from the post-setup state s0), and positive / negatives via sim_api (validation only).
    The device itself must not change (the exact-change layer still applies to device state)."""
    simapp = None
    max_steps = 25

    @property
    def app(self):
        return SIMAPPS[self.simapp]["label"]

    def setup(self, d, p, rng):
        sim_reset(self.simapp, p["seed"])
        p["_sim0"] = sim_state(self.simapp)

    def expected(self, p, s0):
        raise NotImplementedError

    def check(self, d, p, answer):
        time.sleep(1.0)  # let a last form submission land
        s = sim_state(self.simapp)
        want = self.expected(p, copy.deepcopy(p["_sim0"]))
        if self.answer:
            ok_ans, info = self.check_answer(p, answer)
            return ok_ans and s == p["_sim0"], f"{info} | state unchanged={s == p['_sim0']}"
        return s == want, ("exact" if s == want else f"state differs: {_diff(want, s)}")

    def check_answer(self, p, answer):
        raise NotImplementedError


def _diff(want, got, path="", out=None, limit=6):
    """Short description of the first differences (for check_info)."""
    out = [] if out is None else out
    if len(out) >= limit:
        return out
    if isinstance(want, dict) and isinstance(got, dict):
        for k in sorted(set(want) | set(got)):
            if want.get(k) != got.get(k):
                _diff(want.get(k), got.get(k), f"{path}.{k}", out, limit)
    elif isinstance(want, list) and isinstance(got, list) and len(want) == len(got):
        for i, (a, b) in enumerate(zip(want, got)):
            if a != b:
                _diff(a, b, f"{path}[{i}]", out, limit)
    else:
        out.append(f"{path}: want {str(want)[:80]} got {str(got)[:80]}")
    return out
