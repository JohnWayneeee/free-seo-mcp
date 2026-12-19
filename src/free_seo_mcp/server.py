"""free-seo-mcp entry point: builds the server and registers every tool module."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError
from pydantic import ValidationError

from .cache import DiskCache
from .config import Settings
from .http import PoliteClient
from .sources.bing_webmaster import BingError
from .sources.gsc import GscError
from .sources.trends import TrendsError
from .state import AppState
from .tools import autocomplete, bing, gsc, reddit, site, storage, trends

logger = logging.getLogger(__name__)

# httpx logs every request URL at INFO, and Bing's URL carries the API key.
logging.getLogger("httpx").setLevel(logging.WARNING)


def explain(exc: BaseException | None) -> str | None:
    """A client-safe reason for a failure we understand, or None to keep the SDK's generic one.

    Source errors carry messages written for the user (and never the key). Validation errors
    name the fields and pydantic's reason only: the rejected values stay on the server.
    """
    if isinstance(exc, BingError | TrendsError | GscError):
        return str(exc)
    if isinstance(exc, ValidationError):
        problems = "; ".join(
            f"{'.'.join(str(p) for p in err['loc']) or '(root)'}: {err['msg']}"
            for err in exc.errors(include_url=False, include_input=False)
        )
        return f"the data source returned data this server could not read ({problems})."
    return None


class FreeSeoServer(MCPServer):
    """MCPServer that tells the client why a tool failed when the reason is safe to share.

    The SDK turns every exception other than ToolError into a bare "Error executing tool
    <name>" and keeps the reason in the server log, which left users guessing.
    """

    async def call_tool(
        self, name: str, arguments: dict[str, Any], context: Context | None = None
    ) -> Any:
        try:
            return await super().call_tool(name, arguments, context)
        except UnexpectedToolError as exc:
            reason = explain(exc.__cause__)
            if reason is None:
                raise
            logger.error("Tool %r failed", name, exc_info=exc.__cause__)
            raise ToolError(f"Error executing tool {name}: {reason}") from exc.__cause__


@asynccontextmanager
async def lifespan(_server: MCPServer) -> AsyncIterator[AppState]:
    settings = Settings.from_env()
    http = PoliteClient(settings.min_delay, settings.proxy)
    cache = DiskCache(settings.data_dir / ".cache" / "cache.sqlite", settings.cache_ttl_days)
    try:
        yield AppState(settings=settings, http=http, cache=cache)
    finally:
        await http.aclose()
        cache.close()


def build_server() -> MCPServer:
    mcp = FreeSeoServer("free-seo", lifespan=lifespan)
    for module in (autocomplete, trends, bing, gsc, reddit, site, storage):
        module.register(mcp)
    return mcp


mcp = build_server()


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
