"""A stand-in for Kirmen Studio's local endpoint, protocol v1.

It speaks the frame the application speaks (see ``endpoint.py``): the
first line must be a ``hello`` with the token, anything else closes the
connection without an answer.  The tools and their answers are canned.
"""
from __future__ import annotations

import base64
import json
import secrets
import socketserver
import threading
from pathlib import Path

PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGA"
    "hKmMIQAAAABJRU5ErkJggg==")

TOOLS = [
    {"name": "status", "description": "The application's state.",
     "inputSchema": {"type": "object", "properties": {},
                     "additionalProperties": False},
     "annotations": {"readOnlyHint": True, "destructiveHint": False,
                     "idempotentHint": True, "openWorldHint": False}},
    {"name": "get_view_image", "description": "The 3-D view as a PNG.",
     "inputSchema": {"type": "object", "properties": {}},
     "annotations": {"readOnlyHint": True}},
    {"name": "get_gcode", "description": "A page of the program.",
     "inputSchema": {"type": "object", "properties": {}},
     "annotations": {"readOnlyHint": True}},
]


class FakeEndpoint:
    def __init__(self, data_dir: Path, tools=None, protocols=(1,),
                 token: str | None = None):
        self.data_dir = Path(data_dir)
        self.tools = list(TOOLS if tools is None else tools)
        self.protocols = tuple(protocols)
        self.token = token or secrets.token_hex(32)
        self.calls: list[tuple[str, dict]] = []
        self.hellos = 0
        self._tcp = None

    # ── life ──────────────────────────────────────────────────────────

    @property
    def port(self) -> int:
        return self._tcp.server_address[1]

    @property
    def file(self) -> Path:
        return self.data_dir / "mcp" / "endpoint.json"

    def start(self, write_file: bool = True) -> "FakeEndpoint":
        owner = self

        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                owner._serve(self.rfile, self.wfile)

        class Tcp(socketserver.ThreadingTCPServer):
            daemon_threads = True

        self._tcp = Tcp(("127.0.0.1", 0), Handler)
        threading.Thread(target=self._tcp.serve_forever, daemon=True).start()
        if write_file:
            self.write_file()
        return self

    def write_file(self, **override) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        info = {"protocol": [1], "port": self.port, "pid": 1,
                "token": self.token, "app_version": "0.0.0",
                "started_at": 0}
        info.update(override)
        self.file.write_text(json.dumps(info), encoding="utf-8")

    def stop(self, remove_file: bool = True) -> None:
        if self._tcp is not None:
            self._tcp.shutdown()
            self._tcp.server_close()
            self._tcp = None
        if remove_file and self.file.exists():
            self.file.unlink()

    # ── the frame ─────────────────────────────────────────────────────

    def _serve(self, rfile, wfile) -> None:
        first = _read(rfile)
        if (first is None or first.get("op") != "hello"
                or first.get("token") != self.token):
            return                          # closed without a word
        self.hellos += 1
        common = sorted(set(first.get("protocols") or ())
                        & set(self.protocols))
        if not common:
            _write(wfile, {"op": "hello", "ok": False,
                           "error": {"code": "protocol_unsupported",
                                     "supported": list(self.protocols)}})
            return
        _write(wfile, {"op": "hello", "ok": True, "protocol": common[-1],
                       "app_version": "0.0.0", "session": "s",
                       "tools": self.tools})
        while True:
            req = _read(rfile)
            if req is None:
                return
            self.calls.append((req.get("tool"), req.get("args")))
            _write(wfile, {"op": "result", "id": req.get("id"),
                           **self.answer(req.get("tool"),
                                         req.get("args") or {})})

    def answer(self, tool: str, args: dict) -> dict:
        if tool == "status":
            return {"ok": True, "revision": "r1",
                    "data": {"app_version": "0.0.0", "project": "demo"}}
        if tool == "get_view_image":
            return {"ok": True, "revision": "r1",
                    "data": {"view": "current", "mime_type": "image/png",
                             "width": 1, "height": 1, "stale": False,
                             "data_base64": base64.b64encode(PNG_1PX)
                             .decode("ascii")}}
        if tool == "get_gcode":
            return {"ok": False, "error": {
                "code": "license_restricted", "feature": "",
                "message_en": "The program stays in the application.",
                "message_tr": "Program uygulamada kalır."}}
        return {"ok": False, "error": {
            "code": "unknown_tool", "message_en": f"unknown tool {tool!r}",
            "message_tr": f"bilinmeyen araç {tool!r}"}}


def _read(rfile) -> dict | None:
    line = rfile.readline()
    if not line:
        return None
    try:
        obj = json.loads(line)
    except ValueError:
        return None
    return obj if isinstance(obj, dict) else None


def _write(wfile, obj: dict) -> None:
    wfile.write(json.dumps(obj).encode("utf-8") + b"\n")
    wfile.flush()
