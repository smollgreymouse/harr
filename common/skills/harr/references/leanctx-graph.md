# Harr — read-only LeanCTX graph fallbacks

Load this reference only when CodeGraph via `ctx_tools` is unavailable or insufficient
and a targeted read-only LeanCTX graph query is needed.

**CodeGraph remains FIRST** for cross-file structure, flow, relationships,
dependencies, architecture, impact, callers, and references. Do not replace that rule
or repeat the same investigation through both providers.

These capabilities are hidden behind `ctx_call` under Harr strict-workspace mode.
Invoke them through the host's advertised `ctx_call` route:

- OpenCode: `lean-ctx_ctx_call({name: "<tool>", arguments: {...}})`
- ZCode: `mcp__lean-ctx__ctx_call({name: "<tool>", arguments: {...}})`
- Codex: `ctx_call({name: "<tool>", arguments: {...}})`

All are non-editing/read-only. Never use them as an edit mechanism. The first graph
query may trigger LeanCTX's own project graph/index warm-up; it is a separate index
from CodeGraph and can differ in coverage and resolution.

## `ctx_callgraph`

Function call edges (not const/var references).

| Action | Required | Optional |
|---|---|---|
| `callers` | `symbol` | `file`, `depth` 1-5 |
| `callees` | `symbol` | `file`, `depth` 1-5 |
| `trace` | `from`, `to` | `depth` 1-5 |
| `risk` | `symbol` | `file`, `depth` 1-5 |

```json
{"name": "ctx_callgraph", "arguments": {"action": "callers", "symbol": "build_plan", "file": "src/plan.rs", "depth": 1}}
```

For end-to-end flow understanding, prefer CodeGraph or `ctx_compose` first.

## `ctx_impact`

Change-impact / blast-radius analysis. Default `depth` is 5.

- `analyze` — map downstream dependents of `path` (file path or type name).
- `diff` — compare git refs.
- `chain` — dependency path (`path`, `depth`).
- `build` / `update` / `status` — inspect or maintain the graph index; `update` first
  only when a targeted fallback query needs a fresh graph and normal warm-up is not
  enough.
- Optional: `root`, `format`.

```json
{"name": "ctx_impact", "arguments": {"action": "analyze", "path": "src/plan.rs", "depth": 3}}
```

## `ctx_graph`

File-level dependency graph queries.

- `symbol` — definition for `path="file.rs::symbol"` (not usages; use search for
  references).
- `related` / `neighbors` — imports/dependencies; `impact` — reverse-dependency blast
  radius; `path` — dependency chain from `path` to `to`.
- `context`, `explain`, `diagram` (`kind=deps|calls`), `diff` (`since` git ref,
  default `HEAD~1`), `status`, `build`, `enrich`.
- Optional: `depth`, `format`, `project_root`.

```json
{"name": "ctx_graph", "arguments": {"action": "impact", "path": "src/plan.rs", "depth": 2}}
```

## `ctx_architecture`

High-level structural relationships only (no source code).

Actions: `overview`, `clusters`, `communities`, `layers`, `cycles`, `entrypoints`,
`hotspots`, `health`, `module` (`module` requires `path`). Optional `root`, `format`.
Use only when CodeGraph cannot provide the same structural view.

```json
{"name": "ctx_architecture", "arguments": {"action": "cycles", "root": ".", "format": "text"}}
```

## `ctx_repomap`

Personalized PageRank symbol map ranked by structural importance and session relevance.
Use for codebase-wide orientation, not task-scoped views (prefer `ctx_overview` for
those).

Optional: `path` (project root), `max_tokens` (default 2048), `focus_files` (relative
globs/paths).

```json
{"name": "ctx_repomap", "arguments": {"max_tokens": 1500, "focus_files": ["src/graph/**"]}}
```

## Stop conditions

- CodeGraph gave a sufficient answer: stop; do not double-check with these tools.
- A targeted fallback query is enough: do not chain all five graph tools.
- Result conflicts with exact source or CodeGraph: verify in exact source and report
  the discrepancy instead of guessing.
