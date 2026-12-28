"""A small RTMP(S) publisher and FLV reader, stdlib only.

Ducky speaks to each service itself instead of handing ffmpeg the address: the stream key never
shows in a process list, "live" means the service accepted the stream, and every service has its own
connection, so one that fails leaves the others alone.
"""
from __future__ import annotations

import os
import select
import socket
import ssl
import struct
import time
from urllib.parse import urlsplit

AUDIO, VIDEO, DATA = 8, 9, 18
CHUNK = 4096
_WAIT = (BlockingIOError, InterruptedError, ssl.SSLWantReadError, ssl.SSLWantWriteError)


class Refused(Exception):
    """The service answered and said no. ``certain``: it named the reason (a wrong key, for example);
    False: it only hung up while the stream was being set up."""

    def __init__(self, text: str, certain: bool = True):
        super().__init__(text)
        self.certain = certain


class Stopped(Exception):
    """The person ended the stream while this was waiting."""


# ── AMF0, the value format of RTMP commands ──
def amf(*values) -> bytes:
    out = b""
    for v in values:
        if v is None:
            out += b"\x05"
        elif isinstance(v, bool):
            out += b"\x01" + bytes([v])
        elif isinstance(v, (int, float)):
            out += b"\x00" + struct.pack(">d", v)
        elif isinstance(v, dict):
            out += b"\x03" + b"".join(struct.pack(">H", len(k.encode())) + k.encode() + amf(x) for k, x in v.items())
            out += b"\x00\x00\x09"
        else:
            raw = str(v).encode("utf-8")
            out += b"\x02" + struct.pack(">H", len(raw)) + raw
    return out


def amf_read(data: bytes) -> list:
    """The values of one command; stops quietly at a type it does not know."""
    at, out = 0, []

    def text():
        nonlocal at
        n = struct.unpack_from(">H", data, at)[0]
        at += 2 + n
        return data[at - n:at].decode("utf-8", "replace")

    def value():
        nonlocal at
        kind = data[at]
        at += 1
        if kind == 0:
            at += 8
            return struct.unpack_from(">d", data, at - 8)[0]
        if kind == 1:
            at += 1
            return bool(data[at - 1])
        if kind == 2:
            return text()
        if kind in (3, 8):
            at += 4 if kind == 8 else 0
            found = {}
            while data[at:at + 3] != b"\x00\x00\x09":
                name = text()
                found[name] = value()
            at += 3
            return found
        if kind in (5, 6):
            return None
        raise ValueError("unknown AMF type")

    try:
        while at < len(data):
            out.append(value())
    except (IndexError, ValueError, struct.error):
        pass
    return out


class Connection:
    """One published stream. All calls come from one thread; every wait ends when ``stop`` is set."""

    def __init__(self, server: str, key: str, stop=None, timeout: float = 10.0):
        self.server, self.key, self.stop, self.timeout = server.rstrip("/"), key, stop, timeout
        self.sock = None
        self.inbox = bytearray()
        self.chunk_in = 128
        self.partial = {}   # chunk stream id -> [timestamp, length, type, payload]
        self.answers = {}   # transaction id -> (ok, values)
        self.status = []    # (code, level, description)
        self.sent = 0

    # ── bytes ──
    def _pause(self, deadline, write=False):
        if self.stop is not None and self.stop.is_set():
            raise Stopped()
        if time.monotonic() > deadline:
            raise TimeoutError("The service did not answer in time.")
        try:
            select.select([self.sock], [self.sock] if write else [], [], 0.1)
        except ValueError as exc:
            raise ConnectionError("The connection is closed.") from exc

    def _write(self, data: bytes):
        view, deadline = memoryview(data), time.monotonic() + self.timeout
        while view:
            try:
                n = self.sock.send(view[:65536])
            except _WAIT:
                self._pause(deadline, write=True)
                continue
            view = view[n:]
            self.sent += n
            deadline = time.monotonic() + self.timeout

    def _fill(self) -> bool:
        """Take in what has arrived; False when nothing was waiting."""
        try:
            data = self.sock.recv(65536)
        except _WAIT:
            return False
        if not data:
            raise ConnectionError("The service closed the connection.")
        self.inbox += data
        return True

    def _need(self, n: int) -> bytes:
        deadline = time.monotonic() + self.timeout
        while len(self.inbox) < n:
            if not self._fill():
                self._pause(deadline)
        data = bytes(self.inbox[:n])
        del self.inbox[:n]
        return data

    # ── messages ──
    def _message(self, kind: int, payload: bytes, stream: int = 0, ts: int = 0, csid: int = 3):
        ts &= 0xFFFFFFFF
        long = struct.pack(">I", ts) if ts >= 0xFFFFFF else b""
        head = (bytes([csid]) + min(ts, 0xFFFFFF).to_bytes(3, "big") + len(payload).to_bytes(3, "big")
                + bytes([kind]) + struct.pack("<I", stream) + long)
        again = bytes([0xC0 | csid]) + long
        parts = [head]
        for i in range(0, len(payload), CHUNK):
            if i:
                parts.append(again)
            parts.append(payload[i:i + CHUNK])
        self._write(b"".join(parts))

    def _next(self):
        """One complete message from the inbox as (type, payload), or None when more bytes are needed."""
        while True:
            box = self.inbox
            if not box:
                return None
            fmt, csid, at = box[0] >> 6, box[0] & 63, 1
            if csid < 2:
                if len(box) < 2 + csid:
                    return None
                csid = 64 + box[1] + (box[2] * 256 if csid else 0)
                at = 2 + (box[0] & 63)
            size = (11, 7, 3, 0)[fmt]
            if len(box) < at + size:
                return None
            now = self.partial.setdefault(csid, [0, 0, 0, b"", False])
            if fmt < 3:
                now[0] = int.from_bytes(box[at:at + 3], "big")
                now[4] = now[0] == 0xFFFFFF
            if fmt < 2:
                now[1], now[2] = int.from_bytes(box[at + 3:at + 6], "big"), box[at + 6]
            at += size + (4 if now[4] else 0)
            take = min(self.chunk_in, now[1] - len(now[3]))
            if len(box) < at + take:
                return None
            now[3] += bytes(box[at:at + take])
            del box[:at + take]
            if len(now[3]) >= now[1]:
                payload, now[3] = now[3], b""
                return now[2], payload

    def pump(self):
        """Read and answer whatever the service sent. Raises when it closed or ended the stream."""
        while self._fill():
            pass
        self._answer()

    def _answer(self):
        while True:
            got = self._next()
            if got is None:
                return
            kind, data = got
            if kind == 1 and len(data) >= 4:
                self.chunk_in = max(1, struct.unpack(">I", data[:4])[0] & 0x7FFFFFFF)
            elif kind == 4 and data[:2] == b"\x00\x06":  # ping
                self._message(4, b"\x00\x07" + data[2:6], csid=2)
            elif kind in (17, 20):
                values = amf_read(data[1:] if kind == 17 else data)
                name = values[0] if values else ""
                if name in ("_result", "_error") and len(values) > 1:
                    self.answers[int(values[1] or 0)] = (name == "_result", values[2:])
                elif name == "onStatus":
                    info = next((v for v in values[2:] if isinstance(v, dict)), {})
                    self.status.append((str(info.get("code") or ""), str(info.get("level") or ""),
                                        str(info.get("description") or "")))

    def _call(self, name, number, *values):
        self._message(20, amf(name, number, *values))

    def _until(self, ready):
        deadline = time.monotonic() + self.timeout
        while True:
            self._answer()
            found = ready()
            if found is not None:
                return found
            if not self._fill():
                self._pause(deadline)

    # ── a stream ──
    def open(self):
        """Connect and publish. Returns once the service said the stream has started."""
        url = urlsplit(self.server)
        secure = url.scheme.lower() == "rtmps"
        raw = socket.create_connection((url.hostname, url.port or (443 if secure else 1935)), self.timeout)
        self.sock = raw
        raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        if secure:
            self.sock = _tls().wrap_socket(raw, server_hostname=url.hostname)
        self.sock.setblocking(False)
        hello = struct.pack(">II", 0, 0) + os.urandom(1528)
        self._write(b"\x03" + hello)
        if self._need(1)[0] != 3:
            raise ConnectionError("The server does not speak RTMP.")
        self._write(self._need(1536))
        self._need(1536)
        self._message(1, struct.pack(">I", CHUNK), csid=2)
        app = (url.path or "/").lstrip("/")
        self._call("connect", 1, dict(app=app, type="nonprivate", flashVer="FMLE/3.0 (compatible; UEFN Ducky)",
                                      tcUrl=self.server))
        ok, values = self._until(lambda: self.answers.pop(1, None))
        if not ok:
            raise Refused(_reason(values) or "The service refused the connection.")
        try:
            self._call("releaseStream", 2, None, self.key)
            self._call("FCPublish", 3, None, self.key)
            self._call("createStream", 4, None)
            ok, values = self._until(lambda: self.answers.pop(4, None))
            if not ok:
                raise Refused(_reason(values) or "The service refused the stream.")
            self.stream = int(next((v for v in values if isinstance(v, float)), 1))
            self._message(20, amf("publish", 5, None, self.key, "live"), self.stream, csid=4)
            self._until(self._started)
        except (ConnectionError, ssl.SSLError) as exc:
            raise Refused("The service hung up while the stream was starting. Check the stream key.",
                          certain=False) from exc
        return self

    def _started(self):
        for code, level, text in self.status:
            if code == "NetStream.Publish.Start":
                self.status.clear()
                return True
            if level == "error" or code in ("NetStream.Publish.BadName", "NetStream.Publish.Denied"):
                raise Refused(text or code)
        return None

    def send(self, kind: int, ts: int, payload: bytes):
        self._message(kind, payload, self.stream, ts, csid=6 if kind == VIDEO else 4)
        self.pump()
        for code, level, text in self.status:
            if level == "error":
                raise ConnectionError(text or code)
        self.status.clear()

    def close(self):
        sock, self.sock = self.sock, None
        if sock is None:
            return
        try:  # best effort goodbye; the service also notices the closed connection
            bye = b"".join((b"\x03\x00\x00\x00" + len(m).to_bytes(3, "big") + b"\x14\x00\x00\x00\x00" + m)
                           for m in (amf("deleteStream", 6, None, getattr(self, "stream", 1)),))
            if hasattr(self, "stream"):
                sock.send(bye)
        except (OSError, ValueError):
            pass
        try:
            sock.close()
        except OSError:
            pass


def _reason(values) -> str:
    info = next((v for v in values if isinstance(v, dict) and v.get("description")), {})
    return str(info.get("description") or "")


def _tls():
    context = ssl.create_default_context()
    if not context.get_ca_certs() and os.name != "nt":  # a Mac app without system certificates
        try:
            import certifi
            context.load_verify_locations(certifi.where())
        except (ImportError, OSError):
            pass
    return context


# ── FLV from ffmpeg ──
def read_flv(read, on_tag):
    """Call ``on_tag(kind, ts, payload)`` for every tag until ``read(n)`` runs dry."""
    head = read(9)
    if len(head) < 9 or head[:3] != b"FLV":
        return
    read(int.from_bytes(head[5:9], "big") - 9 + 4)
    while True:
        tag = read(11)
        if len(tag) < 11:
            return
        size = int.from_bytes(tag[1:4], "big")
        body = read(size + 4)
        if len(body) < size + 4:
            return
        on_tag(tag[0] & 31, int.from_bytes(tag[4:7], "big") | tag[7] << 24, body[:size])


def is_setup(kind: int, data: bytes) -> bool:
    """Codec setup or stream info: every new connection needs these first."""
    if kind == DATA:
        return True
    if kind == VIDEO:
        return len(data) > 1 and data[1] == 0
    return kind == AUDIO and len(data) > 1 and data[0] >> 4 == 10 and data[1] == 0


def is_keyframe(kind: int, data: bytes) -> bool:
    return kind == VIDEO and len(data) > 1 and data[0] >> 4 == 1 and data[1] == 1
