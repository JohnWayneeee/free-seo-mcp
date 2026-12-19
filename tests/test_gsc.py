import json
from datetime import date

import httpx
import pytest
import respx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client

from free_seo_mcp.server import build_server
from free_seo_mcp.sources import gsc

TOKEN_URI = gsc.TOKEN_URI
SITE = "https://example.com/"
QUERY_URL = gsc.API_BASE + "https%3A%2F%2Fexample.com%2F/searchAnalytics/query"
SECRET_MARK = "SECRETPRIVATEKEYMATERIAL"


def _pem() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()


@pytest.fixture(scope="module")
def service_account():
    return {
        "type": "service_account",
        "client_email": "seo@example.iam.gserviceaccount.com",
        "private_key": _pem(),
        "private_key_id": SECRET_MARK,
        "token_uri": TOKEN_URI,
    }


@pytest.fixture
async def gsc_client(data_dir, monkeypatch, service_account):
    monkeypatch.setenv("FREE_SEO_GSC_CREDENTIALS", json.dumps(service_account))
    gsc._token_cache.clear()
    async with Client(build_server(), raise_exceptions=True) as client:
        yield client
    gsc._token_cache.clear()


async def error_text(client, name, args):
    result = await client.call_tool(name, args)
    assert result.is_error
    return result.content[0].text


def _row(query: str, clicks: int = 1, impressions: int = 10, position: float = 4.0, page: str = ""):
    keys = [query] if not page else [query, page]
    return {
        "keys": keys,
        "clicks": clicks,
        "impressions": impressions,
        "ctr": clicks / impressions if impressions else 0,
        "position": position,
    }


def test_default_dates_cover_28_days():
    start, end = gsc.default_dates(date(2026, 3, 28))
    assert (start, end) == ("2026-03-01", "2026-03-28")


def test_load_credentials_from_file(tmp_path, service_account):
    path = tmp_path / "gsc.json"
    path.write_text(json.dumps(service_account), encoding="utf-8")
    loaded = gsc.load_credentials(str(path))
    assert loaded["client_email"] == service_account["client_email"]


def test_load_credentials_from_raw_json(service_account):
    loaded = gsc.load_credentials(json.dumps(service_account))
    assert loaded["client_email"] == service_account["client_email"]


@pytest.mark.anyio
async def test_missing_credentials_explain_setup(client):
    text = await error_text(client, "gsc_query", {"site_url": SITE})
    assert "FREE_SEO_GSC_CREDENTIALS" in text
    assert SECRET_MARK not in text


@pytest.mark.anyio
async def test_google_application_credentials_fallback(
    data_dir, monkeypatch, service_account, tmp_path
):
    path = tmp_path / "adc.json"
    path.write_text(json.dumps(service_account), encoding="utf-8")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(path))
    gsc._token_cache.clear()
    with respx.mock:
        respx.post(TOKEN_URI).mock(
            return_value=httpx.Response(200, json={"access_token": "tok-1", "expires_in": 3600})
        )
        respx.post(QUERY_URL).mock(return_value=httpx.Response(200, json={"rows": [_row("shoes")]}))
        async with Client(build_server(), raise_exceptions=True) as client:
            result = await client.call_tool("gsc_query", {"site_url": SITE, "max_rows": 10})
    assert not result.is_error, result.content[0].text
    assert result.structured_content["rows"][0]["query"] == "shoes"


@pytest.mark.anyio
@respx.mock
async def test_gsc_query_paginates_past_1000_rows(gsc_client, monkeypatch):
    monkeypatch.setattr(gsc, "PAGE_SIZE", 1000)
    token = respx.post(TOKEN_URI).mock(
        return_value=httpx.Response(200, json={"access_token": "tok-live", "expires_in": 3600})
    )
    query = respx.post(QUERY_URL).mock(
        side_effect=[
            httpx.Response(200, json={"rows": [_row(f"q{i}") for i in range(1000)]}),
            httpx.Response(200, json={"rows": [_row(f"q{i}") for i in range(1000, 1200)]}),
        ]
    )
    result = await gsc_client.call_tool(
        "gsc_query",
        {
            "site_url": SITE,
            "start_date": "2026-03-01",
            "end_date": "2026-03-28",
            "dimensions": ["query"],
            "max_rows": 2000,
        },
    )
    assert not result.is_error, result.content[0].text
    data = result.structured_content
    assert data["row_count"] == 1200
    assert data["rows"][0]["query"] == "q0"
    assert data["rows"][-1]["query"] == "q1199"
    first = json.loads(query.calls[0].request.content)
    second = json.loads(query.calls[1].request.content)
    assert first["rowLimit"] == 1000 and first["startRow"] == 0
    assert second["startRow"] == 1000
    assert token.call_count == 1
    await gsc_client.call_tool(
        "gsc_query",
        {
            "site_url": SITE,
            "start_date": "2026-03-01",
            "end_date": "2026-03-28",
            "dimensions": ["query"],
            "max_rows": 2000,
        },
    )
    assert query.call_count == 2  # second tool call served from cache


@pytest.mark.anyio
@respx.mock
async def test_gsc_striking_distance_filters_and_groups(gsc_client):
    respx.post(TOKEN_URI).mock(
        return_value=httpx.Response(200, json={"access_token": "tok-live", "expires_in": 3600})
    )
    respx.post(QUERY_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "rows": [
                    _row(
                        "page one winner",
                        impressions=900,
                        position=3.2,
                        page="https://example.com/a",
                    ),
                    _row(
                        "almost ranking",
                        impressions=400,
                        position=12.4,
                        page="https://example.com/a",
                    ),
                    _row(
                        "also close", impressions=800, position=18.0, page="https://example.com/a"
                    ),
                    _row("other page", impressions=50, position=22.0, page="https://example.com/b"),
                    _row("too deep", impressions=700, position=41.0, page="https://example.com/b"),
                    _row("too rare", impressions=2, position=15.0, page="https://example.com/b"),
                ]
            },
        )
    )
    result = await gsc_client.call_tool(
        "gsc_striking_distance",
        {
            "site_url": SITE,
            "min_impressions": 10,
            "start_date": "2026-03-01",
            "end_date": "2026-03-28",
        },
    )
    assert not result.is_error, result.content[0].text
    pages = result.structured_content["pages"]
    assert [page["page"] for page in pages] == ["https://example.com/a", "https://example.com/b"]
    assert [item["query"] for item in pages[0]["queries"]] == ["also close", "almost ranking"]
    assert pages[0]["impressions"] == 1200
    assert [item["query"] for item in pages[1]["queries"]] == ["other page"]


@pytest.mark.anyio
@respx.mock
async def test_gsc_api_error_hides_secrets(gsc_client, service_account):
    respx.post(TOKEN_URI).mock(
        return_value=httpx.Response(
            200, json={"access_token": "tok-secret-value", "expires_in": 3600}
        )
    )
    respx.post(QUERY_URL).mock(
        return_value=httpx.Response(
            403,
            json={"error": {"message": "forbidden tok-secret-value " + SECRET_MARK}},
        )
    )
    text = await error_text(gsc_client, "gsc_query", {"site_url": SITE})
    assert "403" in text
    assert "tok-secret-value" not in text
    assert SECRET_MARK not in text
    assert service_account["private_key"] not in text
    assert "BEGIN PRIVATE KEY" not in text


@pytest.mark.anyio
@respx.mock
async def test_gsc_network_error_hides_token(gsc_client):
    respx.post(TOKEN_URI).mock(
        return_value=httpx.Response(
            200, json={"access_token": "tok-secret-value", "expires_in": 3600}
        )
    )
    respx.post(QUERY_URL).mock(side_effect=httpx.ConnectError("failed tok-secret-value"))
    text = await error_text(gsc_client, "gsc_query", {"site_url": SITE})
    assert "ConnectError" in text
    assert "tok-secret-value" not in text
