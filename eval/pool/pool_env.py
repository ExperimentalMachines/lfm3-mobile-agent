"""An adb-only stand-in for android_world's AsyncEnv, enough for eval/androidworld/lfm_agent.LFMScreenAgent.

Action semantics copy android_world/env/actuation.py + adb_utils.py (the harness Main is benchmarked with):
click = `input tap`; long_press = 1,000 ms swipe in place; double_tap = two taps; input_text = word by word (`input
text`, AndroidWorld's escaping, spaces as %s) then ENTER; scroll = swipe from the screen centre to an edge;
navigate_back / navigate_home / keyboard_enter = key events; wait = 1 s; answer = stored in interaction_cache.
open_app differs on purpose: names resolve against the device's launcher labels (as the phone app does), because
android_world's name table only knows its own apps.
"""
import io
import os
import re
import time
import unicodedata
from dataclasses import dataclass

import numpy as np
from PIL import Image

from simapps_cfg import SIM_LABELS, emu_url  # noqa: E402
import device  # noqa: E402  (device.EXTRA_APPS: the app-coverage task's app, per episode)
from device import AGENT_LABELS as LABELS, Dev  # stock apps + per-task apps2 apps

_ESC = ["\\", ";", "|", "`", "\r", " ", "'", '"', "&", "<", ">", "(", ")", "#", "$"]
TYPE_REPLACE = os.environ.get("POOL_TYPE_REPLACE") == "1"  # input_text replaces the focused field's text (default: insert)


def _adb_text(word: str) -> str:
    """ASCII-normalize FIRST, keep printable non-space characters, THEN escape for the device shell. (android_world
    escapes before normalizing, so e.g. a full-width semicolon would survive as a bare ';'; for plain ASCII text the
    result is identical to android_world's.)"""
    word = unicodedata.normalize("NFKD", word).encode("ascii", "ignore").decode("ascii")
    word = "".join(c for c in word if c.isprintable() and not c.isspace())
    for ch in _ESC:
        word = word.replace(ch, "\\" + ch)
    return word


def resolve_label(name: str):
    """Model's app name -> launcher label (exact, case-insensitive, then token containment)."""
    if not name:
        return None
    n = name.strip().lower()
    def _norm(x):  # letters and digits only: "TeXeTe Scribe" == "texetescribe"; BOM and punctuation ignored
        return "".join(ch for ch in x.lower() if ch.isalnum())
    for lab in device.EXTRA_APPS:
        a, b = _norm(lab), _norm(n.replace(" app", ""))
        if a == b or (len(b) >= 4 and (b in a or a in b)) or (set(n.split()) - {"app", "the"} and set(n.split()) - {"app", "the"} <= set(lab.lower().split())):
            return lab
    for lab in list(LABELS) + list(SIM_LABELS):
        if lab.lower() == n:
            return lab
    alias = {"loop habit tracker": "Habits", "loop": "Habits", "notally": "NotallyX", "notally x": "NotallyX",
             "opencalc": "Calculator", "calculator": "Calculator", "google chrome": "Chrome", "dialer": "Phone",
             "phone": "Phone", "open scale": "openScale", "google calendar": "Calendar"}
    if n in alias:
        return alias[n]
    toks = set(n.replace("-", " ").split()) - {"app", "the", "google"}
    for lab in LABELS:
        if toks and toks <= set(lab.lower().split()):
            return lab
    return None


@dataclass
class State:
    pixels: np.ndarray


class PoolEnv:
    def __init__(self, dev: Dev):
        self.dev = dev
        self.controller = None
        self._answer = ""
        self.last_open_app = None

    # interface used by LFMScreenAgent / base_agent ----------------------------------------------------------
    def reset(self, go_home: bool = False):
        self._answer = ""
        if go_home:
            self.dev.home()

    def hide_automation_ui(self):
        pass

    @property
    def interaction_cache(self) -> str:
        return self._answer

    def screenshot(self) -> np.ndarray:
        last = None
        for _ in range(3):  # the emulator can stall for a while under load (seen 2026-11-28)
            try:
                png = self.dev.adb_bytes("exec-out", "screencap", "-p", timeout=30)
                return np.asarray(Image.open(io.BytesIO(png)).convert("RGB"))
            except Exception as e:
                last = e
                time.sleep(3)
        raise last

    def screen_size(self):
        """Device screen size in pixels (override size if set; device profiles change it per attempt, so not cached);
        was hardcoded 1080x2400 until 2026-11-29."""
        try:
            out = self.dev.sh("wm size") or ""
        except Exception:
            out = ""
        m = re.findall(r"(\d+)x(\d+)", out if isinstance(out, str) else out.decode())
        return (int(m[-1][0]), int(m[-1][1])) if m else tuple(self.screenshot().shape[1::-1])

    def get_state(self, wait_to_stabilize: bool = False) -> State:
        a = self.screenshot()
        if wait_to_stabilize:  # wait until two frames 0.5 s apart agree (at most ~4 s)
            for _ in range(8):
                time.sleep(0.5)
                b = self.screenshot()
                if a.shape == b.shape and float(np.abs(a[::8, ::8].astype(np.int16) - b[::8, ::8]).mean()) < 0.5:
                    return State(b)
                a = b
        return State(a)

    def execute_action(self, action) -> None:
        t, d = action.action_type, self.dev
        if t == "click":
            d.sh(f"input tap {int(action.x)} {int(action.y)}")
        elif t == "double_tap":
            d.sh(f"input tap {int(action.x)} {int(action.y)}")
            d.sh(f"input tap {int(action.x)} {int(action.y)}")
        elif t == "long_press":
            d.sh(f"input swipe {int(action.x)} {int(action.y)} {int(action.x)} {int(action.y)} 1000")
        elif t == "input_text":
            text = action.text or ""
            if action.x is not None and action.y is not None:
                d.sh(f"input tap {int(action.x)} {int(action.y)}")
                time.sleep(1.0)
            if TYPE_REPLACE and text:
                # 2026-12-02 failure map: 15 of 16 typing steps into a prefilled field merged the new text into the old
                # one ("0.0" + "64.4" -> "0.064.4"). Replace semantics like android_world's clear_text, but without its
                # DEL key (DEL in an EMPTY field removes chips/list rows in some apps): select all, then typing replaces
                # the selection; an empty field just receives the text (tested on emulator-5570, 2026-12-02).
                d.sh("input keycombination 113 29")
            lines = text.split("\n")
            for i, line in enumerate(lines):
                words = line.split(" ")
                for j, w in enumerate(words):
                    if w:
                        d.sh("input text " + _adb_text(w))
                    if j < len(words) - 1:
                        d.sh("input text %s")
                if i < len(lines) - 1:
                    d.sh("input keyevent KEYCODE_ENTER")
            d.sh("input keyevent KEYCODE_ENTER")
        elif t == "keyboard_enter":
            d.sh("input keyevent KEYCODE_ENTER")
        elif t == "navigate_home":
            d.sh("input keyevent KEYCODE_HOME")
        elif t == "navigate_back":
            d.sh("input keyevent KEYCODE_BACK")
        elif t == "scroll":
            w, h = self.screen_size()
            cx, cy = w // 2, h // 2
            end = {"down": (cx, 0), "up": (cx, h), "right": (0, cy), "left": (w, cy)}.get(action.direction)
            if end:
                d.sh(f"input swipe {cx} {cy} {end[0]} {end[1]}")
        elif t == "open_app":
            lab = resolve_label(action.app_name)
            self.last_open_app = (action.app_name, lab)
            if lab is None:
                raise ValueError(f"no installed app named {action.app_name!r}")
            if lab in SIM_LABELS:  # a simulated app: open it in Chrome like an installed web app (simapps_cfg.py)
                d.sh(f"am start -a android.intent.action.VIEW -d '{emu_url(SIM_LABELS[lab])}' com.android.chrome")
            elif lab in device.EXTRA_APPS:
                d.launch(device.EXTRA_APPS[lab])
            else:
                d.launch(LABELS[lab])
        elif t == "wait":
            time.sleep(1.0)
        elif t == "answer":
            self._answer = action.text or ""
        else:
            raise ValueError(f"unsupported action {t}")
