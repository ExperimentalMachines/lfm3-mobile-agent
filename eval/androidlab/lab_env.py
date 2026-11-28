"""AndroidLab device + environment for our screenshot-only agents (no XML or SoM labels reach the agent).

LabDevice  one AndroidLab emulator on its own console port (default 5580), started the way AndroidLab's eval does it
           (evaluation/auto_test.py Instance.initialize_single_task: `emulator -avd <AVD> -no-snapshot-save -no-window
           -no-audio`, wait until init.svc.bootanim = stopped) plus -read-only (the AVD files are never written, which
           replaces AndroidLab's per-worker AVD copy), -no-snapshot-load (the published AVD's default_boot snapshot has
           no RAM image, so it cold-boots anyway) and -memory (2,048 MB = the AVD's own hw.ramSize). Every task boots a fresh
           emulator and stops it afterwards, as AndroidLab does. Only this emulator is ever stopped: `adb emu kill` on
           its serial, then its own qemu process by exact PID. The shared adb server is never restarted.
           backend "docker" (Linux x86_64 hosts, untested here): the same steps inside AndroidLab's Docker image, one
           fresh container per task (as AndroidLab's Docker_Instance), adb reached with `docker exec`.
LabEnv     eval/pool/pool_env.PoolEnv (AndroidWorld action semantics over adb) with the real screen size for scroll and
           open_app resolved against this device's launcher labels; `controller` is a small adb shim so the GUI-Owl
           and MAI-UI agents' android_world adb_utils calls (swipes) run on the same device.
"""
import os
import re
import signal
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "eval", "pool"))

from device import Dev  # noqa: E402
from pool_env import PoolEnv  # noqa: E402

SDK = os.environ.get("ANDROID_HOME", "/opt/homebrew/share/android-commandlinetools")
AVD_HOME = os.environ.get("ANDROIDLAB_AVD_HOME", os.path.join(ROOT, "third_party", "androidlab_avd"))
AVD_NAME = "Pixel_7_Pro_API_33"

LABELS_JSON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "labels.json")
# Benchmark infrastructure on the AVD, not user apps (input method, accessibility XML dumper).
INFRA_PACKAGES = {"com.android.adbkeyboard", "com.example.android.xml_parser"}
# Launcher labels on the AVD's home screen (snapshots/default_boot/screenshot.png); the full list comes from the
# launcher's icon cache on the first boot (LabDevice.launcher_labels) and is kept in labels.json for every run.
HOME_LABELS = {
    "Cantook": "com.aldiko.android", "Pi Music Player": "com.Project100Pi.themusicplayer",
    "Calendar": "com.skuld.calendario", "Zoom": "us.zoom.videomeetings", "Bluecoins": "com.rammigsoftware.bluecoins",
    "MAPS.ME": "com.mapswithme.maps.pro", "Contacts": "com.google.android.contacts",
    "Clock": "com.google.android.deskclock", "Settings": "com.android.settings", "Gmail": "com.google.android.gm",
    "Photos": "com.google.android.apps.photos", "YouTube": "com.google.android.youtube",
    "Phone": "com.google.android.dialer", "Messages": "com.google.android.apps.messaging", "Chrome": "com.android.chrome",
}

# Every adb_query in AndroidLab's task YAML (evaluation/config/*.yaml @ 4bfe108), checked by hand.
AUDITED_QUERIES = {
    "adb shell 'getprop persist.sys.timezone'", "adb shell getprop ro.build.version.release",
    "adb shell pm list packages | grep 'com.booking'", "adb shell settings get global airplane_mode_on",
    "adb shell settings get global bluetooth_on", "adb shell settings list system | grep volume_alarm_speaker",
    "adb shell settings list system | grep volume_ring_speaker",
}


class LabDevice(Dev):
    def __init__(self, serial="emulator-5580", avd=AVD_NAME, avd_home=AVD_HOME, ram_mb=2048, gpu="swiftshader_indirect",
                 backend="local", docker_image="android_eval:latest", log_dir="logs"):
        super().__init__(serial, avd=avd)
        self.avd_home, self.ram_mb, self.gpu, self.backend = avd_home, ram_mb, gpu, backend
        self.docker_image, self.log_dir = docker_image, log_dir
        # The AVD names skin "pixel_7_pro", which a command-line SDK does not ship (the emulator refuses to start):
        # give its screen size directly instead.
        self.display_flags = ["-skin", "1440x3120"]
        self.proc = None
        self.qemu_pid = None
        self.container = None
        self.adb_prefix = [os.environ.get("ADB", "/opt/homebrew/bin/adb")]

    # adb through a prefix so the docker backend can run it inside the container --------------------------------
    def adb(self, *args, timeout=60) -> str:
        r = subprocess.run([*self.adb_prefix, "-s", self.serial, *args], capture_output=True, text=True,
                           timeout=timeout, stdin=subprocess.DEVNULL)
        return r.stdout

    def adb_bytes(self, *args, timeout=60) -> bytes:
        return subprocess.run([*self.adb_prefix, "-s", self.serial, *args], capture_output=True, timeout=timeout,
                              stdin=subprocess.DEVNULL).stdout

    def adb_rc(self, *args, timeout=60):
        r = subprocess.run([*self.adb_prefix, "-s", self.serial, *args], capture_output=True, text=True,
                           timeout=timeout, stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout, r.stderr

    def run_lab_command(self, command: str, timeout=60) -> str:
        """AndroidLab's controller.run_command for the per-step adb_query strings of its task YAML: every "adb" becomes
        "adb -s <serial>", run by a shell (they contain pipes and quotes); stdout.strip() on success, else "ERROR"."""
        if command not in AUDITED_QUERIES:  # shell=True below: only the seven strings read from AndroidLab's YAML
            raise ValueError(f"unaudited AndroidLab adb_query {command!r}")
        adb = " ".join(self.adb_prefix)
        cmd = command.replace("adb", f"{adb} -s {self.serial} ")
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        return r.stdout.strip() if r.returncode == 0 else "ERROR"

    # lifecycle -----------------------------------------------------------------------------------------------
    def _qemu_pid(self):
        out = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True).stdout
        for ln in out.splitlines():
            pid, _, cmd = ln.strip().partition(" ")
            if "qemu-system" in cmd and f"-avd {self.avd} " in cmd and f"-port {self.port} " in cmd:
                return int(pid)
        return None

    def start(self, timeout=600):
        os.makedirs(self.log_dir, exist_ok=True)
        log = open(os.path.join(self.log_dir, f"emulator_androidlab_{self.port}.log"), "a")
        flags = ["-avd", self.avd, "-port", str(self.port), "-no-snapshot-save", "-no-window", "-no-audio",
                 "-read-only", "-no-snapshot-load", "-memory", str(self.ram_mb), "-gpu", self.gpu, *self.display_flags]
        if self.backend == "docker":  # AndroidLab's adb_client.py start_emulator() flags, in a fresh container
            flags = ["-avd", self.avd, "-port", str(self.port), "-no-snapshot-save", "-no-window", "-no-audio"]
            self.container = subprocess.run(["docker", "run", "-itd", "--privileged", self.docker_image],
                                            capture_output=True, text=True, check=True).stdout.strip()
            self.adb_prefix = ["docker", "exec", "-i", self.container, "/root/.android/platform-tools/adb"]
            subprocess.Popen(["docker", "exec", "-d", self.container, "/root/.android/emulator/emulator", *flags],
                             stdout=log, stderr=log, stdin=subprocess.DEVNULL)
        else:
            if self._qemu_pid() is not None:
                raise RuntimeError(f"an emulator for {self.avd} on port {self.port} is already running")
            env = dict(os.environ, ANDROID_AVD_HOME=self.avd_home)
            self.proc = subprocess.Popen([f"{SDK}/emulator/emulator", *flags], stdout=log, stderr=log,
                                         stdin=subprocess.DEVNULL, env=env, start_new_session=True)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.proc is not None and self.proc.poll() is not None and self._qemu_pid() is None:
                raise RuntimeError(f"emulator exited (code {self.proc.returncode}); see {log.name}")
            try:
                if self.adb("shell", "getprop init.svc.bootanim", timeout=10).strip() == "stopped":
                    break
            except subprocess.TimeoutExpired:
                pass
            time.sleep(2)
        else:
            raise RuntimeError(f"{self.serial}: no boot after {timeout} s")
        self.qemu_pid = self._qemu_pid() if self.backend == "local" else None
        time.sleep(1)
        return time.time() - t0

    def stop(self):
        if self.backend == "docker":
            if self.container:
                subprocess.run(["docker", "rm", "-f", self.container], capture_output=True)
                self.container = None
            return
        try:
            self.adb("emu", "kill", timeout=20)
        except subprocess.TimeoutExpired:
            pass
        t0 = time.time()
        while time.time() - t0 < 30 and self._qemu_pid() is not None:
            time.sleep(1)
        pid = self._qemu_pid()
        if pid is not None and pid == self.qemu_pid:  # only the process this object started
            os.kill(pid, signal.SIGTERM)
            time.sleep(5)
            if self._qemu_pid() == pid:
                os.kill(pid, signal.SIGKILL)
        if self.proc is not None:
            try:
                self.proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                os.kill(self.proc.pid, signal.SIGKILL)
            self.proc = None

    def wait_device(self, timeout=60):
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                if self.adb("shell", "echo ok", timeout=10).strip() == "ok":
                    return True
            except subprocess.TimeoutExpired:
                pass
            time.sleep(1)
        return False

    # observations AndroidLab's checkers read ------------------------------------------------------------------
    def dump_xml(self, local_path, tries=6) -> bool:
        """AndroidLab's controller.get_xml: `uiautomator dump` to /sdcard, pull; 5 retries + 1 final attempt."""
        remote = "/sdcard/androidlab_ui.xml"
        for _ in range(tries):
            rc, out, err = self.adb_rc("shell", f"uiautomator dump {remote}", timeout=60)
            if rc == 0:
                data = self.adb_bytes("exec-out", f"cat {remote}", timeout=60)
                if data.strip():
                    open(local_path, "wb").write(data)
                    return True
            time.sleep(2)
        return False

    AC_XML = "/sdcard/Android/data/com.example.android.xml_parser/files/ui.xml"

    def pull_ac_xml(self, local_path, tries=6) -> bool:
        """AndroidLab's controller.get_ac_xml: the accessibility-service dump its AVD keeps up to date."""
        for _ in range(tries):
            data = self.adb_bytes("exec-out", f"cat {self.AC_XML}", timeout=60)
            if data.strip():
                open(local_path, "wb").write(data)
                return True
            time.sleep(2)
        return False

    def ac_alive(self) -> bool:
        """AndroidLab's controller.check_ac_survive: the service's ui.xml was written within 10 s of the device clock."""
        try:
            mtime = self.sh(f"stat -c %y {self.AC_XML}").strip()
            now = self.sh('date +"%H:%M:%S"').strip()
            fmt = lambda t: sum(int(float(x)) * m for x, m in zip(re.split(r"[:]", t), (3600, 60, 1)))  # noqa: E731
            t1 = fmt(mtime.split()[1].split(".")[0]) if "+" in mtime else fmt(mtime)
            return abs(t1 - fmt(now)) <= 10
        except Exception:
            return False

    LAUNCHER_ICON_DB = "/data/data/com.google.android.apps.nexuslauncher/databases/app_icons.db"

    def launcher_labels(self) -> dict:
        """Label -> package of every app the launcher lists (its icon cache: componentName, label), minus
        INFRA_PACKAGES; only packages that still have a launcher activity."""
        rows = self.sql(self.LAUNCHER_ICON_DB, "select componentName, label from icons;")
        launchable = set(re.findall(r"(\S+)/\S+", self.sh(
            "cmd package query-activities --brief -a android.intent.action.MAIN -c android.intent.category.LAUNCHER")))
        out = {}
        for r in rows:
            if len(r) < 2 or not r[1].strip():
                continue
            m = re.match(r"ComponentInfo\{([^/]+)/", r[0]) or re.match(r"([^/{]+)/", r[0])
            pkg = m.group(1) if m else None
            if pkg and (not launchable or pkg in launchable) and pkg not in INFRA_PACKAGES:
                out[r[1].strip()] = pkg
        return dict(sorted(out.items(), key=lambda kv: kv[0].lower()))

    def current_activity(self) -> str:
        out = self.sh("dumpsys window | grep mCurrentFocus")
        m = re.search(r"mCurrentFocus=\S+ \S+ ([^/\s}]+)", out)
        return m.group(1) if m else ""

    def size(self):
        m = re.search(r"(\d+)x(\d+)", self.sh("wm size"))
        return (int(m.group(1)), int(m.group(2))) if m else (1080, 2400)


def resolve_lab_label(name, labels):
    """Model's app name -> launcher label (same rule as eval/pool/pool_env.resolve_label: exact, case-insensitive,
    then the name's words contained in one label)."""
    if not name:
        return None
    n = name.strip().lower()
    for lab in labels:
        if lab.lower() == n:
            return lab
    toks = set(re.sub(r"[-_.]", " ", n).split()) - {"app", "the", "google"}
    hits = [lab for lab in labels if toks and toks <= set(re.sub(r"[-_.]", " ", lab.lower()).split())]
    return min(hits, key=len) if hits else None


class AdbShim:
    """Enough of android_env's AndroidEnv for android_world.env.adb_utils.issue_generic_request."""

    def __init__(self, dev):
        self.dev = dev

    def execute_adb_call(self, request):
        from android_env.proto import adb_pb2
        args = list(request.generic.args)
        out = self.dev.adb_bytes(*args, timeout=request.timeout_sec or 60)
        return adb_pb2.AdbResponse(status=adb_pb2.AdbResponse.Status.OK,
                                   generic=adb_pb2.AdbResponse.GenericResponse(output=out))


class LabEnv(PoolEnv):
    def __init__(self, dev: LabDevice, labels: dict):
        super().__init__(dev)
        self.labels = labels
        self.controller = AdbShim(dev)
        self.frozen = None  # a frame the runner captured before the XML dump; the agent's next get_state returns it
        self.wh = None

    def get_state(self, wait_to_stabilize: bool = False):
        if self.frozen is not None:
            st, self.frozen = self.frozen, None
            return st
        return super().get_state(wait_to_stabilize)

    def execute_action(self, action) -> None:
        t = action.action_type
        if t == "scroll":  # android_world: swipe from the screen centre to the edge
            w, h = self.wh or self.dev.size()
            cx, cy = w // 2, h // 2
            end = {"down": (cx, 0), "up": (cx, h), "right": (0, cy), "left": (w, cy)}.get(action.direction)
            if end:
                self.dev.sh(f"input swipe {cx} {cy} {end[0]} {end[1]}")
            return
        if t == "open_app":
            lab = resolve_lab_label(action.app_name, self.labels)
            self.last_open_app = (action.app_name, lab)
            if lab is None:
                raise ValueError(f"no installed app named {action.app_name!r}")
            self.dev.launch(self.labels[lab])
            return
        super().execute_action(action)
