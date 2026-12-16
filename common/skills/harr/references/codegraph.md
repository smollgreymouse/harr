# CodeGraph in Harr

CodeGraph is Harr's primary code-structure and relationship engine.

Use it **first** for symbols, references, callers/callees, architecture, dependencies and blast radius. For a known file/range or exact text lookup, use LeanCTX directly instead.

## Normal route

```text
agent -> LeanCTX -> ctx_tools -> CodeGraph
```

LeanCTX spawns `codegraph serve --mcp` over stdio. The child inherits LeanCTX's cwd, so project binding follows the current agent/repository cwd and nearest `.codegraph` index. Harr needs no per-project config.

A direct CodeGraph MCP may also be installed/registered by Harr as a **diagnostic bypass**. It is not the normal route because exposing specialized MCPs directly defeats the gateway's tool-surface/context savings.

Never query gateway CodeGraph and direct CodeGraph for the same investigation unless diagnosing the gateway.

## Interaction with LeanCTX

```text
CodeGraph first
  -> identify relevant symbols/files/relationships
LeanCTX
  -> only missing exact reads/searches
native editor
  -> edit
Git MCP through gateway
  -> Git operations when needed
```

Source text already returned by CodeGraph counts as read; do not immediately fetch it again.

If the gateway CodeGraph route resolves the wrong project, diagnose agent/LeanCTX cwd instead of adding machine-global or per-project Harr root configuration.

## Indexing (and extra Workspace roots)

The CodeGraph MCP server exposes only the read/query tool `codegraph_explore`; it cannot create or rebuild an index. Initialization is the CLI operation `codegraph init`, which Harr permits through `ctx_shell` (the rendered `shell_allowlist_extra` includes `codegraph`). Recipe after a new project or additional Workspace root is added:

```text
# Exact root as cwd; do not run from a broad parent.
ctx_shell: cwd=<exact extra root>, command="codegraph init"

# Query it through the LeanCTX gateway (per-root index, no restart needed):
ctx_tools: action="call", tool="codegraph::codegraph_explore",
           arguments={"query":"<symbol or question>", "projectPath":"<exact extra root>"}
```

A root without its own `.codegraph/` directory is intentionally not queried by CodeGraph; use native/LeanCTX search there until `codegraph init` is run. On OpenCode, invoke the same calls through the `lean-ctx` MCP (`ctx_shell`/`ctx_tools`) exposed in Code Mode.
