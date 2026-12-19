"""Google Search Console Search Analytics (optional service-account credentials).

The Search Console UI stops at 1,000 rows. The API accepts up to 25,000 rows per request
and pages further with startRow. Tokens and private keys never appear in error messages.
"""

from __future__ import annotations

import base64
import json
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

from ..http import PoliteClient

SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
TOKEN_URI = "https://oauth2.googleapis.com/token"
API_BASE = "https://www.googleapis.com/webmasters/v3/sites/"
PAGE_SIZE = 25_000
DEFAULT_MAX_ROWS = 5_000
HARD_MAX_ROWS = 100_000

MISSING_CREDENTIALS = (
    "Google Search Console credentials are not configured. Create a Google Cloud service "
    "account, download its JSON key, add the service-account email as a user on the Search "
    "Console property, then set FREE_SEO_GSC_CREDENTIALS to the file path or the raw JSON. "
    "GOOGLE_APPLICATION_CREDENTIALS is accepted as a fallback."
)

_token_cache: dict[str, tuple[str, float]] = {}


class GscError(RuntimeError):
    pass


def default_dates(today: date | None = None) -> tuple[str, str]:
    end = today or datetime.now(UTC).date()
    start = end - timedelta(days=27)
    return start.isoformat(), end.isoformat()


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _redact(text: str, secrets: list[str]) -> str:
    cleaned = text
    for secret in secrets:
        if secret:
            cleaned = cleaned.replace(secret, "***")
    return cleaned


def load_credentials(raw: str | None) -> dict[str, Any]:
    if not raw:
        raise GscError(MISSING_CREDENTIALS)
    text = raw.strip()
    if text.startswith("{"):
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise GscError("Search Console credentials are not valid JSON.") from exc
    else:
        path = Path(text).expanduser()
        if not path.is_file():
            raise GscError(
                "Search Console credentials file was not found. Set FREE_SEO_GSC_CREDENTIALS "
                "to a service-account JSON path or the raw JSON string."
            )
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise GscError("Search Console credentials file could not be read as JSON.") from exc
    if not isinstance(data, dict):
        raise GscError("Search Console credentials must be a Google service-account JSON object.")
    if data.get("type") not in (None, "service_account"):
        raise GscError("Search Console credentials must be a Google service-account JSON key.")
    if not data.get("client_email") or not data.get("private_key"):
        raise GscError(
            "Search Console credentials are missing client_email or private_key. "
            "Use the JSON key downloaded for the service account."
        )
    return data


def _secrets(creds: dict[str, Any], token: str | None = None) -> list[str]:
    values = [
        str(creds.get("private_key") or ""),
        str(creds.get("private_key_id") or ""),
        token or "",
    ]
    return [v for v in values if v]


def _sign_jwt(creds: dict[str, Any]) -> str:
    now = int(time.time())
    header = _b64url(json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode())
    claims = _b64url(
        json.dumps(
            {
                "iss": creds["client_email"],
                "scope": SCOPE,
                "aud": creds.get("token_uri") or TOKEN_URI,
                "iat": now,
                "exp": now + 3600,
            },
            separators=(",", ":"),
        ).encode()
    )
    unsigned = f"{header}.{claims}"
    try:
        key = serialization.load_pem_private_key(str(creds["private_key"]).encode(), password=None)
        signature = key.sign(unsigned.encode(), padding.PKCS1v15(), hashes.SHA256())
    except (ValueError, TypeError) as exc:
        raise GscError("Search Console private key could not be read.") from exc
    return f"{unsigned}.{_b64url(signature)}"


async def access_token(http: PoliteClient, creds: dict[str, Any]) -> str:
    cache_key = str(creds.get("client_email"))
    cached = _token_cache.get(cache_key)
    if cached and cached[1] > time.time() + 60:
        return cached[0]
    token_uri = str(creds.get("token_uri") or TOKEN_URI)
    assertion = _sign_jwt(creds)
    try:
        resp = await http.post(
            token_uri,
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": assertion,
            },
        )
    except httpx.HTTPError as exc:
        raise GscError(
            _redact(
                f"Google token request failed ({type(exc).__name__}).",
                _secrets(creds, assertion),
            )
        ) from exc
    if resp.status_code >= 400:
        raise GscError(
            "Google rejected the Search Console service-account credentials "
            f"(HTTP {resp.status_code}). Check the JSON key and that the Search Console API "
            "is enabled."
        )
    try:
        body = resp.json()
    except ValueError as exc:
        raise GscError("Google token endpoint returned a non-JSON response.") from exc
    token = body.get("access_token") if isinstance(body, dict) else None
    if not isinstance(token, str) or not token:
        raise GscError("Google token endpoint did not return an access token.")
    expires_in = body.get("expires_in", 3600)
    try:
        ttl = float(expires_in)
    except (TypeError, ValueError):
        ttl = 3600
    _token_cache[cache_key] = (token, time.time() + ttl)
    return token


def _api_message(resp: httpx.Response) -> str:
    try:
        body = resp.json()
    except ValueError:
        return ""
    if not isinstance(body, dict):
        return ""
    err = body.get("error")
    if isinstance(err, dict):
        message = err.get("message")
        if isinstance(message, str) and message:
            return f" Google says: {message}"
    message = body.get("message")
    return f" Google says: {message}" if isinstance(message, str) and message else ""


def _rows(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        return []
    rows = payload.get("rows") or []
    return [row for row in rows if isinstance(row, dict)]


async def query_search_analytics(
    http: PoliteClient,
    credentials: str | None,
    site_url: str,
    start_date: str,
    end_date: str,
    dimensions: list[str],
    max_rows: int = DEFAULT_MAX_ROWS,
    search_type: str = "web",
) -> list[dict[str, Any]]:
    creds = load_credentials(credentials)
    token = await access_token(http, creds)
    cap = max(1, min(int(max_rows), HARD_MAX_ROWS))
    collected: list[dict[str, Any]] = []
    start_row = 0
    url = API_BASE + quote(site_url, safe="") + "/searchAnalytics/query"
    headers = {"Authorization": f"Bearer {token}"}
    secrets = _secrets(creds, token)
    while len(collected) < cap:
        row_limit = min(PAGE_SIZE, cap - len(collected))
        body = {
            "startDate": start_date,
            "endDate": end_date,
            "dimensions": dimensions,
            "rowLimit": row_limit,
            "startRow": start_row,
            "type": search_type,
        }
        try:
            resp = await http.post(url, json=body, headers=headers)
        except httpx.HTTPError as exc:
            raise GscError(
                _redact(
                    f"Search Console request failed ({type(exc).__name__}).",
                    secrets,
                )
            ) from exc
        if resp.status_code in (401, 403):
            raise GscError(
                _redact(
                    f"Search Console rejected the request (HTTP {resp.status_code})."
                    f"{_api_message(resp)} Check that the service account is a user on "
                    f"{site_url} and that FREE_SEO_GSC_CREDENTIALS is valid.",
                    secrets,
                )
            )
        if resp.status_code >= 400:
            raise GscError(
                _redact(
                    f"Search Console API error: HTTP {resp.status_code}.{_api_message(resp)}",
                    secrets,
                )
            )
        try:
            payload = resp.json()
        except ValueError as exc:
            raise GscError("Search Console returned a non-JSON response.") from exc
        page = _rows(payload)
        collected.extend(page)
        if len(page) < row_limit:
            break
        start_row += len(page)
    return collected[:cap]


def flatten_row(row: dict[str, Any], dimensions: list[str]) -> dict[str, Any]:
    keys = row.get("keys") if isinstance(row.get("keys"), list) else []
    out: dict[str, Any] = {
        dim: (keys[i] if i < len(keys) else "") for i, dim in enumerate(dimensions)
    }
    out["clicks"] = int(row.get("clicks") or 0)
    out["impressions"] = int(row.get("impressions") or 0)
    out["ctr"] = float(row.get("ctr") or 0)
    out["position"] = float(row.get("position") or 0)
    return out
