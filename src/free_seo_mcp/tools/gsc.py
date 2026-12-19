"""Tools: Google Search Console query export and striking-distance keywords."""

from typing import Annotated

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from ..sources import gsc
from ..state import AppState

READ_ONLY = {"read_only_hint": True, "idempotent_hint": True, "open_world_hint": True}
KEY_NOTE = (
    " Needs FREE_SEO_GSC_CREDENTIALS (service-account JSON path or raw JSON) "
    "or GOOGLE_APPLICATION_CREDENTIALS."
)

SiteUrl = Annotated[
    str,
    Field(
        description=(
            "Search Console property, e.g. 'https://example.com/' or 'sc-domain:example.com'."
        )
    ),
]
Dimensions = Annotated[
    list[str],
    Field(description="Group by these dimensions: query, page, country, device, date."),
]


class GscRow(BaseModel):
    query: str | None = None
    page: str | None = None
    country: str | None = None
    device: str | None = None
    date: str | None = None
    clicks: int
    impressions: int
    ctr: float
    position: float


class GscQueryResult(BaseModel):
    site_url: str
    start_date: str
    end_date: str
    dimensions: list[str]
    row_count: int
    rows: list[GscRow]


class StrikingQuery(BaseModel):
    query: str
    clicks: int
    impressions: int
    ctr: float
    position: float


class StrikingPage(BaseModel):
    page: str
    impressions: int
    queries: list[StrikingQuery]


class GscStrikingResult(BaseModel):
    site_url: str
    start_date: str
    end_date: str
    min_position: float
    max_position: float
    min_impressions: int
    pages: list[StrikingPage]


def _state(ctx: Context) -> AppState:
    return ctx.request_context.lifespan_context


async def _cached_query(state: AppState, **params):
    key = state.cache.key("gsc.query", **params)
    hit = state.cache.get(key)
    if hit is not None:
        return hit
    try:
        rows = await gsc.query_search_analytics(
            state.http, state.settings.gsc_credentials, **params
        )
    except gsc.GscError as exc:
        raise ToolError(str(exc)) from exc
    flat = [gsc.flatten_row(row, params["dimensions"]) for row in rows]
    state.cache.set(key, flat)
    return flat


def register(mcp: MCPServer) -> None:
    @mcp.tool(
        description=(
            "Export Google Search Console Search Analytics rows for a property. Pages past the "
            "1,000-row UI limit (up to 25,000 rows per request) up to max_rows." + KEY_NOTE
        ),
        annotations=ToolAnnotations(title="Search Console: query", **READ_ONLY),
    )
    async def gsc_query(
        site_url: SiteUrl,
        ctx: Context,
        start_date: str | None = None,
        end_date: str | None = None,
        dimensions: Dimensions | None = None,
        max_rows: Annotated[int, Field(ge=1, le=gsc.HARD_MAX_ROWS)] = gsc.DEFAULT_MAX_ROWS,
        search_type: str = "web",
    ) -> GscQueryResult:
        default_start, default_end = gsc.default_dates()
        start = start_date or default_start
        end = end_date or default_end
        dims = dimensions or ["query"]
        rows = await _cached_query(
            _state(ctx),
            site_url=site_url,
            start_date=start,
            end_date=end,
            dimensions=dims,
            max_rows=max_rows,
            search_type=search_type,
        )
        return GscQueryResult(
            site_url=site_url,
            start_date=start,
            end_date=end,
            dimensions=dims,
            row_count=len(rows),
            rows=[GscRow(**row) for row in rows],
        )

    @mcp.tool(
        description=(
            "Find striking-distance queries: Search Console query+page rows whose average "
            "position is on page 2 or nearby (default 10 to 30), grouped by page and ordered "
            "by impressions." + KEY_NOTE
        ),
        annotations=ToolAnnotations(title="Search Console: striking distance", **READ_ONLY),
    )
    async def gsc_striking_distance(
        site_url: SiteUrl,
        ctx: Context,
        start_date: str | None = None,
        end_date: str | None = None,
        min_position: Annotated[float, Field(ge=1, le=100)] = 10.0,
        max_position: Annotated[float, Field(ge=1, le=100)] = 30.0,
        min_impressions: Annotated[int, Field(ge=0)] = 1,
        max_rows: Annotated[int, Field(ge=1, le=gsc.HARD_MAX_ROWS)] = 25_000,
        search_type: str = "web",
    ) -> GscStrikingResult:
        if min_position > max_position:
            raise ToolError("min_position must be less than or equal to max_position.")
        default_start, default_end = gsc.default_dates()
        start = start_date or default_start
        end = end_date or default_end
        rows = await _cached_query(
            _state(ctx),
            site_url=site_url,
            start_date=start,
            end_date=end,
            dimensions=["query", "page"],
            max_rows=max_rows,
            search_type=search_type,
        )
        grouped: dict[str, list[StrikingQuery]] = {}
        for row in rows:
            position = float(row.get("position") or 0)
            impressions = int(row.get("impressions") or 0)
            query = str(row.get("query") or "")
            page = str(row.get("page") or "")
            if not query or not page:
                continue
            if position < min_position or position > max_position:
                continue
            if impressions < min_impressions:
                continue
            grouped.setdefault(page, []).append(
                StrikingQuery(
                    query=query,
                    clicks=int(row.get("clicks") or 0),
                    impressions=impressions,
                    ctr=float(row.get("ctr") or 0),
                    position=position,
                )
            )
        pages = []
        for page, queries in grouped.items():
            queries.sort(key=lambda item: item.impressions, reverse=True)
            pages.append(
                StrikingPage(
                    page=page,
                    impressions=sum(item.impressions for item in queries),
                    queries=queries,
                )
            )
        pages.sort(key=lambda item: item.impressions, reverse=True)
        return GscStrikingResult(
            site_url=site_url,
            start_date=start,
            end_date=end,
            min_position=min_position,
            max_position=max_position,
            min_impressions=min_impressions,
            pages=pages,
        )
