"""Build the round-15 pool base state on a booted emulator and save the `pool_base` snapshot.

Same steps that were done by hand on the Mac pool emulator (2026-11-28): Chrome without first-run screens, the five
F-Droid apps installed, every app opened once and its first-run screens dismissed (Loop intro, Contacts sign-in,
Chrome notification prompt, openScale's first user "Alex", 175 cm), pointer overlay off, all apps stopped, home screen.
Usage: python eval/pool/setup_pool_avd.py --serial emulator-5570 --apks data/pool_apks
"""
import argparse
import glob
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from device import LABELS, Dev  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--serial", default="emulator-5570")
ap.add_argument("--apks", default="data/pool_apks")
ap.add_argument("--no_save", action="store_true")
a = ap.parse_args()
d = Dev(a.serial)

NODE = re.compile(r'<node [^>]*?text="([^"]*)"[^>]*?content-desc="([^"]*)"[^>]*?bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"')


def nodes():
    d.sh("uiautomator dump /sdcard/ui.xml")
    x = d.sh("cat /sdcard/ui.xml")
    return [(t or c, (int(a1) + int(c1)) // 2, (int(b1) + int(d1)) // 2) for t, c, a1, b1, c1, d1 in NODE.findall(x) if t or c]


def tap_text(*labels, exact=True):
    for txt, x, y in nodes():
        for lab in labels:
            if (txt == lab) if exact else (lab.lower() in txt.lower()):
                d.sh(f"input tap {x} {y}")
                print(f"  tapped {txt!r}", flush=True)
                time.sleep(1.5)
                return True
    return False


def dismiss(rounds=4):
    for _ in range(rounds):
        if not tap_text("Got it", "SKIP", "Skip", "No thanks", "No, thanks", "Use without an account",
                        "Accept & continue", "Close app", "Continue without"):
            return


print("chrome flags", flush=True)
d.su("echo '_ --disable-fre --no-default-browser-check --no-first-run' > /data/local/tmp/chrome-command-line; "
     "chmod 644 /data/local/tmp/chrome-command-line")
d.sh("am set-debug-app --persistent com.android.chrome")
d.put_setting("system", "pointer_location", 0)
d.put_setting("system", "show_touches", 0)
for apk in sorted(glob.glob(os.path.join(a.apks, "*.apk"))):
    print("install", os.path.basename(apk), d.adb("install", "-r", "-g", apk, timeout=300).strip().splitlines()[-1:], flush=True)

for label, pkg in LABELS.items():
    if label in ("Calendar", "Camera", "Drive", "Gmail", "Google", "Maps", "Messages", "Photos", "YouTube", "YT Music"):
        continue  # installed distractors; no task opens them
    print("first run:", label, flush=True)
    d.launch(pkg)
    time.sleep(4)
    dismiss()
    if pkg == "com.health.openscale" and tap_text("Add User"):
        time.sleep(2)
        d.sh("input tap 540 700"); time.sleep(0.7); d.sh("input text Alex")
        d.sh("input tap 540 900"); time.sleep(0.7); d.sh("input text 175")
        d.sh("input keyevent KEYCODE_BACK"); time.sleep(1)
        d.sh("input tap 1006 212"); time.sleep(2)
        print("  openScale user:", d.sql("/data/data/com.health.openscale/databases/openScale.db", "select id,name from User"))
    d.force_stop(pkg)

d.home()
time.sleep(2)
print("users:", d.sql("/data/data/com.health.openscale/databases/openScale.db", "select id,name from User"))
if not a.no_save:
    print(d.adb("emu", "avd", "snapshot", "save", "pool_base", timeout=300).strip())
    print(d.adb("emu", "avd", "snapshot", "list").strip())
