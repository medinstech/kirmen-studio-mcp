"""The client side of Kirmen Studio's local endpoint (protocol v1).

Kirmen Studio, when its MCP connection is allowed in its settings, listens
on 127.0.0.1 and writes where (port) and with what key (token) to a file
in the user's profile:

    %LOCALAPPDATA%\\Kirmen\\mcp\\endpoint.json
    <KIRMEN_DATA_DIR>\\mcp\\endpoint.json      when that variable is set

The frame is NDJSON, one UTF-8 JSON object per line:

    -> {"op": "hello", "token": "...", "protocols": [1], "client": {...}}
    <- {"op": "hello", "ok": true, "protocol": 1, "app_version": "...",
        "session": "...", "tools": [...]}
    -> {"op": "call", "id": 7, "tool": "status", "args": {}}
    <- {"op": "result", "id": 7, "ok": true, "revision": "...", "data": {...}}
    <- {"op": "result", "id": 7, "ok": false,
        "error": {"code": "...", "message_en": "...", "message_tr": "..."}}

A wrong first line or a wrong token closes the connection without an
answer.  The token never leaves this process: it is read from the file at
each connection and is not part of any client configuration.
"""
from __future__ import annotations

import asyncio
import itertools
import json
import os
from dataclasses import dataclass
from pathlib import Path

from kirmen_studio_mcp import __version__

PROTOCOLS = (1,)
FILE_NAME = "endpoint.json"
DATA_DIR_ENV = "KIRMEN_DATA_DIR"

CONNECT_TIMEOUT_S = 3.0
# The application waits at most 60 s for its own thread; a job wait is
# shorter.  A little more here, so the application's answer arrives first.
CALL_TIMEOUT_S = 75.0
MAX_LINE = 16 << 20                 # the application's answers stay < 8 MiB

# Codes of this server (the application's own codes pass through as sent)
APP_UNAVAILABLE = "app_unavailable"
CONNECTION_FAILED = "connection_failed"
PROTOCOL_UNSUPPORTED = "protocol_unsupported"
TIMEOUT = "timeout"

_ENABLE_EN = ("Start Kirmen Studio and turn on Settings > Artificial "
              "intelligence tools > Allow MCP connections.")
_ENABLE_TR = ("Kirmen Studio'yu açın ve Ayarlar > Yapay zekâ araçları > "
              "MCP bağlantısına izin ver seçeneğini açın.")


class EndpointError(Exception):
    """A call that did not reach an answer from the application."""

    def __init__(self, code: str, message_en: str, message_tr: str):
        super().__init__(message_en)
        self.code = code
        self.message_en = message_en
        self.message_tr = message_tr

    def as_dict(self) -> dict:
        return {"code": self.code, "message_en": self.message_en,
                "message_tr": self.message_tr}


def _unavailable() -> EndpointError:
    return EndpointError(
        APP_UNAVAILABLE,
        "Kirmen Studio is not running, or its MCP connection is off. "
        + _ENABLE_EN,
        "Kirmen Studio açık değil ya da MCP bağlantısı kapalı. " + _ENABLE_TR)


def _lost() -> EndpointError:
    return EndpointError(
        CONNECTION_FAILED,
        "The connection to Kirmen Studio was lost before it answered. If "
        "the call changed something (a generation, an export), check its "
        "state before calling again.",
        "Kirmen Studio yanıt vermeden bağlantı koptu. Çağrı bir şeyi "
        "değiştiriyorsa (üretim, dışa aktarma) yeniden çağırmadan önce "
        "durumuna bakın.")


def endpoint_path(environ=None) -> Path:
    env = os.environ if environ is None else environ
    override = (env.get(DATA_DIR_ENV) or "").strip()
    if override:
        return Path(override) / "mcp" / FILE_NAME
    base = (env.get("LOCALAPPDATA") or "").strip()
    if not base:
        base = str(Path.home() / "AppData" / "Local")
    return Path(base) / "Kirmen" / "mcp" / FILE_NAME


@dataclass(frozen=True)
class EndpointInfo:
    port: int
    token: str
    pid: int | None
    app_version: str


def read_endpoint_file(path: Path | None = None) -> EndpointInfo | None:
    """The file's port and token, or None when there is no usable file
    (the application is closed or its MCP connection is off)."""
    path = path or endpoint_path()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        port = int(raw["port"])
        token = raw["token"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not (0 < port < 65536) or not isinstance(token, str) or not token:
        return None
    pid = raw.get("pid")
    return EndpointInfo(port=port, token=token,
                        pid=pid if isinstance(pid, int) else None,
                        app_version=str(raw.get("app_version") or ""))


class Connection:
    """One open, greeted connection: calls go one at a time."""

    def __init__(self, info: EndpointInfo, reader, writer, hello: dict):
        self.info = info
        self._reader = reader
        self._writer = writer
        self.hello = hello
        self._ids = itertools.count(1)
        self._lock = asyncio.Lock()
        self.broken = False

    @property
    def tools(self) -> list[dict]:
        return list(self.hello.get("tools") or [])

    @classmethod
    async def open(cls, info: EndpointInfo,
                   timeout: float = CONNECT_TIMEOUT_S) -> "Connection":
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection("127.0.0.1", info.port,
                                        limit=MAX_LINE), timeout)
        except (OSError, asyncio.TimeoutError):
            # a file left behind by an application that is gone
            raise _unavailable() from None
        hello = {"op": "hello", "token": info.token,
                 "protocols": list(PROTOCOLS),
                 "client": {"name": "kirmen-studio-mcp",
                            "version": __version__}}
        try:
            writer.write(json.dumps(hello).encode("utf-8") + b"\n")
            await writer.drain()
            line = await asyncio.wait_for(reader.readline(), timeout)
        except (OSError, asyncio.TimeoutError):
            line = b""
        answer = _parse(line)
        if answer is None or answer.get("op") != "hello":
            writer.close()
            raise EndpointError(
                CONNECTION_FAILED,
                "Kirmen Studio did not accept the connection. Its endpoint "
                "file may be left from an earlier start, or it refuses new "
                "connections for a minute after wrong attempts. Restart "
                "Kirmen Studio or turn the MCP connection off and on.",
                "Kirmen Studio bağlantıyı kabul etmedi. Uç dosyası önceki "
                "bir açılıştan kalmış olabilir ya da hatalı denemelerden "
                "sonra bir dakika yeni bağlantı almıyordur. Kirmen "
                "Studio'yu yeniden başlatın ya da MCP bağlantısını kapatıp "
                "açın.")
        if not answer.get("ok"):
            writer.close()
            supported = (answer.get("error") or {}).get("supported")
            raise EndpointError(
                PROTOCOL_UNSUPPORTED,
                f"This Kirmen Studio speaks endpoint protocol {supported}, "
                f"this server {list(PROTOCOLS)}. Update kirmen-studio-mcp "
                "or Kirmen Studio.",
                f"Bu Kirmen Studio uç protokolü {supported} konuşuyor, bu "
                f"sunucu {list(PROTOCOLS)}. kirmen-studio-mcp'yi ya da "
                "Kirmen Studio'yu güncelleyin.")
        return cls(info, reader, writer, answer)

    async def call(self, tool: str, args: dict,
                   timeout: float = CALL_TIMEOUT_S) -> dict:
        """The application's ``result`` line for one call."""
        async with self._lock:
            rid = next(self._ids)
            req = {"op": "call", "id": rid, "tool": tool, "args": args}
            try:
                self._writer.write(json.dumps(req).encode("utf-8") + b"\n")
                await self._writer.drain()
            except OSError:
                self.broken = True
                raise _lost() from None
            try:
                line = await asyncio.wait_for(self._reader.readline(),
                                              timeout)
            except asyncio.TimeoutError:
                self.broken = True
                raise EndpointError(
                    TIMEOUT,
                    f"Kirmen Studio did not answer in {timeout:.0f} s.",
                    f"Kirmen Studio {timeout:.0f} sn içinde yanıt "
                    "vermedi.") from None
            except (OSError, ValueError):
                line = b""
            answer = _parse(line)
            if answer is None or answer.get("id") != rid:
                self.broken = True
                raise _lost()
            return answer

    def close(self) -> None:
        self.broken = True
        try:
            self._writer.close()
        except Exception:
            pass


def _parse(line: bytes) -> dict | None:
    if not line:
        return None
    try:
        obj = json.loads(line.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    return obj if isinstance(obj, dict) else None


class Endpoint:
    """The application as this server sees it: a connection opened on
    demand, opened again when the endpoint file changes (the application
    restarted) or the connection broke."""

    def __init__(self, path: Path | None = None):
        self._path = path
        self._conn: Connection | None = None
        self._lock = asyncio.Lock()

    @property
    def path(self) -> Path:
        return self._path or endpoint_path()

    async def connection(self) -> Connection:
        async with self._lock:
            info = read_endpoint_file(self.path)
            conn = self._conn
            if conn is not None and (conn.broken or info != conn.info):
                conn.close()
                self._conn = conn = None
            if conn is not None:
                return conn
            if info is None:
                raise _unavailable()
            self._conn = await Connection.open(info)
            return self._conn

    async def tools(self) -> list[dict] | None:
        """The application's tool list, or None when it is not reachable."""
        try:
            return (await self.connection()).tools
        except EndpointError:
            return None

    async def call(self, tool: str, args: dict) -> dict:
        return await (await self.connection()).call(tool, args)

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None
