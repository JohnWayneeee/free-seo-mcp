# Changelog

## Unreleased

### Fixed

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
