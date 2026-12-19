"""Remote Streamable HTTP server: bind defaults, origins, CORS, and tool listing."""

import json
import os
import socket
import threading
import time

import httpx
import pytest
from mcp import Client
from starlette.testclient import TestClient

from free_seo_mcp.http_server import (
    CHATGPT_ORIGIN,
    allowed_hosts,
    allowed_origins,
    apply_http_defaults,
    create_app,
    listen_host,
    listen_port,
)
from free_seo_mcp.server import main as stdio_main

EXPECTED_TOOLS = {
    "suggest",
    "expand_alphabet",
    "expand_questions",
    "expand_bofu",
    "expand_multilingual",
    "trends_compare",
    "trends_related",
    "trends_by_region",
    "bing_keyword",
    "bing_related_keywords",
    "bing_keyword_history",
    "gsc_query",
    "gsc_striking_distance",
    "estimate_volumes",
    "reddit_search",
    "sitemap_urls",
    "page_outline",
    "keywords_save",
    "keywords_load",
}

MCP_HEADERS = {
    "Host": "localhost",
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}


@pytest.fixture
def http_env(tmp_path, monkeypatch):
    monkeypatch.setenv("FREE_SEO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("FREE_SEO_MIN_DELAY", "0")
    monkeypatch.delenv("FREE_SEO_BING_API_KEY", raising=False)
    monkeypatch.delenv("FREE_SEO_ALLOWED_ORIGINS", raising=False)
    monkeypatch.delenv("FREE_SEO_ALLOWED_HOSTS", raising=False)
    monkeypatch.delenv("FREE_SEO_PUBLIC_URL", raising=False)
    monkeypatch.delenv("RENDER_EXTERNAL_URL", raising=False)
    monkeypatch.delenv("RENDER_EXTERNAL_HOSTNAME", raising=False)
    monkeypatch.delenv("PORT", raising=False)
    monkeypatch.delenv("FREE_SEO_HOST", raising=False)
    return tmp_path


def test_stdio_entrypoint_is_unchanged():
    assert stdio_main.__module__ == "free_seo_mcp.server"


def test_listen_defaults_to_all_interfaces_and_port_8000(http_env):
    assert listen_host() == "0.0.0.0"
    assert listen_port() == 8000


def test_listen_respects_port_and_host_env(http_env, monkeypatch):
    monkeypatch.setenv("PORT", "10000")
    monkeypatch.setenv("FREE_SEO_HOST", "0.0.0.0")
    assert listen_port() == 10000
    assert listen_host() == "0.0.0.0"


def test_http_defaults_data_dir_to_tmp(monkeypatch, tmp_path):
    monkeypatch.delenv("FREE_SEO_DATA_DIR", raising=False)
    apply_http_defaults()
    assert os.environ["FREE_SEO_DATA_DIR"] == "/tmp/free-seo"
    monkeypatch.setenv("FREE_SEO_DATA_DIR", str(tmp_path))
    apply_http_defaults()
    assert os.environ["FREE_SEO_DATA_DIR"] == str(tmp_path)


def test_allowed_origins_include_chatgpt_host_and_custom(http_env, monkeypatch):
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://free-seo-mcp.onrender.com")
    monkeypatch.setenv("FREE_SEO_ALLOWED_ORIGINS", "https://example.com, https://app.example.com")
    origins = allowed_origins()
    assert CHATGPT_ORIGIN in origins
    assert "https://free-seo-mcp.onrender.com" in origins
    assert "https://example.com" in origins
    assert "https://app.example.com" in origins
    assert "https://evil.example" not in origins


def test_allowed_hosts_include_render_hostname(http_env, monkeypatch):
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "free-seo-mcp.onrender.com")
    hosts = allowed_hosts()
    assert "free-seo-mcp.onrender.com" in hosts
    assert "free-seo-mcp.onrender.com:*" in hosts
    assert "localhost" in hosts


def test_health_and_cors_allow_chatgpt(http_env):
    with TestClient(create_app()) as client:
        health = client.get("/health", headers={"Host": "localhost"})
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        preflight = client.options(
            "/mcp",
            headers={
                "Host": "localhost",
                "Origin": CHATGPT_ORIGIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,mcp-protocol-version",
            },
        )
        assert preflight.status_code in (200, 204)
        assert preflight.headers.get("access-control-allow-origin") == CHATGPT_ORIGIN


def test_cors_and_origin_reject_unknown_site(http_env):
    with TestClient(create_app()) as client:
        preflight = client.options(
            "/mcp",
            headers={
                "Host": "localhost",
                "Origin": "https://evil.example",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert preflight.headers.get("access-control-allow-origin") != "https://evil.example"

        blocked = client.post(
            "/mcp",
            headers={**MCP_HEADERS, "Origin": "https://evil.example"},
            json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
        )
        assert blocked.status_code == 403


def test_render_origin_is_accepted(http_env, monkeypatch):
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "free-seo-mcp.onrender.com")
    origin = "https://free-seo-mcp.onrender.com"
    with TestClient(create_app()) as client:
        preflight = client.options(
            "/mcp",
            headers={
                "Host": "free-seo-mcp.onrender.com",
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
            },
        )
        assert preflight.headers.get("access-control-allow-origin") == origin


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_http_lists_keyless_tools_without_api_keys(http_env, monkeypatch):
    """A live HTTP process answers initialize + tools/list with no Bing key."""
    import uvicorn

    port = _free_port()
    monkeypatch.setenv("PORT", str(port))
    app = create_app()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.time() + 10
        while time.time() < deadline:
            try:
                response = httpx.get(f"http://127.0.0.1:{port}/health", timeout=0.5)
                if response.status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.05)
        else:
            raise AssertionError("HTTP MCP server did not become ready")

        async def _list_tools():
            async with Client(f"http://127.0.0.1:{port}/mcp") as client:
                result = await client.list_tools()
                return {tool.name for tool in result.tools}

        import anyio

        names = anyio.run(_list_tools)
        assert EXPECTED_TOOLS <= names
        assert "suggest" in names
        assert "trends_compare" in names
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def test_initialize_accepts_chatgpt_origin(http_env):
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "0"},
        },
    }
    with TestClient(create_app()) as client:
        response = client.post(
            "/mcp",
            headers={**MCP_HEADERS, "Origin": CHATGPT_ORIGIN},
            content=json.dumps(payload),
        )
        assert response.status_code == 200
        assert response.headers.get("access-control-allow-origin") == CHATGPT_ORIGIN
        body = response.json()
        assert body["result"]["serverInfo"]["name"] == "free-seo"
