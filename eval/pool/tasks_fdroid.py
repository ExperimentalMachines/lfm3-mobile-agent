"""App coverage (owner 2026-11-30): F-Droid apps beyond the pool (data/fdroid/apps250.json; AndroidWorld's apps and the
pool's apps excluded), one template per synthesized task (data/fdroid/tasks.json, analysis/fdroid_propose.py).
There is no hand-written checker: setup installs the app (fresh, from the host's APK folder), launches it once and
records its data files; check() records the evidence (which of the app's data files changed, the answer text) and
returns None = undecided. Success is decided offline by the judge (analysis/fdroid_judge.py), whose precision is
measured on checker-labelled pool episodes before any judged episode is used. Pool state changes (alarms, contacts,
settings, ...) still fail the episode through full_check's exact-change layer, and the whole-device diff is recorded."""
import json
import os
import time

import device
from tasks import T

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
APK_DIRS = [os.path.expanduser("~/fdroid_apks"), os.path.join(ROOT, "data", "fdroid", "apks")]
TASKS_FILE = os.environ.get("FDROID_TASKS", os.path.join(ROOT, "data", "fdroid", "tasks.json"))


def apk_path(pkg):
    for d in APK_DIRS:
        p = os.path.join(d, pkg + ".apk")
        if os.path.exists(p):
            return p
    return None


def app_files(d, pkg):
    out = d.su(f"find /data/data/{pkg} /data/user_de/0/{pkg} -type f -exec stat -c '%n|%s|%Y' {{}} + 2>/dev/null")
    files = {}
    for ln in out.splitlines():
        parts = ln.strip().rsplit("|", 2)
        if len(parts) == 3:
            files[parts[0]] = parts[1] + "|" + parts[2]
    return files


class FdroidTask(T):
    split = "train"
    max_steps = 25

    def __init__(self, spec):
        self.name, self.app, self.pkg = spec["name"], spec["label"], spec["pkg"]
        self._goal, self.answer = spec["goal"], spec.get("kind") == "answer"
        self.rubric = spec.get("end_state", "")

    def gen(self, rng):
        return {}

    def goal(self, p):
        return self._goal

    def setup(self, d, p, rng):
        if f"package:" not in d.sh(f"pm path {self.pkg}"):
            apk = apk_path(self.pkg)
            if apk is None:
                raise RuntimeError(f"no APK for {self.pkg}")
            out = d.adb("install", "-r", apk, timeout=240)
            if "Success" not in out:
                raise RuntimeError(f"install {self.pkg} failed: {out.strip()[-200:]}")
        device.EXTRA_APPS.clear()
        device.EXTRA_APPS[self.app] = self.pkg
        d.launch(self.pkg)  # first launch creates the app's default files; the agent starts from home
        time.sleep(4.0)
        d.force_stop(self.pkg)
        d.home()
        time.sleep(1.0)
        p["_files0"] = app_files(d, self.pkg)

    def check(self, d, p, answer):
        f0, f1 = p.get("_files0", {}), app_files(d, self.pkg)
        changed = sorted(k for k in f1 if f0.get(k) != f1[k]) + sorted(k for k in f0 if k not in f1)
        p["_app_changed"] = [c.split(f"/{self.pkg}/", 1)[-1] for c in changed][:40]
        p["_n_files0"] = len(f0)
        return None, json.dumps({"app_files_changed": len(changed), "answer": (answer or "")[:300]})


FDROID_TEMPLATES = []
if os.path.exists(TASKS_FILE):
    for s in json.load(open(TASKS_FILE)):
        FDROID_TEMPLATES.append(FdroidTask(s))
