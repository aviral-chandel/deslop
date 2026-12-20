#!/usr/bin/env python3
"""Screenshots and page checks through a headless Chrome, Chromium or Edge.

  screens.py URL --out DIR [--name NAME] [--widths 390,768,1440] [--full]
             [--scroll 0.25,0.5,0.75] [--checks]

Why not `chrome --window-size=390,844 --screenshot`: on macOS headless Chrome will not make a
window narrower than 500 px, so that gives a wrong phone shot. This sets the page size through
the DevTools protocol instead, so 390 really is 390 px wide.

For each width it writes NAME-<width>.png (the first screen). --full adds NAME-<width>-full.png
(the whole page, taken after scrolling down it once so that what arrives on scrolling has
arrived; an effect tied to the scroll position shows its starting state); --scroll adds NAME-<width>-s1.png, -s2.png, ... (viewport shots after scrolling
to each fraction of the page height). Heights: 390 -> 844, 768 -> 1024, anything else 900; widths
under 600 are emulated as a phone. NAME defaults to "page".

--checks loads each width three ways (normal, prefers-reduced-motion: reduce, scripts off) and
writes NAME-checks.json: per mode and width, overflow_px (scrollWidth minus the requested width),
hidden_text (count and up to 5 examples of text that takes room in the layout but has an
effective opacity under 0.05 or visibility hidden) and the console errors. Text closed on
purpose is not counted: inside [hidden], [inert], aria-hidden, a closed <details> or <dialog>,
a status or live region (role=status or alert, aria-live), or a closed menu (an element named
by the aria-controls of an aria-expanded="false" control, role=dialog or menu, aria-modal, or
a position: fixed element that is hidden). It exits 1 when any
width overflows, when the reduced-motion or scripts-off load hides text, or when the console
shows an error; otherwise 0. Exit 2: no Chrome, Chromium or Edge found (set CHROME to a path to
choose one). The only thing loaded is URL. A fresh profile in a temp folder is used and removed,
and Chrome is always closed. Python 3.9+, standard library only.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlsplit

DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # loopback calls never go to a proxy
SETTLE = 1.5  # seconds to wait after the load event, for fonts and entrance animations
HEIGHTS = {390: 844, 768: 1024}
MODES = ("normal", "reduced", "nojs")

HIDDEN_JS = """(function () { var n = 0, ex = [];
 var closed = '[aria-hidden=true],.sr-only,.visually-hidden,[hidden],[inert],[role=status],[role=alert],' +
  '[aria-live]:not([aria-live=off]),details:not([open]),dialog:not([open])';
 function menu(e) { for (var p = e; p && p !== document.body; p = p.parentElement) {
   if (p.id && document.querySelector('[aria-expanded=false][aria-controls~="' + CSS.escape(p.id) + '"]')) { return true; }
   if (p.matches('[role=dialog],[role=menu],[aria-modal=true]') || getComputedStyle(p).position === 'fixed') { return true; } }
  return false; }
 document.querySelectorAll('body *').forEach(function (e) {
  var t = Array.prototype.some.call(e.childNodes, function (c) { return c.nodeType === 3 && c.textContent.trim().length > 2; });
  if (!t) { return; }
  if (e.closest(closed)) { return; }
  var s = getComputedStyle(e);
  if (s.display === 'none' || !(e.offsetWidth || e.offsetHeight || e.getClientRects().length)) { return; }
  var o = 1, p = e;
  while (p && p !== document.documentElement) {
   var ps = getComputedStyle(p); o *= parseFloat(ps.opacity);
   if (ps.visibility === 'hidden') { o = 0; } p = p.parentElement; }
  if (o < 0.05 && !menu(e)) { n++; if (ex.length < 5) { ex.push(e.tagName.toLowerCase() + ': ' + e.textContent.trim().slice(0, 40)); } }
 }); return { count: n, examples: ex }; })()"""


def find_chrome() -> Optional[str]:
    """The path of a Chrome, Chromium or Edge on this computer, or None. CHROME overrides."""
    given = os.environ.get("CHROME")
    if given:
        return given if Path(given).is_file() else None
    places: List[str] = []
    if sys.platform == "darwin":
        places = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                  "/Applications/Chromium.app/Contents/MacOS/Chromium",
                  "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
    elif sys.platform == "win32":
        for root in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            base = os.environ.get(root)
            if base:
                places.append(str(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"))
                places.append(str(Path(base) / "Chromium" / "Application" / "chrome.exe"))
                places.append(str(Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"))
    else:
        places = ["/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser",
                  "/usr/bin/microsoft-edge", "/snap/bin/chromium", "/opt/google/chrome/chrome"]
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome",
                 "microsoft-edge", "microsoft-edge-stable", "msedge"):
        places.append(shutil.which(name) or "")
    return next((p for p in places if p and Path(p).is_file()), None)


class _Socket:
    """Just enough of a WebSocket client for DevTools: text messages, one at a time."""

    def __init__(self, url: str):
        u = urlsplit(url)
        self.sock = socket.create_connection((u.hostname, u.port), timeout=60)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        self.sock.sendall(("GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n"
                           % (u.path, u.hostname, u.port, key)).encode("ascii"))
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise OSError("no WebSocket")
            buf += chunk
        head, self.rest = buf.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n")[0]:
            raise OSError("no WebSocket: %r" % head[:80])

    def _read(self, n: int) -> bytes:
        while len(self.rest) < n:
            chunk = self.sock.recv(1 << 20)
            if not chunk:
                raise EOFError("the browser went away")
            self.rest += chunk
        out, self.rest = self.rest[:n], self.rest[n:]
        return out

    def send(self, text: str) -> None:
        data = text.encode("utf-8")
        n = len(data)
        head = bytes([0x81, 0x80 | n]) if n < 126 else (
            bytes([0x81, 0x80 | 126]) + struct.pack(">H", n) if n < 65536
            else bytes([0x81, 0x80 | 127]) + struct.pack(">Q", n))
        mask = os.urandom(4)
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def recv(self) -> str:
        parts = []
        while True:
            first, second = self._read(2)
            n = second & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            data = self._read(n)
            if first & 0x0F in (8, 9, 10):  # close, ping, pong
                continue
            parts.append(data)
            if first & 0x80:
                return b"".join(parts).decode("utf-8")


class Tab:
    def __init__(self, browser: "Browser", target: dict):
        self.browser = browser
        self.id = target["id"]
        self.ws = _Socket(target["webSocketDebuggerUrl"])
        self.n = 0
        self.closed = False
        self.errors: List[str] = []
        for domain in ("Page", "Runtime", "Log"):
            self.call(domain + ".enable")

    def call(self, method: str, **params):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            self._note(msg)
            if msg.get("id") == self.n:
                if "error" in msg:
                    raise RuntimeError("%s: %s" % (method, msg["error"]))
                return msg.get("result", {})

    def _note(self, msg: dict) -> None:
        p = msg.get("params", {})
        if msg.get("method") == "Runtime.exceptionThrown":
            d = p["exceptionDetails"]
            self.errors.append(d.get("exception", {}).get("description") or d.get("text"))
        elif msg.get("method") == "Runtime.consoleAPICalled" and p.get("type") == "error":
            self.errors.append(" ".join(str(a.get("value", a.get("description"))) for a in p["args"]))
        elif msg.get("method") == "Log.entryAdded" and p["entry"]["level"] == "error":
            url = p["entry"].get("url", "")
            if "favicon" in url:  # a missing tab icon is not a page error
                return
            self.errors.append("%s %s" % (p["entry"]["text"], url))

    def js(self, code: str):
        r = self.call("Runtime.evaluate", expression=code, awaitPromise=True, returnByValue=True)
        if r.get("exceptionDetails"):
            d = r["exceptionDetails"]
            raise RuntimeError("%s in %s" % (d.get("exception", {}).get("description", d.get("text")), code[:120]))
        return r["result"].get("value")

    def size(self, width: int, height: int, mobile: bool) -> None:
        self.call("Emulation.setDeviceMetricsOverride", width=width, height=height,
                  deviceScaleFactor=1, mobile=mobile)

    def load(self, url: str, timeout: float = 30.0) -> None:
        """Go to url, wait for the load event, then SETTLE seconds more."""
        r = self.call("Page.navigate", url=url)
        if r.get("errorText"):
            raise OSError("could not load %s: %s" % (url, r["errorText"]))
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self.js("location.href !== 'about:blank' && document.readyState === 'complete'"):
                break
            time.sleep(0.05)
        time.sleep(SETTLE)

    def shot(self, path: Path, full: bool = False) -> None:
        params = {"format": "png"}
        if full:
            w, h = self.js("[innerWidth, Math.max(innerHeight, document.documentElement.scrollHeight)]")
            params.update(captureBeyondViewport=True, clip={"x": 0, "y": 0, "width": w, "height": h, "scale": 1})
        path.write_bytes(base64.b64decode(self.call("Page.captureScreenshot", **params)["data"]))

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            try:
                self.ws.sock.close()
                self.browser.ask("/json/close/" + self.id)
            except OSError:
                pass


class Browser:
    """One headless Chrome with a new, empty profile in a temp folder. Close it with close()."""

    def __init__(self, chrome: str):
        self.profile = Path(tempfile.mkdtemp(prefix="deslop-screens-"))
        self.proc = None
        try:
            args = [chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                    "--no-default-browser-check", "--disable-sync", "--disable-extensions",
                    "--disable-background-networking", "--remote-debugging-port=0",
                    "--user-data-dir=%s" % self.profile]
            if hasattr(os, "geteuid") and os.geteuid() == 0:
                args.append("--no-sandbox")  # a container running as root has no other way
            self.proc = subprocess.Popen(args + ["about:blank"], stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL)
            self.port = self._port()
        except BaseException:
            self.close()
            raise

    def _port(self) -> int:
        told = self.profile / "DevToolsActivePort"
        for _ in range(400):
            try:
                text = told.read_text(encoding="utf-8")
            except OSError:
                text = ""
            if "\n" in text:
                return int(text.splitlines()[0])
            if self.proc.poll() is not None:
                break
            time.sleep(0.05)
        raise OSError("Chrome did not start")

    def ask(self, path: str, method: str = "GET") -> str:
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), method=method)
        with DIRECT.open(req, timeout=20) as r:
            return r.read().decode("utf-8")

    def tab(self) -> Tab:
        return Tab(self, json.loads(self.ask("/json/new?about:blank", "PUT")))

    def close(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        for _ in range(30):  # Chrome may still be letting go of its files
            shutil.rmtree(str(self.profile), ignore_errors=True)
            if not self.profile.exists():
                break
            time.sleep(0.1)


def open_tab(browser: Browser, width: int, mode: str) -> Tab:
    tab = browser.tab()
    tab.size(width, HEIGHTS.get(width, 900), mobile=width < 600)
    if mode == "reduced":
        tab.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce"}])
    elif mode == "nojs":
        tab.call("Emulation.setScriptExecutionDisabled", value=True)
    return tab


def measure(tab: Tab, width: int) -> dict:
    # Not innerWidth: under mobile emulation a too-wide page stretches innerWidth to fit it.
    return {"overflow_px": tab.js("document.documentElement.scrollWidth") - width,
            "hidden_text": tab.js(HIDDEN_JS),
            "errors": tab.errors[:10]}


def scroll_through(tab: Tab) -> None:
    """Scroll down the page a screen at a time and back, so what waits to be scrolled into
    view (a list that arrives in order) has arrived before a whole-page shot or a count."""
    tab.js("window.scrollTo(0, 0)")
    y, step = 0, max(200, int(tab.js("window.innerHeight") * 0.8))
    for _ in range(200):  # a page of 160 screens is the most this walks
        if y >= tab.js("document.documentElement.scrollHeight - window.innerHeight"):
            break
        y += step
        tab.js("window.scrollTo(0, %d)" % y)
        time.sleep(0.12)
    time.sleep(0.8)
    tab.js("window.scrollTo(0, 0)")
    time.sleep(0.4)


def run(args: argparse.Namespace, chrome: str) -> int:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    widths, fracs = args.widths, args.scroll
    report: Dict[str, Dict[str, dict]] = {m: {} for m in MODES}
    browser = Browser(chrome)
    try:
        for w in widths:
            tab = open_tab(browser, w, "normal")
            try:
                tab.load(args.url)
                tab.shot(out / ("%s-%d.png" % (args.name, w)))
                if args.full or args.checks:
                    scroll_through(tab)
                if args.full:
                    tab.shot(out / ("%s-%d-full.png" % (args.name, w)), full=True)
                total = tab.js("document.documentElement.scrollHeight")
                for i, f in enumerate(fracs, 1):
                    tab.js("window.scrollTo(0, %d)" % int(total * f))
                    time.sleep(0.6)
                    tab.shot(out / ("%s-%d-s%d.png" % (args.name, w, i)))
                if args.checks:
                    tab.js("window.scrollTo(0, 0)")
                    report["normal"][str(w)] = measure(tab, w)
            finally:
                tab.close()
            if args.checks:
                for mode in ("reduced", "nojs"):
                    tab = open_tab(browser, w, mode)
                    try:
                        tab.load(args.url)
                        report[mode][str(w)] = measure(tab, w)
                    finally:
                        tab.close()
    finally:
        browser.close()
    if not args.checks:
        return 0
    (out / (args.name + "-checks.json")).write_text(json.dumps(report, indent=2), encoding="utf-8")
    failed = False
    for mode in MODES:
        for w in widths:
            r = report[mode][str(w)]
            bad = r["overflow_px"] > 0 or bool(r["errors"]) or (mode != "normal" and r["hidden_text"]["count"] > 0)
            failed = failed or bad
            print("%-7s %4d  overflow_px=%d  hidden_text=%d  errors=%d  %s"
                  % (mode, w, r["overflow_px"], r["hidden_text"]["count"], len(r["errors"]), "FAIL" if bad else "ok"))
    return 1 if failed else 0


def _widths(text: str) -> List[int]:
    try:
        widths = [int(w) for w in text.split(",") if w.strip()]
    except ValueError:
        raise argparse.ArgumentTypeError("widths are whole numbers of pixels with commas between, e.g. 390,1440")
    if not widths or min(widths) < 1:
        raise argparse.ArgumentTypeError("give at least one width above 0, e.g. 390,1440")
    return widths


def _fractions(text: str) -> List[float]:
    try:
        fracs = [float(f) for f in text.split(",") if f.strip()]
    except ValueError:
        raise argparse.ArgumentTypeError("fractions of the page height from 0 to 1, e.g. 0.25,0.5")
    if any(not 0 <= f <= 1 for f in fracs):
        raise argparse.ArgumentTypeError("fractions of the page height from 0 to 1, e.g. 0.25,0.5")
    return fracs


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Screenshots and page checks through a headless Chrome.")
    ap.add_argument("url")
    ap.add_argument("--out", required=True, help="folder for the PNGs and the checks file")
    ap.add_argument("--name", default="page")
    ap.add_argument("--widths", type=_widths, default="390,768,1440")
    ap.add_argument("--full", action="store_true", help="also write the whole page")
    ap.add_argument("--scroll", type=_fractions, default="", help="fractions of the page height, e.g. 0.25,0.5,0.75")
    ap.add_argument("--checks", action="store_true", help="overflow, hidden text and console errors in three modes")
    args = ap.parse_args(argv)
    chrome = find_chrome()
    if not chrome:
        print("Screenshots need Google Chrome, Chromium or Microsoft Edge, and none was found. "
              "Install one, or set CHROME to its path.", file=sys.stderr)
        return 2
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        return run(args, chrome)
    except KeyboardInterrupt:
        print("stopped", file=sys.stderr)
        return 130
    except (OSError, EOFError, RuntimeError) as e:
        print("screens.py: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
