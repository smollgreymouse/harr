# LeanCTX in Harr

LeanCTX is Harr's context/repository access layer and one gateway route for downstream MCPs.

## Direct surface

Harr intentionally advertises:

- `ctx_read`
- `ctx_shell`
- `ctx_search`
- `ctx_glob`
- `ctx_tools`
- `ctx_call`

The advertised surface is intentionally minimal; memory capabilities (`ctx_knowledge`, `ctx_memory`, `ctx_session`, `ctx_summary`, `ctx_package`) are deliberately not added to `tools_enabled` and live behind `ctx_call`. The memory capabilities back the Harr `hug`/`mun` skills; follow the Harr memory workflow in the global policy and reveal detailed skill references lazily. Read-only LeanCTX graph fallbacks (`ctx_callgraph`, `ctx_impact`, `ctx_graph`, `ctx_architecture`, `ctx_repomap`) are also invoked through `ctx_call` only when CodeGraph is unavailable or insufficient; see `references/leanctx-graph.md` lazily. Public URL/PDF/RSS/YouTube fallback `ctx_url_read` is invoked through `ctx_call` only when configured Harr web routes or native webfetch are unavailable/insufficient; see `references/leanctx-url-read.md` lazily. Do not assume other LeanCTX tools are directly exposed. Use `ctx_call` for archived shell recovery, known non-editing memory capabilities, and those graph fallbacks rather than expanding the permanent MCP surface. Do not use it to discover edit/patch tools.

Editing stays outside LeanCTX; use the host's native editor.

## Primary uses

Use LeanCTX directly for:

- reading known files or exact implementation regions;
- exact-text/repository search;
- file discovery;
- shell/test commands when repository shell access is needed;
- calling downstream gateway tools when that route is selected by Harr policy.

For structural code understanding, symbol relationships, architecture, or blast radius, Harr policy chooses CodeGraph first rather than broad LeanCTX search/read.

## Gateway

Current gateway responsibilities include:

- CodeGraph fallback/compatibility route over stdio;
- GitLab MCP over Streamable HTTP.

The gateway is not the universal preferred route for every MCP. Harr's top-level routing policy decides whether a direct MCP or gateway route is primary.

## Ownership

Harr owns the LeanCTX installation, pinned version, wrapper and config. Do not run upstream `lean-ctx setup`, `lean-ctx onboard`, or `lean-ctx update` on a Harr-managed machine.
