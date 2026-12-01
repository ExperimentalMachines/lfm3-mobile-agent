"""adb access to one pool emulator (round 15, docs/preregistrations/round-15-verified-own-rollouts.md).

Everything goes through `adb -s <serial>` subprocess calls on the shared adb server (never killed or restarted).
Root is `su 0` (google_apis images). The device is reset by loading the emulator snapshot `pool_base`.
"""
import os
import shlex
import subprocess
import time

ADB = os.environ.get("ADB", "/opt/homebrew/bin/adb")
SNAPSHOT = "pool_base"

# Launcher label -> package on the pool image (read from the app drawer, 2026-11-28).
LABELS = {
    "Calculator": "com.darkempire78.opencalculator", "Calendar": "com.google.android.calendar",
    "Camera": "com.android.camera2", "Catima": "me.hackerchick.catima", "Chrome": "com.android.chrome",
    "Clock": "com.google.android.deskclock", "Contacts": "com.google.android.contacts",
    "Drive": "com.google.android.apps.docs", "Files": "com.google.android.documentsui", "Gmail": "com.google.android.gm",
    "Google": "com.google.android.googlequicksearchbox", "Habits": "org.isoron.uhabits",
    "Maps": "com.google.android.apps.maps", "Messages": "com.google.android.apps.messaging",
    "NotallyX": "com.philkes.notallyx", "openScale": "com.health.openscale", "Phone": "com.google.android.dialer",
    "Photos": "com.google.android.apps.photos", "Settings": "com.android.settings", "YouTube": "com.google.android.youtube",
    "YT Music": "com.google.android.apps.youtube.music",
}
# Round-15 apps NOT in the base snapshot: each apps2 task installs its app in setup (tasks_apps2.install_apps2). They are
# listed to the agent and launchable by open_app like the stock apps (missing from both until 2026-11-29 15:05 PHT, so
# earlier apps2 attempts had no app-list entry and no working open_app for their app).
APPS2_PKGS = {"AnkiDroid": "com.ichi2.anki", "Simple Time Tracker": "com.razeeman.util.simpletimetracker",
              "MedTimer": "com.futsch1.medtimer", "Cavity": "com.louis.app.cavity"}
AGENT_LABELS = {**LABELS, **APPS2_PKGS}
# App-coverage tasks (tasks_fdroid.py) install one extra app per episode; set in setup, cleared by tasks.prepare.
EXTRA_APPS: dict = {}

DESKCLOCK_DB = "/data/user_de/0/com.google.android.deskclock/databases/alarms.db"


SDK = os.environ.get("ANDROID_HOME", "/opt/homebrew/share/android-commandlinetools")


PROFILES = {
    "default": {},                                    # Pixel 6 AVD: 1080x2400 at 420 dpi, font 1.0
    "small": {"size": "720x1600", "density": 320},    # small / budget phone
    "dense": {"density": 500},                        # same panel, larger UI ("display size: large")
    "large_font": {"font_scale": "1.3"},              # accessibility font size
    "dark": {"night": True},                          # system dark theme (apps that follow it change every colour)
    "small_dark": {"size": "720x1600", "density": 320, "night": True},
    "dialogs": {"ask_permissions": True},             # apps ask for notifications again on launch (fresh-install pop-ups)
    # other home screens (2026-12-01, owner: different launchers/layouts; F-Droid APKs in $LAUNCHER_APKS, sha-checked at
    # download): launcher3-style grid with a clock widget; search-first; empty home with a pie menu
    "launcher_murine": {"launcher": "app.murinelauncher/com.android.launcher3.Launcher"},
    "launcher_milki": {"launcher": "com.milki.launcher/.app.activity.MainActivity"},
    "launcher_pie": {"launcher": "de.markusfisch.android.pielauncher/.activity.HomeActivity"},
}
LAUNCHER_APKS = os.environ.get("LAUNCHER_APKS", os.path.expanduser("~/launchers"))


class Dev:
    def __init__(self, serial: str, avd: str | None = None):
        self.serial = serial
        self.port = int(serial.split("-")[1])
        self.avd = avd or os.environ.get("POOL_AVD", "ma-pool")  # one AVD, many -read-only instances share its snapshot
        self.relaunches = 0

    def alive(self) -> bool:
        try:
            return self.adb("shell", "echo ok", timeout=10).strip() == "ok"
        except subprocess.TimeoutExpired:
            return False

    def relaunch(self, timeout=300) -> None:  # also the normal reset path (see restore)
        """The emulator can die on snapshot loads (hvf_map_safe FATAL seen 2026-11-28): kill this one emulator and
        boot it again straight from the base snapshot. Only this serial's emulator is touched; adb is never restarted."""
        self.relaunches += 1
        self.home_ready = False
        try:
            self.adb("emu", "kill", timeout=20)
        except subprocess.TimeoutExpired:
            pass
        t0 = time.time()
        while time.time() - t0 < 60 and self.serial in subprocess.run([ADB, "devices"], capture_output=True, text=True).stdout:
            time.sleep(2)
        subprocess.run(["pkill", "-f", f"[q]emu-system.*-port {self.port} "], capture_output=True)
        os.makedirs("logs", exist_ok=True)
        log = open(f"logs/emulator_pool_{self.port}.log", "a")
        subprocess.Popen([f"{SDK}/emulator/emulator", "-avd", self.avd, "-port", str(self.port), "-grpc", str(self.port + 3000),
                          "-snapshot", SNAPSHOT, "-no-snapshot-save", "-read-only", "-no-window", "-no-audio", "-no-boot-anim",
                          "-gpu", "swiftshader_indirect"], stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                         start_new_session=True)
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                if self.adb("shell", "getprop sys.boot_completed", timeout=10).strip() == "1":
                    time.sleep(3)
                    return
            except subprocess.TimeoutExpired:
                pass
            time.sleep(3)
        raise RuntimeError(f"{self.serial}: relaunch did not boot")

    # ---- raw adb ------------------------------------------------------------------------------------------
    def adb(self, *args, timeout=60) -> str:
        r = subprocess.run([ADB, "-s", self.serial, *args], capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL)
        return r.stdout

    def adb_bytes(self, *args, timeout=60) -> bytes:
        return subprocess.run([ADB, "-s", self.serial, *args], capture_output=True, timeout=timeout,
                              stdin=subprocess.DEVNULL).stdout

    def sh(self, cmd: str, timeout=60) -> str:
        return self.adb("shell", cmd, timeout=timeout)

    def su(self, cmd: str, timeout=60) -> str:
        return self.adb("shell", "su 0 sh -c " + shlex.quote(cmd), timeout=timeout)

    # ---- state helpers ------------------------------------------------------------------------------------
    def sql(self, db: str, query: str) -> list[list[str]]:
        out = self.su(f"sqlite3 {shlex.quote(db)} {shlex.quote(query)}")
        return [ln.split("|") for ln in out.splitlines() if ln.strip()]

    def setting(self, ns: str, key: str) -> str:
        return self.sh(f"settings get {ns} {key}").strip()

    def put_setting(self, ns: str, key: str, value) -> None:
        self.sh(f"settings put {ns} {key} {shlex.quote(str(value))}")

    def epoch(self) -> int:
        return int(self.sh("date +%s").strip())

    def clock(self) -> tuple[int, int, int, int]:
        """Device wall clock as shown on screen: (weekday 0=Mon, hour, minute, second)."""
        w, h, m, s = self.sh("date +%u:%H:%M:%S").strip().split(":")
        return int(w) - 1, int(h), int(m), int(s)

    def force_stop(self, pkg: str) -> None:
        self.sh(f"am force-stop {pkg}")

    def apply_profile(self, name: str) -> None:
        """Round-2 device profile (prereg 2026-11-29 04:34 PST), applied after restore() and before task setup. The
        read-only relaunch clears it again. Checkers read device state, so they apply unchanged."""
        pr = PROFILES[name]
        if "size" in pr:
            self.sh(f"wm size {pr['size']}")
        if "density" in pr:
            self.sh(f"wm density {pr['density']}")
        if "font_scale" in pr:
            self.put_setting("system", "font_scale", pr["font_scale"])
        if pr.get("night"):
            self.sh("cmd uimode night yes")
        if pr.get("launcher"):  # install the home app (the read-only relaunch removes it again) and make it the default
            pkg = pr["launcher"].split("/")[0]
            if pkg not in self.sh(f"pm list packages {pkg}"):
                self.adb("install", "-r", os.path.join(LAUNCHER_APKS, pkg + ".apk"), timeout=120)
            self.sh(f"cmd package set-home-activity {pr['launcher']}")
        if pr.get("ask_permissions"):  # revoke + clear the user-set flags, so the next launch asks again
            for pkg in sorted(set(LABELS.values())):
                self.sh(f"pm revoke {pkg} android.permission.POST_NOTIFICATIONS 2>/dev/null; "
                        f"pm clear-permission-flags {pkg} android.permission.POST_NOTIFICATIONS user-set user-fixed 2>/dev/null; true")
        if pr:
            time.sleep(3)  # let apps and the launcher re-lay out
            self.home()

    def home(self) -> None:
        self.sh("input keyevent KEYCODE_HOME")

    def launch(self, pkg: str) -> None:
        act = self.sh(f"cmd package resolve-activity --brief -c android.intent.category.LAUNCHER {pkg}").strip().splitlines()
        if act and "/" in act[-1]:
            self.sh(f"am start -W -n {act[-1].strip()}", timeout=30)

    def fix_owner(self, pkg: str, paths: list[str]) -> None:
        """After writing an app's files as root: give them back to the app and restore SELinux labels."""
        uid = self.su(f"stat -c %u /data/data/{pkg}").strip()
        for p in paths:
            self.su(f"[ -e {p} ] && chown {uid}:{uid} {p} && restorecon {p}")

    def app_db_write(self, pkg: str, db: str, statements: list[str]) -> None:
        """Seed an app database while the app is stopped (WAL checkpointed first so Room/SQLite see one file)."""
        self.force_stop(pkg)
        q = "PRAGMA wal_checkpoint(TRUNCATE);" + "".join(s.rstrip(";") + ";" for s in statements)
        self.su(f"sqlite3 {shlex.quote(db)} {shlex.quote(q)}")
        self.fix_owner(pkg, [db, db + "-wal", db + "-shm", db + "-journal"])

    def content_rows(self, uri: str, projection: str, where: str | None = None) -> list[dict]:
        cmd = f"content query --uri {uri} --projection {projection}"
        if where:
            cmd += f" --where {shlex.quote(where)}"
        rows = []
        for ln in self.sh(cmd).splitlines():
            if not ln.startswith("Row:"):
                continue
            body = ln.split(" ", 2)[2] if ln.count(" ") >= 2 else ""
            d = {}
            for part in body.split(", "):
                if "=" in part:
                    k, v = part.split("=", 1)
                    d[k.strip()] = v
                elif d:  # a value that itself contained ", "
                    last = list(d)[-1]
                    d[last] += ", " + part
            rows.append(d)
        return rows

    # ---- reset --------------------------------------------------------------------------------------------
    def restore(self, snapshot: str = SNAPSHOT, timeout=90) -> float:
        """Reset to the base snapshot. Instances run with -read-only (several share one AVD), and a -read-only emulator
        refuses console snapshot loads ("KO: Snapshot load is disabled"), so the reset is a relaunch that boots from
        the snapshot (6-10 s). Verified 2026-11-28: an alarm and a setting added before the reset are gone after it."""
        t0 = time.time()
        for attempt in range(3):
            try:
                self.relaunch()
                return time.time() - t0
            except (RuntimeError, subprocess.TimeoutExpired):
                if attempt == 2:
                    raise

    def _restore(self, snapshot: str = SNAPSHOT, timeout=90) -> float:
        t0 = time.time()
        out = self.adb("emu", "avd", "snapshot", "load", snapshot, timeout=timeout)
        if "KO" in out or "OK" not in out:
            raise RuntimeError(f"{self.serial}: snapshot load failed: {out.strip()[-200:]}")
        while time.time() - t0 < timeout:
            try:
                if self.sh("getprop sys.boot_completed", timeout=10).strip() == "1":
                    break
            except subprocess.TimeoutExpired:
                pass
            time.sleep(0.5)
        else:
            raise RuntimeError(f"{self.serial}: no shell after snapshot load")
        time.sleep(1.0)
        return time.time() - t0
