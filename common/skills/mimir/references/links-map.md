# mimir reference — links map (stage 1)

Load only while mapping project/service boundaries.

## Enumerate the boundary set first

One boundary = a pair of systems that can affect each other. Pick the pairs
the current task actually crosses; never enumerate all pairs at once.

Sources, in check order (cheapest and most diagnostic first):

1. **CodeGraph** `codegraph_explore` — cross-file calls, imports, callers
   across the repos in the workspace.
2. **Config grep** (native Grep, focused): URLs (`https?://`), hosts, ports
   (`:8080`-style), k8s namespaces/labels, queue/topic names, env var names
   shared between repos (`LEAN_CTX_*`, `HARR_*`).
3. **Git remotes** (`harr git remote -v`) — which repos track each other or
   the same upstream; fork/patch relationships.
4. **CI triggers** (`gitlab::*` pipelines, GitHub workflows) — who builds,
   tests, or deploys whom; pinned-version gates (`leanctx.sha256`-style).
5. **Runtime** (`harr kubectl get svc,ingress` in the relevant namespace;
   `harr kube status` for transport) — only if a cluster is actually in the
   path; `harr status` for local services (host git service, MCP daemons).
6. **Logs/dashboards for cross-references** — kibana saved searches and
   grafana panels that mention another system's name.

Harr Workspace multi-root: `workspace_get` lists registered roots; missing
known roots are added with add-only `workspace_sync`. Never register broad
parents or `$HOME`.

## Record format (ctx_knowledge, room `links`, ≤300 Б)

key: link-<from>-<to>
A→B via <mechanism> | <locator file:line or endpoint> | fails when <known
failure mode>; next link: <link-key or "none">

Example:

key: link-harr-lean-ctx
harr→lean-ctx via pinned release bundle | linux/files/harr-cli/components.sh
(HARR_LEANCTX_RELEASE_TAG) | fails when tag assets missing or identity
string mismatches; next link: link-lean-ctx-agents

## Rules

- Record a link only after two independent sources agree (e.g. code + config,
  config + runtime). One guess is not a fact.
- Skip trivial links (same repo imports, obvious parent-child) — they are
  re-derivable from code and only dilute recall.
- Boundary policy: cross-project facts stay in `ctx_knowledge` of the project
  that owns the source side; global cross-project patterns go to `ctx_memory`
  as `pattern`, never as raw links.
- If a link supersedes an older one, `judge` with `supersedes` — do not stack
  versions.
