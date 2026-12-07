"""The server against a stand-in endpoint, through the MCP SDK's in-memory
client: the tool list, calls, errors, the application closed, restarted
and updated."""
from __future__ import annotations

import ast
import json
from pathlib import Path

import mcp.types as types
import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from fake_endpoint import TOOLS, FakeEndpoint
from kirmen_studio_mcp import endpoint as E
from kirmen_studio_mcp.server import build_server, load_catalog

pytestmark = pytest.mark.anyio

SRC = Path(__file__).resolve().parents[1] / "src" / "kirmen_studio_mcp"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv(E.DATA_DIR_ENV, str(tmp_path))
    return tmp_path


@pytest.fixture
def app(data_dir):
    fake = FakeEndpoint(data_dir).start()
    yield fake
    fake.stop()


def _error(result: types.CallToolResult) -> dict:
    assert result.isError
    return json.loads(result.content[0].text)["error"]


# ── the application is not reachable ────────────────────────────────────

async def test_closed_application_shows_the_catalogue_and_says_what_to_do(
        data_dir):
    async with create_connected_server_and_client_session(
            build_server()) as client:
        tools = (await client.list_tools()).tools
        assert [t.name for t in tools] == [t["name"] for t in load_catalog()]
        err = _error(await client.call_tool("status", {}))
    assert err["code"] == E.APP_UNAVAILABLE
    assert "Allow MCP connections" in err["message_en"]
    assert "MCP bağlantısına izin ver" in err["message_tr"]


async def test_a_file_left_behind_reads_as_closed(data_dir):
    fake = FakeEndpoint(data_dir).start()
    fake.stop(remove_file=False)            # the port no longer listens
    assert fake.file.exists()
    async with create_connected_server_and_client_session(
            build_server()) as client:
        err = _error(await client.call_tool("status", {}))
    assert err["code"] == E.APP_UNAVAILABLE


@pytest.mark.parametrize("content", ["", "{", "[]", '{"port": "x"}',
                                     '{"port": 0, "token": "t"}',
                                     '{"port": 5, "token": ""}'])
def test_an_unusable_file_is_no_endpoint(tmp_path, content):
    path = tmp_path / "endpoint.json"
    path.write_text(content, encoding="utf-8")
    assert E.read_endpoint_file(path) is None


def test_the_file_is_where_the_application_writes_it(tmp_path):
    local = tmp_path / "local"
    assert E.endpoint_path({"LOCALAPPDATA": str(local)}) == \
        local / "Kirmen" / "mcp" / "endpoint.json"
    assert E.endpoint_path({"LOCALAPPDATA": str(local),
                            E.DATA_DIR_ENV: str(tmp_path / "d")}) == \
        tmp_path / "d" / "mcp" / "endpoint.json"


# ── the application answers ───────────────────────────────────────────────

async def test_the_tools_and_answers_are_the_applications(app):
    async with create_connected_server_and_client_session(
            build_server()) as client:
        tools = (await client.list_tools()).tools
        assert [t.name for t in tools] == [t["name"] for t in TOOLS]
        assert tools[0].annotations.readOnlyHint is True
        res = await client.call_tool("status", {})
    assert not res.isError
    assert res.structuredContent == {"app_version": "0.0.0",
                                     "project": "demo", "revision": "r1"}
    assert json.loads(res.content[0].text) == res.structuredContent
    assert app.calls == [("status", {})]
    assert app.hellos == 1                   # one connection for both


async def test_the_applications_error_passes_through(app):
    async with create_connected_server_and_client_session(
            build_server()) as client:
        err = _error(await client.call_tool("get_gcode", {}))
    assert err == {"code": "license_restricted", "feature": "",
                   "message_en": "The program stays in the application.",
                   "message_tr": "Program uygulamada kalır."}


async def test_the_arguments_are_the_applications_to_judge(app):
    async with create_connected_server_and_client_session(
            build_server()) as client:
        await client.list_tools()
        await client.call_tool("status", {"unknown": 1})
    assert app.calls == [("status", {"unknown": 1})]


async def test_an_image_travels_as_image_content(app):
    async with create_connected_server_and_client_session(
            build_server()) as client:
        res = await client.call_tool("get_view_image", {})
    text, image = res.content
    assert isinstance(image, types.ImageContent)
    assert image.mimeType == "image/png" and image.data
    assert "data_base64" not in json.loads(text.text)
    assert res.structuredContent["width"] == 1


async def test_a_wrong_token_is_named(data_dir):
    fake = FakeEndpoint(data_dir).start()
    fake.write_file(token="0" * 64)
    try:
        async with create_connected_server_and_client_session(
                build_server()) as client:
            err = _error(await client.call_tool("status", {}))
    finally:
        fake.stop()
    assert err["code"] == E.CONNECTION_FAILED
    assert fake.hellos == 0


async def test_another_protocol_is_named(data_dir):
    fake = FakeEndpoint(data_dir, protocols=(2,)).start()
    try:
        async with create_connected_server_and_client_session(
                build_server()) as client:
            err = _error(await client.call_tool("status", {}))
    finally:
        fake.stop()
    assert err["code"] == E.PROTOCOL_UNSUPPORTED
    assert "[2]" in err["message_en"]


async def test_a_restarted_application_is_found_again(data_dir):
    first = FakeEndpoint(data_dir).start()
    async with create_connected_server_and_client_session(
            build_server()) as client:
        assert not (await client.call_tool("status", {})).isError
        first.stop()
        second = FakeEndpoint(data_dir).start()     # new port, new token
        try:
            assert not (await client.call_tool("status", {})).isError
        finally:
            second.stop()
        err = _error(await client.call_tool("status", {}))
    assert second.calls == [("status", {})]
    assert err["code"] == E.APP_UNAVAILABLE


async def test_a_new_tool_list_is_announced(data_dir):
    heard = []

    async def on_message(message):
        if isinstance(message, types.ServerNotification):
            heard.append(message.root.method)

    async with create_connected_server_and_client_session(
            build_server(), message_handler=on_message) as client:
        await client.list_tools()            # closed: the catalogue
        fake = FakeEndpoint(data_dir).start()
        try:
            await client.call_tool("status", {})
            await client.call_tool("status", {})
            tools = (await client.list_tools()).tools
        finally:
            fake.stop()
    assert heard == ["notifications/tools/list_changed"]
    assert [t.name for t in tools] == [t["name"] for t in TOOLS]


# ── the package ───────────────────────────────────────────────────────────

def test_the_catalogue_is_a_tool_list():
    tools = load_catalog()
    assert tools and len({t["name"] for t in tools}) == len(tools)
    for t in tools:
        assert t["description"] and t["inputSchema"]["type"] == "object"
        types.Tool(name=t["name"], description=t["description"],
                   inputSchema=t["inputSchema"])


def test_the_server_connects_only_to_this_computer():
    hosts = set()
    for path in SRC.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call)
                    and getattr(node.func, "attr", "") == "open_connection"):
                hosts.add(ast.literal_eval(node.args[0]))
            if isinstance(node, ast.Import | ast.ImportFrom):
                names = [a.name for a in node.names]
                mod = getattr(node, "module", None) or ""
                for name in names + [mod]:
                    assert name.split(".")[0] not in {
                        "urllib", "http", "requests", "httpx",
                        "subprocess"}, (path.name, name)
    assert hosts == {"127.0.0.1"}


def test_version():
    from kirmen_studio_mcp import server
    with pytest.raises(SystemExit) as exc:
        server.main(["--version"])
    assert exc.value.code == 0
