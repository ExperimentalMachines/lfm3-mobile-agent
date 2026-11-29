"""Drive a simulated app (simapps/) through its REAL UI on a pool emulator, the way the agent acts: Chrome DevTools only
LOCATES elements (and reads errors); every change is an adb `input tap` / `input text` / `input swipe` / key event, as in
pool_env.py (input_text = words + %s + ENTER, scroll = swipe). Used by eval/pool/validate_sim_ui.py (live validation of
the scripted positives) and as the base for scripted UI demonstrations.

The DevTools socket is forwarded per emulator (`adb -s <serial> forward tcp:<port> localabstract:chrome_devtools_remote`)
and removed again by close(); the shared adb server is never restarted. Stdlib only (a minimal WebSocket client).
Also: HostPage drives a headless desktop Chrome on this machine at a phone viewport (screenshots of every screen).
"""
import base64
import json
import os
import re
import socket
import struct
import subprocess
import time
import urllib.request

from pool_env import _adb_text


# ---------------------------------------------------------------- minimal WebSocket + CDP
class WS:
    def __init__(self, url, timeout=30):
        m = re.match(r"ws://([^:/]+):(\d+)(/.*)", url)
        host, port, path = m.group(1), int(m.group(2)), m.group(3)
        self.s = socket.create_connection((host, port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.s.recv(4096)
            if not chunk:
                raise ConnectionError("websocket handshake failed")
            buf += chunk
        if b" 101 " not in buf.split(b"\r\n")[0]:
            raise ConnectionError(buf[:200])
        self.rest = buf.split(b"\r\n\r\n", 1)[1]

    def _read(self, n):
        while len(self.rest) < n:
            chunk = self.s.recv(1 << 20)
            if not chunk:
                raise ConnectionError("websocket closed")
            self.rest += chunk
        out, self.rest = self.rest[:n], self.rest[n:]
        return out

    def send(self, text):
        data = text.encode()
        mask = os.urandom(4)
        n = len(data)
        head = bytes([0x81]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack(">H", n) if n < 65536
                                else bytes([0x80 | 127]) + struct.pack(">Q", n))
        self.s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def recv(self):
        msg = b""
        while True:
            b0, b1 = self._read(2)
            n = b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            payload = self._read(n)
            op = b0 & 0x0F
            if op == 0x9:  # ping -> pong
                continue
            if op == 0x8:
                raise ConnectionError("websocket closed by peer")
            msg += payload
            if b0 & 0x80:
                return msg.decode("utf-8", "replace")

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass


class CDP:
    def __init__(self, ws_url):
        self.ws = WS(ws_url)
        self.n = 0
        self.events = []

    def call(self, method, **params):
        self.n += 1
        mid = self.n
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get("id") == mid:
                if "error" in m:
                    raise RuntimeError(f"{method}: {m['error']}")
                return m.get("result", {})
            self.events.append(m)
            del self.events[:-200]

    def js(self, expr):
        r = self.call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in r:
            raise RuntimeError(f"JS error: {r['exceptionDetails'].get('exception', {}).get('description', r['exceptionDetails'])}"[:600])
        return r.get("result", {}).get("value")

    def close(self):
        self.ws.close()


# JS helpers injected into the page: find visible, top-most elements by selector and/or text
FIND_JS = r"""
window.__ui = window.__ui || {
  norm: (s) => (s || '').replace(/\s+/g, ' ').trim().toLowerCase(),
  label: (e) => (e.innerText || '') + ' ' + (e.getAttribute('aria-label') || '') + ' ' + (e.value || '') + ' ' + (e.placeholder || ''),
  scroller(e) { for (let p = e.parentElement; p; p = p.parentElement) { const cs = getComputedStyle(p);
      if ((cs.overflowY === 'auto' || cs.overflowY === 'scroll') && p.scrollHeight > p.clientHeight + 2) return p; } return null; },
  find(sel, text, exact, nth) {
    let els = Array.from(document.querySelectorAll(sel || 'button,a,[data-act],input,textarea,[role=button],[role=switch],[role=checkbox],[role=radio]'));
    const vis = (e) => { const r = e.getBoundingClientRect(); const cs = getComputedStyle(e);
      return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none' && !e.closest('[hidden]'); };
    els = els.filter(vis);
    if (text) { const t = this.norm(text);
      els = els.filter((e) => { const s = this.norm(this.label(e)); return exact ? (this.norm(e.innerText) === t || this.norm(e.getAttribute('aria-label')) === t) : s.includes(t); });
      els = els.filter((e) => !els.some((o) => o !== e && e.contains(o))); }
    const e = els[nth || 0];
    if (!e) return { found: false, count: els.length };
    const r = e.getBoundingClientRect();
    const sc = this.scroller(e);
    const band = sc ? sc.getBoundingClientRect() : { top: 0, bottom: innerHeight };
    const cy = r.top + Math.min(r.height, 60) / 2, cx = r.left + r.width / 2;
    const top = document.elementFromPoint(cx, cy);
    return { found: true, count: els.length, x: cx, y: cy, w: r.width, h: r.height, top: r.top, bottom: r.bottom,
      band: [Math.max(0, band.top), Math.min(innerHeight, band.bottom)], scroll: !!sc,
      onTop: !!top && (top === e || e.contains(top) || top.contains(e)), disabled: !!e.disabled,
      text: (e.innerText || e.getAttribute('aria-label') || '').slice(0, 80), iw: innerWidth, ih: innerHeight, dpr: devicePixelRatio };
  },
};
"""


class Miss(RuntimeError):
    pass


class EmuUI:
    """One app page in the emulator's Chrome. Coordinates: CSS px * devicePixelRatio + the web content's top edge."""

    def __init__(self, dev, port, fwd_port=None, log=None):
        self.d, self.port = dev, port
        self.fwd = fwd_port or (dev.port + 4000)
        self.cdp = None
        self.top_px = None
        self.log = log or (lambda *a: None)
        self.actions = 0

    # ---- setup
    def _pages(self):
        return [p for p in json.loads(urllib.request.urlopen(f"http://127.0.0.1:{self.fwd}/json", timeout=5).read())
                if p.get("type") == "page"]

    def _probe(self, pg):
        """A CDP session on a tab that has really loaded (evaluates within 5 s), else None."""
        try:
            c = CDP(pg["webSocketDebuggerUrl"])
            c.ws.s.settimeout(5)
            ok = c.js("document.readyState === 'complete' && !!document.querySelector('#app') && document.visibilityState === 'visible'")
            if ok:
                c.ws.s.settimeout(60)
                return c
            c.close()
        except (OSError, RuntimeError, ValueError):
            pass
        return None

    def open(self, url, path_prefix=None):
        """Open the app like pool_env's open_app (a VIEW intent to Chrome) and attach to the tab it opened; older tabs of
        the same app are closed afterwards (closing the active tab BEFORE the intent left Chrome 109 with a dead tab)."""
        self.d.adb("forward", f"tcp:{self.fwd}", "localabstract:chrome_devtools_remote")
        want = path_prefix or url
        try:
            before = {p["id"] for p in self._pages()}
        except (OSError, ValueError):
            before = set()
        self.d.sh(f"am start -a android.intent.action.VIEW -d '{url}' com.android.chrome")
        t0 = time.time()
        cdp = None
        while time.time() - t0 < 40 and cdp is None:
            time.sleep(1)
            try:
                pages = [p for p in self._pages() if p.get("url", "").startswith(want)]
            except (OSError, ValueError):
                continue
            new = [p for p in pages if p["id"] not in before]
            for pg in (new or (pages if time.time() - t0 > 8 else [])):
                cdp = self._probe(pg)
                if cdp:
                    chosen = pg["id"]
                    break
        if cdp is None:
            raise RuntimeError(f"no loaded Chrome page for {want}")
        if self.cdp:
            self.cdp.close()
        self.cdp = cdp
        self.cdp.call("Runtime.enable")
        try:
            for pg in self._pages():
                if pg["id"] != chosen and pg.get("url", "").startswith(want):
                    urllib.request.urlopen(f"http://127.0.0.1:{self.fwd}/json/close/{pg['id']}", timeout=5).read()
        except (OSError, ValueError):
            pass
        time.sleep(1.0)
        self._calibrate()

    def _calibrate(self):
        """Top edge of the web content in device px, from the view hierarchy (Chrome's toolbar does not hide: the apps
        scroll an inner element, never the document)."""
        xml = self.d.sh("uiautomator dump /sdcard/__ui.xml >/dev/null 2>&1; cat /sdcard/__ui.xml", timeout=60)
        m = re.search(r'class="android\.webkit\.WebView"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', xml)
        if not m:
            m = re.search(r'resource-id="com\.android\.chrome:id/compositor_view_holder"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', xml)
        if not m:
            raise RuntimeError("could not find Chrome's web content bounds")
        self.top_px = int(m.group(2))
        self.bottom_px = int(m.group(4))

    def close(self):
        if self.cdp:
            self.cdp.close()
        self.d.adb("forward", "--remove", f"tcp:{self.fwd}")

    # ---- reading
    def js(self, expr):
        return self.cdp.js(expr)

    def wait_js(self, expr, timeout=10):
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                if self.cdp.js(expr):
                    return True
            except RuntimeError:
                pass
            time.sleep(0.25)
        raise Miss(f"timed out waiting for {expr}")

    def find(self, sel=None, text=None, exact=False, nth=0):
        self.cdp.js(FIND_JS)
        return self.cdp.js(f"__ui.find({json.dumps(sel)}, {json.dumps(text)}, {json.dumps(exact)}, {int(nth)})")

    def exists(self, sel=None, text=None, exact=False):
        return self.find(sel, text, exact)["found"]

    def wait(self, sel=None, text=None, exact=False, timeout=8):
        t0 = time.time()
        while time.time() - t0 < timeout:
            r = self.find(sel, text, exact)
            if r["found"]:
                return r
            time.sleep(0.3)
        raise Miss(f"not found: sel={sel} text={text}")

    # ---- acting (adb only)
    def _dev(self, r):
        return int(r["x"] * r["dpr"]), int(self.top_px + r["y"] * r["dpr"])

    def reveal(self, sel=None, text=None, exact=False, nth=0, tries=20):
        """Scroll (adb swipes inside the element's scroll area) until the element is fully inside it and on top."""
        covered = 0
        for _ in range(tries):
            r = self.find(sel, text, exact, nth)
            t0 = time.time()
            while not r["found"] and time.time() - t0 < 6:  # a navigation / re-render may be in flight
                time.sleep(0.4)
                r = self.find(sel, text, exact, nth)
            if not r["found"]:
                raise Miss(f"not found: sel={sel} text={text}")
            lo, hi = r["band"]
            inside = r["top"] >= lo - 1 and r["y"] <= hi - 4 and min(r["bottom"], r["top"] + 60) <= hi + 1
            if inside and r["onTop"]:
                return r
            if inside and covered < 4:  # e.g. a toast over it: wait for it to go
                covered += 1
                time.sleep(0.8)
                continue
            if not r["scroll"]:
                if r["onTop"]:
                    return r
                raise Miss(f"covered and not scrollable: sel={sel} text={text}")
            mid = (lo + hi) / 2
            span = (hi - lo) * 0.55
            delta = max(-span, min(span, r["y"] - mid)) if (r["top"] < lo or r["y"] > hi - 4 or min(r["bottom"], r["top"] + 60) > hi) else span * 0.3
            y1, y2 = mid + delta / 2, mid - delta / 2
            x = r["iw"] / 2
            dp = r["dpr"]
            self.d.sh(f"input swipe {int(x * dp)} {int(self.top_px + y1 * dp)} {int(x * dp)} {int(self.top_px + y2 * dp)} 700")
            self.actions += 1
            self.settle_scroll(sel, text, exact, nth)
        raise Miss(f"could not scroll to sel={sel} text={text}")

    def settle_scroll(self, sel, text, exact, nth, timeout=4.0):
        """Wait until a fling has stopped (a tap during a fling only stops the scroll on Android)."""
        last, t0 = None, time.time()
        while time.time() - t0 < timeout:
            time.sleep(0.3)
            r = self.find(sel, text, exact, nth)
            y = r.get("y") if r["found"] else None
            if y is not None and last is not None and abs(y - last) < 0.5:
                return
            last = y

    def tap(self, sel=None, text=None, exact=False, nth=0, settle=0.7):
        r = self.reveal(sel, text, exact, nth)
        if r["disabled"]:
            raise Miss(f"disabled: sel={sel} text={text}")
        x, y = self._dev(r)
        self.log(f"tap {text or sel} @{x},{y}")
        self.d.sh(f"input tap {x} {y}")
        self.actions += 1
        time.sleep(settle)
        return r

    def long_press(self, sel=None, text=None, exact=False, nth=0, settle=0.8):
        r = self.reveal(sel, text, exact, nth)
        x, y = self._dev(r)
        self.log(f"long-press {text or sel}")
        self.d.sh(f"input swipe {x} {y} {x} {y} 1000")
        self.actions += 1
        time.sleep(settle)

    def type(self, text, enter=True, settle=0.6):
        """pool_env input_text without the tap: word by word, %s between words, then ENTER."""
        words = text.split(" ")
        for j, w in enumerate(words):
            if w:
                self.d.sh("input text " + _adb_text(w))
            if j < len(words) - 1:
                self.d.sh("input text %s")
        if enter:
            self.d.sh("input keyevent KEYCODE_ENTER")
        self.actions += 1
        time.sleep(settle)

    def fill(self, sel=None, text=None, value="", enter=True, clear_sel=None):
        """Tap a field (optionally its clear button first), type the value, ENTER."""
        if clear_sel:
            self.tap(clear_sel)
        self.tap(sel, text)
        self.type(value, enter=enter)

    def scroll(self, direction="down"):
        """The agent's scroll: swipe from the screen centre to an edge."""
        w, h = 1080, self.bottom_px
        cx, cy = w // 2, (self.top_px + h) // 2
        end = {"down": (cx, self.top_px + 5), "up": (cx, h - 5)}[direction]
        self.d.sh(f"input swipe {cx} {cy} {end[0]} {end[1]}")
        self.actions += 1
        last, t0 = None, time.time()
        while time.time() - t0 < 4:  # until the fling stops
            time.sleep(0.3)
            y = self.cdp.js("document.querySelector('#scroll') ? document.querySelector('#scroll').scrollTop : scrollY")
            if last is not None and abs(y - last) < 0.5:
                break
            last = y

    def back(self):
        self.d.sh("input keyevent KEYCODE_BACK")
        self.actions += 1
        time.sleep(0.7)

    def hide_keyboard(self):
        if "mInputShown=true" in self.d.sh("dumpsys input_method | grep mInputShown"):
            self.back()

    def screenshot(self, path):
        with open(path, "wb") as f:
            f.write(self.d.adb_bytes("exec-out", "screencap", "-p"))


# ---------------------------------------------------------------- headless desktop Chrome at a phone viewport
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


class HostPage:
    """Headless Chrome on this machine with a 360x800 CSS viewport at DPR 1.6 (= a 576x1280 screenshot, the model's
    input size), touch emulation on. Used to check every screen renders and to screenshot it."""

    def __init__(self, port=9341, width=360, height=800, dpr=1.6):
        import tempfile
        self.tmp = tempfile.mkdtemp(prefix="simui-chrome-")
        self.proc = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={port}", f"--user-data-dir={self.tmp}",
                                      "--no-first-run", "--no-default-browser-check", "--hide-scrollbars", "about:blank"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        t0 = time.time()
        while True:
            try:
                pages = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=2).read())
                pg = [p for p in pages if p.get("type") == "page"]
                if pg:
                    break
            except OSError:
                pass
            if time.time() - t0 > 20:
                raise RuntimeError("headless Chrome did not start")
            time.sleep(0.3)
        self.cdp = CDP(pg[0]["webSocketDebuggerUrl"])
        self.cdp.call("Runtime.enable")
        self.cdp.call("Page.enable")
        self.cdp.call("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=dpr, mobile=True)
        self.cdp.call("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=1)

    def goto(self, url, wait_expr="document.readyState === 'complete'", settle=0.6):
        self.cdp.call("Page.navigate", url=url)
        t0 = time.time()
        while time.time() - t0 < 15:
            try:
                if self.cdp.js(wait_expr):
                    break
            except RuntimeError:
                pass
            time.sleep(0.2)
        time.sleep(settle)

    def js(self, expr):
        return self.cdp.js(expr)

    def shot(self, path):
        data = self.cdp.call("Page.captureScreenshot", format="png")["data"]
        with open(path, "wb") as f:
            f.write(base64.b64decode(data))

    def overflow(self):
        """Elements wider than the viewport (horizontal overflow) on the current screen."""
        return self.cdp.js("""(() => { const w = innerWidth; const bad = [];
          document.querySelectorAll('body *').forEach((e) => { const r = e.getBoundingClientRect();
            if (r.width > 0 && (r.right > w + 1 || r.left < -1) && getComputedStyle(e).position !== 'fixed' && !e.closest('.sheet,.dialog'))
              bad.push((e.className || e.tagName) + ' ' + Math.round(r.left) + '..' + Math.round(r.right)); });
          return bad.slice(0, 8).concat(document.scrollingElement.scrollWidth > w ? ['document ' + document.scrollingElement.scrollWidth] : []); })()""")

    def close(self):
        try:
            self.cdp.close()
        finally:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
