"""The MCP stdio server: a relay between an MCP client and Kirmen Studio.

The tools are the application's: their names, descriptions and input
schemas come in its handshake, so a new application version brings its
new tools without a new release of this package.  While the application
is not reachable, the list shipped with this package (``catalog_v1.json``)
is shown and every call answers with what to do.
"""
from __future__ import annotations

import argparse
import json
from importlib import resources

import anyio
import mcp.types as types
from mcp.server.lowlevel import NotificationOptions, Server
from mcp.server.stdio import stdio_server

from kirmen_studio_mcp import __version__
from kirmen_studio_mcp.endpoint import Endpoint, EndpointError

SERVER_NAME = "kirmen-studio"

INSTRUCTIONS = (
    "Tools of Kirmen Studio, the filament winding application running on "
    "this computer: open a project, generate the winding program, follow "
    "the generation job, read the analysis verdicts and export the "
    "program or the production report. Every answer is what the "
    "application itself computed. Errors carry a code and a message in "
    "English (message_en) and Turkish (message_tr).")


def load_catalog() -> list[dict]:
    """The tools shown while the application is not reachable."""
    text = (resources.files("kirmen_studio_mcp") / "catalog_v1.json") \
        .read_text(encoding="utf-8")
    return list(json.loads(text)["tools"])


def to_mcp_tool(entry: dict) -> types.Tool:
    ann = entry.get("annotations") or {}
    fields = types.ToolAnnotations.model_fields
    return types.Tool(
        name=entry["name"],
        description=entry.get("description") or "",
        inputSchema=entry.get("inputSchema") or {"type": "object"},
        annotations=types.ToolAnnotations(
            **{k: v for k, v in ann.items() if k in fields}))


def error_result(error: dict) -> types.CallToolResult:
    """An answer the client reads as a failed call: the error object as
    JSON (code, message_en, message_tr and what else the application
    adds)."""
    return types.CallToolResult(
        isError=True,
        content=[types.TextContent(
            type="text", text=json.dumps({"error": error}, indent=2,
                                         ensure_ascii=False))])


def success_result(answer: dict) -> types.CallToolResult:
    """The application's ``data``, as structured content and its JSON
    text.  An image (``mime_type`` image/..., ``data_base64``) travels as
    MCP image content, the rest of its fields as text."""
    data = answer.get("data")
    if not isinstance(data, dict):
        data = {"value": data}
    data = dict(data)
    if answer.get("revision") is not None and "revision" not in data:
        data["revision"] = answer["revision"]
    content: list = []
    mime = data.get("mime_type")
    if (isinstance(mime, str) and mime.startswith("image/")
            and isinstance(data.get("data_base64"), str)):
        image = str(data.pop("data_base64"))
        content.append(types.ImageContent(type="image", data=image,
                                          mimeType=mime))
    content.insert(0, types.TextContent(
        type="text", text=json.dumps(data, indent=2, ensure_ascii=False)))
    return types.CallToolResult(content=content, structuredContent=data)


def build_server(endpoint: Endpoint | None = None) -> Server:
    ep: Endpoint = endpoint if endpoint is not None else Endpoint()
    server: Server = Server(SERVER_NAME, version=__version__,
                            instructions=INSTRUCTIONS)
    catalog = load_catalog()
    shown: dict = {"names": None}

    async def current_tools() -> list[dict]:
        live = await ep.tools()
        return live if live is not None else catalog

    @server.list_tools()
    async def list_tools() -> list[types.Tool]:
        tools = await current_tools()
        shown["names"] = _signature(tools)
        return [to_mcp_tool(t) for t in tools]

    # The application validates the arguments itself, with its own
    # messages in two languages: no second validation here.
    @server.call_tool(validate_input=False)
    async def call_tool(name: str, arguments: dict) -> types.CallToolResult:
        try:
            answer = await ep.call(name, arguments or {})
        except EndpointError as exc:
            return error_result(exc.as_dict())
        await _announce_new_tools(server, ep, shown)
        if answer.get("ok"):
            return success_result(answer)
        error = answer.get("error")
        if not isinstance(error, dict):
            error = {"code": "internal", "message_en": "Kirmen Studio "
                     "answered without an error description.",
                     "message_tr": "Kirmen Studio hata açıklaması olmadan "
                     "yanıt verdi."}
        return error_result(error)

    return server


def _signature(tools: list[dict]) -> str:
    return json.dumps(tools, sort_keys=True)


async def _announce_new_tools(server: Server, endpoint: Endpoint,
                              shown: dict) -> None:
    """When the application's list differs from the one the client got
    (the client listed while the application was closed, or the
    application was updated), say so: clients that follow
    ``tools/list_changed`` list again."""
    live = await endpoint.tools()
    if live is None or shown["names"] is None:
        return
    if _signature(live) != shown["names"]:
        shown["names"] = _signature(live)
        try:
            await server.request_context.session.send_tool_list_changed()
        except Exception:
            pass


async def _serve() -> None:
    server = build_server()
    options = server.create_initialization_options(
        notification_options=NotificationOptions(tools_changed=True))
    async with stdio_server() as (read, write):
        await server.run(read, write, options)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="kirmen-studio-mcp",
        description="MCP server for Kirmen Studio running on this computer "
                    "(stdio).")
    parser.add_argument("--version", action="version",
                        version=f"kirmen-studio-mcp {__version__}")
    parser.parse_args(argv)
    anyio.run(_serve)


if __name__ == "__main__":
    main()
