# Harr — public URL fallback with `ctx_url_read`

Load this reference only when the configured Harr web search/read route or the
host's native webfetch is unavailable or insufficient for a specific public URL.

Prefer configured Harr routes first (`websearch`/`webreader` when enabled, then
native webfetch). `ctx_url_read` is a read-only LeanCTX fallback for public
HTTP(S) pages, PDFs, RSS/Atom feeds, and YouTube transcripts. It is SSRF-guarded
and must not be used to reach private/internal endpoints.

Under Harr strict-workspace mode invoke it through the host's advertised
`ctx_call` route:

- OpenCode: `lean-ctx_ctx_call({name: "ctx_url_read", arguments: {...}})`
- ZCode: `mcp__lean-ctx__ctx_call({name: "ctx_url_read", arguments: {...}})`
- Codex: `ctx_call({name: "ctx_url_read", arguments: {...}})`

## Arguments

- `url` (required): exact `http://` or `https://` URL.
- `mode`: `auto` (default; best per content type), `markdown`, `text`, `links`,
  `facts`, `quotes`, or `transcript`.
- `query`: focus topic; boosts extraction for `facts` / `quotes`.
- `max_tokens`: token budget (default 6000; clamped 200-50000).
- `max_items`: max claims/items for `facts` / `quotes` (clamped 1-100).
- `timeout_secs`: timeout (default 20; clamped 1-60).

Behavior:
- pages -> compressed Markdown (GFM tables preserved);
- PDFs -> text;
- RSS/Atom -> dated items;
- YouTube -> transcript;
- GitHub `blob`/`raw` URLs auto-resolve to raw file content;
- `facts`/`quotes` return claims with confidence + source citation;
- output is compressed with token-savings accounting.

## Examples

```json
{"name": "ctx_url_read", "arguments": {"url": "https://example.com/report.pdf", "mode": "auto", "query": "safety limits", "max_tokens": 4000}}
```

```json
{"name": "ctx_url_read", "arguments": {"url": "https://example.com/article", "mode": "quotes", "query": "API deprecation", "max_items": 5}}
```

## Stop conditions

- Harr webreader/native webfetch already answered the request: stop; do not
  duplicate the fetch.
- Keep URLs exact and targeted; do not crawl link lists or repeat the same read.
- Do not use it for private/internal endpoints, authenticated systems that need
  Harr MCP routes, or to bypass permissions.
