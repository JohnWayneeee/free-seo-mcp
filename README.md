# free-seo-mcp: free keyword research MCP server

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![MCP](https://img.shields.io/badge/MCP-server-purple.svg)](https://modelcontextprotocol.io)

Keyword research for Claude, Cursor and any MCP client, with a $0 budget. You get search
suggestions, Google Trends, real Bing search volume, Reddit threads and competitor sitemaps in
one server. No Ahrefs, Semrush or DataForSEO subscription.

[Русская версия](README.ru.md)

## What you can ask your agent

> Expand "running shoes" in English and Spanish, estimate volumes against "trail running shoes",
> split them into high/mid/low and save to project `shoes`.

> Pull every URL from the competitor's sitemap and outline their top 10 pages.

> Find Reddit threads where people complain about running shoes and list their exact words.

## Why it exists

Google shows exact search volume only to advertisers who spend money. Paid SEO tools resell
estimates of that number. free-seo-mcp builds its own estimate from free sources:

| Source | What you get |
|---|---|
| Google, YouTube, Bing, DuckDuckGo autocomplete | Phrases people type, scored by position and repeat count |
| Google Trends | Relative demand, rising queries, demand by country |
| Bing Webmaster API | Real weekly impressions (free API key) |
| Google Search Console | Your own queries, pages, clicks and striking-distance keywords (optional service account) |
| Reddit | Buyer language, questions, objections |
| Competitor sites | Sitemap URLs, title, description, h1 to h3 |

`estimate_volumes` compares each keyword with one anchor in Google Trends. It gives the anchor an
absolute number: your own figure, or Bing impressions times a multiplier. Each keyword comes back
with an estimated monthly volume, a high/mid/low tier, a confidence level and the method used.

## Tools

| Tool | Purpose |
|---|---|
| `suggest` | Autocomplete from one engine, with positions |
| `expand_alphabet` | Seed plus each letter of the alphabet, scored |
| `expand_questions` | Question prefixes per language (how, why, what is...) |
| `expand_bofu` | High-intent modifiers: vs, alternative, pricing, review, best ... for |
| `expand_multilingual` | One seed across several `hl:gl` locales |
| `trends_compare` | Up to 5 keywords on one 0 to 100 scale |
| `trends_related` | Top and rising related queries |
| `trends_by_region` | Demand by country or region |
| `bing_keyword` | Bing impressions for a period |
| `bing_related_keywords` | Related keywords with impressions |
| `bing_keyword_history` | Weekly impression series |
| `gsc_query` | Search Console rows, paged past the 1,000-row UI limit |
| `gsc_striking_distance` | Page-2 queries grouped by URL and ordered by impressions |
| `estimate_volumes` | Volume estimate and tier for a keyword list |
| `reddit_search` | Threads with score, comment count and snippet |
| `sitemap_urls` | Every URL from a site's sitemaps |
| `page_outline` | Title, meta description, headings, word count |
| `keywords_save`, `keywords_load` | CSV keyword store per project and language |

The `keyword_research_workflow` prompt walks the agent through seeds, expansion, estimates,
clusters and saving.

Languages with built-in alphabets and question prefixes: English, Russian, Spanish, Portuguese,
German, French, Italian. Any other `hl:gl` pair works for autocomplete and Trends.

## Installation

Two ways to run the same tools:

1. **Local** — Cursor, Claude Desktop, Claude Code and other desktop MCP clients (stdio).
2. **Deploy to Render** — a public HTTPS URL that ChatGPT and other remote MCP clients can call.

### Local (Cursor, Claude Desktop, Claude Code)

Install [uv](https://docs.astral.sh/uv/), then:

```bash
git clone https://github.com/JohnWayneeee/free-seo-mcp.git
cd free-seo-mcp
uv sync
```

**Claude Code**

```bash
claude mcp add free-seo -- uv run --directory /path/to/free-seo-mcp free-seo-mcp
```

**Claude Desktop, Cursor, Windsurf**

```json
{
  "mcpServers": {
    "free-seo": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/free-seo-mcp", "free-seo-mcp"],
      "env": { "FREE_SEO_DATA_DIR": "/path/to/seo-data" }
    }
  }
}
```

### Deploy to Render (for ChatGPT / remote MCP)

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/JohnWayneeee/free-seo-mcp)

1. Click **Deploy to Render** and create the free web service from this repository. The blueprint in `render.yaml` installs the project with `uv` and starts `free-seo-mcp-http`.
2. Wait until the service is live. Copy its URL, for example `https://free-seo-mcp.onrender.com`.
3. In ChatGPT on the web, open **Plugins**, choose **Add custom MCP server**, and set the server URL to `https://<your-service>.onrender.com/mcp` with no authentication.
4. Autocomplete and Trends work with no API keys. Add `FREE_SEO_BING_API_KEY` in the Render dashboard only if you want Bing impression tools.

You can also start the remote server yourself:

```bash
uv run free-seo-mcp-http
```

It binds `0.0.0.0` and reads `PORT` (default `8000`). The MCP endpoint is `/mcp`. Google Trends may rate-limit (HTTP 429) cloud IPs more often than a home connection; you host your own instance, so those limits apply to that host.

The public URL has no login. Anyone who knows it can call the tools.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `FREE_SEO_BING_API_KEY` | none | Turns on Bing tools and Bing-based estimates |
| `FREE_SEO_GSC_CREDENTIALS` | none | Service-account JSON path or raw JSON for Search Console tools |
| `GOOGLE_APPLICATION_CREDENTIALS` | none | Fallback path to the same Search Console JSON key |
| `FREE_SEO_DATA_DIR` | `./seo-data` locally; `/tmp/free-seo` in HTTP mode | Keyword CSVs and cache |
| `FREE_SEO_MIN_DELAY` | `0.4` | Seconds between requests to one host |
| `FREE_SEO_PROXY` | none | HTTP(S) proxy for every request |
| `FREE_SEO_CACHE_TTL_DAYS` | `7` | Cache lifetime |
| `PORT` | `8000` | Listen port for `free-seo-mcp-http` |
| `FREE_SEO_ALLOWED_ORIGINS` | none | Extra browser origins, comma-separated |
| `FREE_SEO_PUBLIC_URL` | none | Public `https://` origin of this server, if the host does not set Render URL vars |

Get a Bing key: sign in to Bing Webmaster Tools, add and verify your site, open Settings, then
API access, and generate a key.

Search Console is optional. Create a Google Cloud service account, enable the Search Console API,
download the JSON key, and add the service-account email as a user on the property. Autocomplete,
Trends and the other keyless tools keep working when this variable is unset.

## Limits

- Trust the tiers more than the exact numbers.
- Google Trends rounds rare keywords to 0. The server reports them as "below 1% of the anchor".
- Autocomplete, Trends and Reddit use unofficial endpoints with rate limits. The server waits
  between requests, backs off on HTTP 429 and caches results on disk. It does not solve CAPTCHAs.
- Reddit returns 403 to some networks. Set `FREE_SEO_PROXY` if you hit it.

## Development

```bash
uv run ruff check && uv run ruff format --check
uv run pytest -q          # offline, mocked
uv run pytest -m live     # real endpoints
```

Pull requests welcome. New autocomplete engines and language packs are the easiest place to start.

## License

MIT

---

☕ Saved you a keyword tool subscription? [Buy me a coffee](https://buymeacoffee.com/JohnWayne) or star the repo.
