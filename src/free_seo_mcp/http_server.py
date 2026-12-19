"""Remote Streamable HTTP entrypoint for ChatGPT and other cloud MCP clients.

Local stdio stays in ``server.main``. This module binds ``0.0.0.0``, honours ``PORT``,
and serves a stateless ``/mcp`` endpoint with an Origin/CORS allowlist.
"""

from __future__ import annotations

import logging
import os
from urllib.parse import urlparse

from mcp.server.transport_security import TransportSecuritySettings
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from .server import build_server

logger = logging.getLogger(__name__)

CHATGPT_ORIGIN = "https://chatgpt.com"
DEFAULT_HTTP_DATA_DIR = "/tmp/free-seo"
DEFAULT_PORT = 8000
MCP_CORS_HEADERS = [
    "Authorization",
    "Content-Type",
    "Last-Event-ID",
    "Mcp-Method",
    "Mcp-Name",
    "Mcp-Protocol-Version",
    "Mcp-Session-Id",
]
LOCAL_HOSTS = [
    "127.0.0.1",
    "127.0.0.1:*",
    "localhost",
    "localhost:*",
    "[::1]",
    "[::1]:*",
    "0.0.0.0",
    "0.0.0.0:*",
]
LOCAL_ORIGINS = [
    "http://127.0.0.1",
    "http://127.0.0.1:*",
    "http://localhost",
    "http://localhost:*",
    "http://[::1]",
    "http://[::1]:*",
]
LOCAL_ORIGIN_REGEX = r"http://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?"


def _split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(item for item in items if item))


def public_base_url() -> str | None:
    """HTTPS origin of this deployment, when the host publishes one."""
    explicit = os.environ.get("FREE_SEO_PUBLIC_URL") or os.environ.get("RENDER_EXTERNAL_URL")
    if explicit:
        return explicit.rstrip("/")
    hostname = os.environ.get("RENDER_EXTERNAL_HOSTNAME")
    if hostname:
        return f"https://{hostname.rstrip('/')}"
    return None


def allowed_origins() -> list[str]:
    """Browser origins permitted by CORS and MCP transport Origin checks."""
    origins = [CHATGPT_ORIGIN, *LOCAL_ORIGINS]
    base = public_base_url()
    if base:
        origins.append(base)
    origins.extend(_split_csv(os.environ.get("FREE_SEO_ALLOWED_ORIGINS")))
    return _unique(origins)


def allowed_hosts() -> list[str]:
    """Host header values accepted when DNS-rebinding protection is on."""
    hosts = list(LOCAL_HOSTS)
    base = public_base_url()
    if base:
        hostname = urlparse(base).hostname
        if hostname:
            hosts.extend([hostname, f"{hostname}:*"])
    hostname = os.environ.get("RENDER_EXTERNAL_HOSTNAME")
    if hostname:
        hosts.extend([hostname, f"{hostname}:*"])
    hosts.extend(_split_csv(os.environ.get("FREE_SEO_ALLOWED_HOSTS")))
    return _unique(hosts)


def transport_security() -> TransportSecuritySettings:
    """Reject unexpected Host/Origin headers (DNS rebinding and browser CSRF)."""
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts(),
        allowed_origins=allowed_origins(),
    )


def apply_http_defaults() -> None:
    """Use an ephemeral cache/store path when the operator did not set one."""
    os.environ.setdefault("FREE_SEO_DATA_DIR", DEFAULT_HTTP_DATA_DIR)


def listen_host() -> str:
    return os.environ.get("FREE_SEO_HOST", "0.0.0.0")


def listen_port() -> int:
    return int(os.environ.get("PORT", str(DEFAULT_PORT)))


def create_app() -> ASGIApp:
    """Build the Starlette app: ``/health`` plus stateless Streamable HTTP at ``/mcp``."""
    apply_http_defaults()
    mcp = build_server()

    @mcp.custom_route("/health", methods=["GET"])
    async def health(_request: Request) -> Response:
        return JSONResponse({"status": "ok", "transport": "streamable-http"})

    origins = allowed_origins()
    app = mcp.streamable_http_app(
        stateless_http=True,
        json_response=True,
        transport_security=transport_security(),
        host=listen_host(),
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_origin_regex=LOCAL_ORIGIN_REGEX,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=MCP_CORS_HEADERS,
        expose_headers=["Mcp-Session-Id"],
    )
    return app


def main() -> None:
    """Serve the remote MCP endpoint. Bind all interfaces and honour ``PORT``."""
    import uvicorn

    apply_http_defaults()
    host = listen_host()
    port = listen_port()
    logger.info("Starting free-seo-mcp Streamable HTTP on %s:%s/mcp", host, port)
    uvicorn.run(
        create_app(),
        host=host,
        port=port,
        proxy_headers=True,
        forwarded_allow_ips="*",
        log_level="info",
    )


if __name__ == "__main__":
    main()
