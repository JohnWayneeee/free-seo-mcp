# Changelog

## Unreleased

## 0.2.0 (2026-12-19)

### Added

- Optional remote HTTP mode: `free-seo-mcp-http` serves stateless Streamable HTTP at `/mcp`,
  binds `0.0.0.0`, and honours `PORT` (default `8000`). Local stdio (`free-seo-mcp`) is unchanged.
- Origin and CORS allowlist for `https://chatgpt.com`, the host's own URL
  (`RENDER_EXTERNAL_URL` / `RENDER_EXTERNAL_HOSTNAME` / `FREE_SEO_PUBLIC_URL`), and extra
  origins in `FREE_SEO_ALLOWED_ORIGINS`.
- HTTP mode stores cache and keyword CSVs under `/tmp/free-seo` when `FREE_SEO_DATA_DIR` is unset,
  which suits ephemeral disks such as Render.
- `render.yaml` blueprint for a free-tier Render web service.
- GitHub Actions CI runs `ruff check`, `ruff format --check` and `uv run pytest` on pull
  requests and pushes to `main`.
- Optional Google Search Console tools: `gsc_query` pages Search Analytics past the 1,000-row
  UI limit, and `gsc_striking_distance` groups page-2 queries by URL. Credentials come from
  `FREE_SEO_GSC_CREDENTIALS` (file path or raw JSON) or `GOOGLE_APPLICATION_CREDENTIALS`.
  Keyless tools stay available when those variables are unset.
- Keyless `expand_bofu` tool: Google autocomplete expansion with high-intent modifiers
  (`vs`, `alternative`, `pricing`, `review`, `best ... for`) in the languages the server
  already supports.

### Fixed

- Restored `ruff check` and `ruff format --check` in GitHub Actions CI.
- `README.ru.md` now links to `README.md#installation` after the English heading rename.
- `bing_keyword` no longer fails on phrases Bing has no data for. Bing answers those with
  `"Query": null`; the tool now returns the phrase you asked for with 0 impressions. Results
  cached by 0.1.0 with a null query work too.
- `bing_related_keywords` drops rows without a phrase, and `bing_keyword_history` skips rows
  without a date, instead of failing. A `null` response from either returns an empty list.
- `estimate_volumes` adds a note when Bing has no impressions for the anchor, instead of
  only saying there is no absolute base.

### Changed

- Tool failures now say what went wrong. Bing and Google Trends errors, and data a source
  returned in an unexpected shape, reach the client with their reason (field names only,
  never the values) instead of a bare "Error executing tool <name>".
- Bing errors include Bing's own message when it sends one, and network failures name the
  error type. The API key is removed from every error message.
- The `httpx` logger is set to WARNING, because its INFO request log printed the Bing API
  key as part of the URL.

## 0.1.0

First release: autocomplete (Google, YouTube, Bing, DuckDuckGo) with scoring, Google Trends,
Bing Webmaster keyword data, anchor-based volume estimates, Reddit search, sitemap and page
outline tools, CSV keyword store, `keyword_research_workflow` prompt.
