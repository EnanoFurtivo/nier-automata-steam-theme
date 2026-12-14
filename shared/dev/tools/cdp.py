"""Minimal Chrome DevTools Protocol client for Steam's CEF debugger (stdlib only)."""
import base64
import json
import os
import re
import socket
import struct
import urllib.request



def endpoint(environ=os.environ):
    """(host, port) of the debugger: NIER_CDP=host:port (default 127.0.0.1:8080), e.g.
    NIER_CDP=127.0.0.1:18080 for another PC reached with `ssh -L 18080:localhost:8080`.
    The older NIER_CDP_HOST / NIER_CDP_PORT still override each part."""
    host, port = "127.0.0.1", 8080
    spec = environ.get("NIER_CDP", "").strip()
    if spec:
        h, sep, p = spec.rpartition(":")
        if not sep or not p.isdigit():
            raise ValueError(f"NIER_CDP={spec!r}: se espera host:puerto")
        host, port = (h or host), int(p)
    host = environ.get("NIER_CDP_HOST", host)
    port = int(environ.get("NIER_CDP_PORT", port))
    return host, port


HOST, PORT = endpoint()

# name -> (key, code, windowsVirtualKeyCode)
KEYS = {
    "up": ("ArrowUp", "ArrowUp", 38),
    "down": ("ArrowDown", "ArrowDown", 40),
    "left": ("ArrowLeft", "ArrowLeft", 37),
    "right": ("ArrowRight", "ArrowRight", 39),
    "enter": ("Enter", "Enter", 13),
    "esc": ("Escape", "Escape", 27),
    "tab": ("Tab", "Tab", 9),
    "f3": ("F3", "F3", 114),
    "f4": ("F4", "F4", 115),
    "f9": ("F9", "F9", 120),
}


# viewport position and size in CSS pixels (the visual viewport when there is one), the
# device pixel ratio, and the scrollable document's size
CAPTURE_METRICS_JS = """(() => {
  const v = window.visualViewport, d = document.documentElement;
  return {x: v ? v.pageLeft : scrollX, y: v ? v.pageTop : scrollY,
          w: v ? v.width : innerWidth, h: v ? v.height : innerHeight,
          dpr: devicePixelRatio || 1,
          sw: Math.max(d.scrollWidth, innerWidth), sh: Math.max(d.scrollHeight, innerHeight)};
})()"""


class CDPError(Exception):
    pass


class CDPClosed(CDPError):
    """The debugger closed the connection (the page reloaded or went away)."""


# Methods safe to send twice: they only read. A request whose reply was lost after it went out
# is resent only if it is one of these; anything else (Input.*, Runtime.evaluate, which can
# click or launch things) is never resent, since the first copy may already have acted.
IDEMPOTENT = frozenset({"Page.captureScreenshot", "Page.getLayoutMetrics", "DOM.getDocument",
                        "Runtime.getProperties", "Target.getTargets"})


def _is_connection_error(exc):
    """A broken connection, not a timeout: a timed-out request may still be running."""
    if isinstance(exc, TimeoutError):
        return False
    return isinstance(exc, (CDPClosed, OSError))


def targets(host=None, port=None):
    host = host or HOST
    port = port or PORT
    with urllib.request.urlopen(f"http://{host}:{port}/json", timeout=5) as r:
        return json.load(r)


def ws_url(url, host=None, port=None):
    """The target's WebSocket URL pointed at the endpoint we reached /json on: through a
    forwarded port the debugger still names its own host and port (localhost:8080), which
    here would be this PC's Steam."""
    m = re.match(r"ws://[^/]+(/.*)", url)
    if not m:
        raise CDPError(f"URL de depuración inesperada: {url!r}")
    return f"ws://{host or HOST}:{port or PORT}{m.group(1)}"


class _WebSocket:
    """Just enough of RFC 6455 for one CDP session: text frames, client masking."""

    def __init__(self, url):
        m = re.match(r"ws://([^/:]+):(\d+)(/.*)", url)
        host, port, path = m.group(1), int(m.group(2)), m.group(3)
        self.sock = socket.create_connection((host, port), timeout=30)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((
            f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise CDPClosed("el depurador cerró la conexión")
            buf += chunk
        head, self.rest = buf.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n")[0]:
            raise CDPError(head.decode(errors="replace"))
        self.next_id = 0

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass

    def _read(self, n):
        while len(self.rest) < n:
            chunk = self.sock.recv(1 << 20)
            if not chunk:
                raise CDPClosed("conexión cerrada")
            self.rest += chunk
        out, self.rest = self.rest[:n], self.rest[n:]
        return out

    def _send(self, obj):
        data = json.dumps(obj).encode()
        n = len(data)
        hdr = bytearray([0x81])
        if n < 126:
            hdr.append(0x80 | n)
        elif n < 65536:
            hdr.append(0x80 | 126)
            hdr += struct.pack(">H", n)
        else:
            hdr.append(0x80 | 127)
            hdr += struct.pack(">Q", n)
        mask = os.urandom(4)
        hdr += mask
        self.sock.sendall(bytes(hdr) + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _recv(self):
        msg = b""
        while True:
            b0, b1 = self._read(2)
            n = b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            payload = self._read(n)
            if b0 & 0x0F in (0x0, 0x1, 0x2):
                msg += payload
                if b0 & 0x80:
                    return json.loads(msg)
            # ping/pong/close frames are ignored

    def stale(self):
        """True if the debugger already closed this socket (checked without blocking or
        consuming data), so a request can go on a fresh connection before anything is sent."""
        if self.rest:
            return False
        try:
            self.sock.setblocking(False)
            return self.sock.recv(1, socket.MSG_PEEK) == b""
        except BlockingIOError:
            return False
        except OSError:
            return True
        finally:
            try:
                self.sock.settimeout(30)
            except OSError:
                pass

    def send(self, method, **params):
        self.next_id += 1
        self._send({"id": self.next_id, "method": method, "params": params})
        return self.next_id

    def reply(self, mine):
        while True:
            reply = self._recv()
            if reply.get("id") == mine:
                if "error" in reply:
                    raise CDPError(json.dumps(reply["error"]))
                return reply.get("result", {})

    def call(self, method, **params):
        return self.reply(self.send(method, **params))


def matches(target, title_rx=None, url=None):
    """True for a page target whose title matches `title_rx` (a regex) and whose URL contains
    `url` (a substring); a criterion left as None is not checked."""
    return (target.get("type") == "page"
            and (title_rx is None or re.search(title_rx, target.get("title", "")) is not None)
            and (url is None or url in target.get("url", "")))


class Page:
    """A debugger target whose title matches `title_rx` (e.g. exact titles are fine) and, if
    `url` is given, whose URL contains it."""

    def __init__(self, title_rx=None, host=None, port=None, url=None):
        self.title_rx = title_rx
        self.url = url
        self.host = host
        self.port = port
        self._ws = None

    def _connect(self):
        for t in targets(self.host, self.port):
            if matches(t, self.title_rx, self.url):
                return _WebSocket(ws_url(t["webSocketDebuggerUrl"], self.host, self.port))
        what = " y ".join(f"{k} {v!r}" for k, v in (("título", self.title_rx), ("URL", self.url))
                          if v is not None)
        raise CDPError(f"no hay un objetivo que coincida con {what or 'nada'}")

    def call(self, method, **params):
        """Send one request. Retries are narrow, because a resent Enter is a double Enter:
        a socket the debugger already closed is replaced before sending; a connection error
        while sending is retried once (the request never arrived) except for Input.*; a
        connection error after sending is retried only for IDEMPOTENT reads; a timeout is
        never retried."""
        if self._ws is not None and self._ws.stale():
            self.close()
        if self._ws is None:
            self._ws = self._connect()
        try:
            mine = self._ws.send(method, **params)
        except Exception as exc:
            if not _is_connection_error(exc) or method.startswith("Input."):
                raise
            self.close()
            self._ws = self._connect()
            return self._ws.call(method, **params)
        try:
            return self._ws.reply(mine)
        except Exception as exc:
            if not _is_connection_error(exc) or method not in IDEMPOTENT:
                raise
            self.close()
            self._ws = self._connect()
            return self._ws.call(method, **params)

    def close(self):
        if self._ws is not None:
            self._ws.close()
            self._ws = None

    def eval(self, js, await_promise=False):
        r = self.call("Runtime.evaluate", expression=js, returnByValue=True,
                      awaitPromise=await_promise)
        if "exceptionDetails" in r:
            d = r["exceptionDetails"]
            exc = d.get("exception", {})
            raise CDPError(exc.get("description") or d.get("text") or json.dumps(d))
        return r.get("result", {}).get("value")

    def key(self, name):
        key, code, vk = KEYS[name]
        base = dict(key=key, code=code, windowsVirtualKeyCode=vk, nativeVirtualKeyCode=vk)
        self.call("Input.dispatchKeyEvent", type="rawKeyDown", **base)
        self.call("Input.dispatchKeyEvent", type="keyUp", **base)

    def capture(self, full_page=False):
        """(PNG bytes, metrics) of what the window shows, at clip scale 1.

        Always scale 1 (shrink afterwards): a clip scale below 1 makes Steam re-render the
        window small for as long as captures run, and gamescope shows it that way on the TV
        (the whole UI in the top-left corner; in a capture loop it shrinks and grows over and
        over). The clip is in document coordinates, so it starts at the scroll position: a
        clip at 0,0 of a scrolled page is blank. full_page: the whole scrollable document
        (captureBeyondViewport; the page may re-layout while it is taken)."""
        m = self.eval(CAPTURE_METRICS_JS)
        if full_page:
            clip = {"x": 0, "y": 0, "width": m["sw"], "height": m["sh"], "scale": 1.0}
        else:
            clip = {"x": m["x"], "y": m["y"], "width": m["w"], "height": m["h"], "scale": 1.0}
        r = self.call("Page.captureScreenshot", format="png", clip=clip,
                      captureBeyondViewport=bool(full_page))
        return base64.b64decode(r["data"]), m

    def screenshot(self, path, scale=1):
        data, _ = self.capture()
        with open(path, "wb") as fh:
            fh.write(data)
        if scale != 1:
            from PIL import Image
            im = Image.open(path)
            im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale)))).save(path)
