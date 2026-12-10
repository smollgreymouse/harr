<!-- harr-tool-policy:start -->
## Harr tool routing

<!-- harr-host:codex:start -->
- Investigation uses MCP; editing uses the native host editor.
<!-- harr-host:codex:end -->
<!-- harr-host:zcode,opencode:start -->
- Investigation reads/searches/globs use native host tools and edits use the native editor. LeanCTX advertises ctx_shell, ctx_tools (CodeGraph/service gateway), and ctx_call (archive recovery only). Strict Workspace mode also adds its own read-only authority diagnostics. Tool visibility and policy must match.
<!-- harr-host:zcode,opencode:end -->
- Harr-managed specialized MCPs stay behind LeanCTX; unrelated third-party MCPs/skills may coexist globally and follow their own explicit rules.
{{HOST_ORCHESTRATION_POLICY}}
- Cross-file structure, flow, relationships, dependencies, architecture, impact, callers/references: FIRST investigation call MUST be `{{CTX_TOOLS}}` with `action="call"`, `tool="codegraph::codegraph_explore"`, `arguments={"query":"<task or relevant symbols/files>"}`.
- CodeGraph calls are sequential. Source returned by CodeGraph counts as already read; if another source-code area remains unresolved, make another targeted CodeGraph call before generic read/search/glob/shell.
<!-- harr-host:codex:start -->
- For literal/content lookup after the required CodeGraph step (or when CodeGraph is not applicable), prefer `{{CTX_SEARCH}}`; for filename discovery prefer `{{CTX_GLOB}}`; then use `{{CTX_READ}}` with a narrow line/range request for only the needed sections. Do not use shell tools merely to emulate search/read with `rg`, `grep`, `find`, `sed`, `awk`, `cat`, `head`, or `tail` when the corresponding `ctx_*` tool can answer the question.
- Keep investigation output bounded: search/glob with a focused query and result cap, then narrow `{{CTX_READ}}` ranges. If a tool reports truncation, refine the query or read the cited range instead of repeating or widening the same request. Avoid dumping whole files, broad repository listings, or large `{{CTX_TOOLS}}` results into model context unless the full result is required.
- `{{CTX_SHELL}}` is for operations whose semantics are genuinely shell/CLI based (Git, builds, tests, generators, package/project commands, Harr bridges), not the default code-reading/search path. Keep shell commands single-purpose and avoid multi-stage pipelines when a native `ctx_*` operation exists.
<!-- harr-host:codex:end -->
<!-- harr-host:zcode,opencode:start -->
- For literal/content lookup after the required CodeGraph step (or when CodeGraph is not applicable), prefer `{{CTX_SEARCH}}`; for filename discovery prefer `{{CTX_GLOB}}`; then use `{{CTX_READ}}` with a narrow line/range request for only the needed sections.
- Keep investigation output bounded: search/glob with a focused query and result cap, then narrow `{{CTX_READ}}` ranges. If a tool reports truncation, refine the query or read the cited range instead of repeating or widening the same request. Avoid dumping whole files, broad repository listings, or large `{{CTX_TOOLS}}` results into model context unless the full result is required.
- `{{CTX_SHELL}}` is for operations whose semantics are genuinely shell/CLI based (Git, builds, tests, generators, package/project commands, Harr bridges), not the default code-reading/search path. Keep shell commands single-purpose. Recover archived output through ctx_call with name=ctx_expand and the returned archive id; never infer omitted output or use ctx_call for other operations.
<!-- harr-host:zcode,opencode:end -->
<!-- harr-host:codex,opencode:start -->
- A Git worktree or checkout created during this session for in-scope implementation is a newly known working root, not automatically a LeanCTX-authorized root. Immediately after a successful `git worktree add` (including `harr git worktree add`), BEFORE reading/searching or running commands in that checkout, register its exact absolute path using direct `harr-workspace::workspace_get` followed by add-only `harr-workspace::workspace_sync` (`project` = existing session primary/project root; `paths` = [new checkout path]). Verify the new root appears active via `workspace_get`. This is a continuation of the user-authorized worktree task; do not register unrelated locations or broad parents. If Workspace control fails, stop work in the new checkout and report the blocker; never use native shell search/read as a workaround. Use the `harr-workspace` skill for the complete registration workflow.
- Exception: Harr Workspace authority control must not route through LeanCTX. Prefer the direct `harr-workspace` MCP (`workspace_get` / add-only `workspace_sync`). If that direct MCP is unavailable, `harr workspace show|list|add|remove|sync` may run through the host client's native shell only when the host sandbox permits Harr config access. Never use `{{CTX_SHELL}}` or `ctx_workspace_*` to bootstrap Workspace authority, and never weaken the sandbox to make the fallback work.
<!-- harr-host:codex,opencode:end -->
<!-- harr-host:zcode:start -->
- A Git worktree or checkout created during this session for in-scope implementation is a new working root. Immediately after a successful `git worktree add` (including `harr git worktree add`), BEFORE reading/searching or running commands in that checkout, register its exact absolute path with add-only `harr workspace sync <new checkout absolute path>` through native Bash, and verify it appears with `harr workspace show`. This is a continuation of the user-authorized worktree task; do not register unrelated locations or broad parents. If Workspace control fails, stop work in the new checkout and report the blocker. Use the `harr-workspace` skill for the complete registration workflow.
- Exception: Harr Workspace authority control must not route through LeanCTX. ZCode has no direct `harr-workspace` MCP; use the `harr workspace` CLI through native Bash only. Never use `ctx_workspace_*` to bootstrap Workspace authority, and never weaken the sandbox to make a fallback work.
<!-- harr-host:zcode:end -->
- On a shell failure, distinguish policy rejection from runtime failure. A LeanCTX `BLOCKED`/`segment ... blocked` message means the command was rejected before execution; do not treat trailing shell text as proof that a blocked segment ran. `command not found`/exit 127 is a separate missing-executable condition only when that command actually executed. Do not weaken `shell_security` or enable warn-only mode merely to bypass a blocked investigation command; reroute lookup/read work to the host's native exact tools or, for Codex, the relevant `ctx_*` tool. An interpreter with heredoc stdin is blocked permanently (`python3 - <<EOF`): save the script to a file and run it by absolute path through `{{CTX_SHELL}}` (`python3 /abs/path/snippet.py`) instead of retrying the heredoc or moving it to another shell tool.
- Git repository local state/history/branches/configuration/commits: use one exact `git ...` command through `{{CTX_SHELL}}`.
- When `harr status` reports a ready host Git service, any Git command that can contact a remote MUST use one exact `harr git ...` command through `{{CTX_SHELL}}`, never bare network `git`. This includes `clone`, `fetch`, `pull`, `push`, `ls-remote`, `remote update`, remote submodule operations and Git LFS transfers. Harr runs Git in its loopback-only user service with the user's normal SSH agent, SSH config and credential helpers; do not choose an SSH key, add per-repository identity policy, rewrite the remote, set `core.sshCommand`, inject a PAT, or open a browser. Preserve the repository cwd; if `{{CTX_SHELL}}` cannot bind to that repository root, run from an allowed cwd and pass `harr git -C /absolute/repository/path ...`.
- `harr git` is the transparent terminal-auth route, not a replacement for ordinary local Git. Before an SSH-backed remote operation, `harr status` may be used to verify `host-git-service ready (ssh-agent: available)`. If the service or agent is unavailable, report that transport state instead of retrying with bare Git or inventing another credential route. A successful remote operation requires a zero exit status; do not claim a push/fetch succeeded from partial output.
- If the host Git service is unavailable, report that transport state instead of substituting GitLab repository-file APIs or another credential route. Windows host Git remains unverified and must follow the repository handoff before Harr claims support.
<!-- harr-host:codex:start -->
- For a user-authorized implementation task, edits to in-scope workspace files and removal of exact generated/build/test artifacts inside that workspace are pre-approved; perform them without an additional confirmation. Use `{{CTX_SHELL}}` for the required local shell work instead of requesting native-Terminal elevation. Still ask before deleting source or user data, operating outside the workspace, or making an external write the user did not explicitly request.
<!-- harr-host:codex:end -->
<!-- harr-host:zcode,opencode:start -->
- For a user-authorized implementation task, edits to in-scope workspace files and removal of exact generated/build/test artifacts inside that workspace are pre-approved; perform them without an additional confirmation. Use `{{CTX_SHELL}}` for the required local shell work. Still ask before deleting source or user data, operating outside the workspace, or making an external write the user did not explicitly request.
<!-- harr-host:zcode,opencode:end -->
- A Git commit or remote publish is pre-approved only when the user explicitly requested that exact action; perform it then without an additional confirmation.
- Kubernetes cluster operations: use the real kubectl only through `harr kubectl ...` via `{{CTX_SHELL}}`. Do not use a Kubernetes MCP and do not use bare `kubectl`, because Harr supplies the managed portable kubeconfig for sandboxed/isolated hosts. Prefer narrow resource/namespace/label queries and bounded logs over broad `-A -o yaml` dumps unless the broad result is genuinely required. Use `harr kube status` for transport/config diagnostics; changing the snapshot is an explicit user setup operation via `harr kube configure` or `harr kube sync`.
<!-- harr-mcp:gitlab:start -->
- GitLab API operations: use `gitlab` through `{{CTX_TOOLS}}`. Gateway discovery is ranked/limited, so never infer that a capability is absent from an earlier `find`. When the workflow defines an expected downstream tool, search for its exact bare name (for example `create_merge_request` -> `gitlab::create_merge_request`); otherwise search by the operation's verb and object. A discovery succeeds only when it returns the expected qualified tool; a similar tool is neither a substitute nor evidence that the expected tool is unavailable. If the expected tool is not returned, `refresh` once and repeat the same query before declaring it unavailable.
- Responsibility boundary: Git and `harr git` own the local repository, commits, branches, remotes, fetch/pull/push, source-ref publication, upstream tracking and remote-SHA verification. GitLab MCP owns server/API objects such as merge requests, pipelines/jobs, issues, projects and users. Never use `create_branch`, `create_or_update_file`, `push_files`, or similar GitLab APIs to mirror a local Git commit or replace Git transport.
- Creating a GitLab MR is a combined Git + GitLab workflow. The MR source branch is ALWAYS the current named local branch, never its configured upstream. Require a non-detached current branch and require source branch != intended target branch.
- Before creating an MR, read the current branch and local `HEAD` with local Git; then publish with the explicit command `harr git push --set-upstream <remote> HEAD:refs/heads/<current-local-branch>` through `{{CTX_SHELL}}`. Never use an implicit push whose destination can be selected by stale upstream configuration. Verify `harr git ls-remote <remote> refs/heads/<current-local-branch>` equals local `HEAD` and verify the upstream names the same remote branch before calling the GitLab API.
- Create a new MR through `gitlab::create_merge_request` with `source_branch=<current-local-branch>` and the separately determined target branch. Use `gitlab::update_merge_request` only for an already identified existing MR; it is never a fallback for creation. Verify the resulting MR with `gitlab::get_merge_request` before reporting success.
- Do not conflate Git commit author, GitLab MR author, assignee and reviewer. The MR author is the authenticated GitLab identity and is not assignable like a reviewer; resolve requested assignees/reviewers to GitLab user IDs and verify the created MR before claiming those identities were set.
<!-- harr-mcp:gitlab:end -->
<!-- harr-mcp:jira:start -->
- Jira issues, JQL searches, comments, transitions, and project metadata: discover and call `jira::*` tools through `{{CTX_TOOLS}}`. The Jira MCP connects to the configured Jira REST API; the Jira server itself does not need an MCP endpoint. Respect project permissions and confirm before destructive/bulk issue updates.
<!-- harr-mcp:jira:end -->
<!-- harr-mcp:grafana:start -->
- Grafana dashboard work, including a Grafana dashboard URL or `/goto/` short link: FIRST discover and use the relevant `grafana::*` operation through `{{CTX_TOOLS}}`; prefer `search_dashboards` -> `get_dashboard_summary` -> targeted property/panel-query reads -> patch `update_dashboard`, avoiding complete dashboard JSON unless necessary. Do not open the dashboard in a browser as the first action.
- A browser is a Grafana fallback only after the Harr Grafana route cannot resolve the short link or does not expose the required operation; state that limitation before using it.
<!-- harr-mcp:grafana:end -->
<!-- harr-mcp:kibana:start -->
- Kibana/Elasticsearch log and document investigation: FIRST discover and use the relevant kibana::* operation through {{CTX_TOOLS}}; prefer search_logs, count_documents, get_histogram, get_mapping, or list_fields over raw_es_query when a targeted tool fits.
- Keep Kibana reads narrow: constrain index patterns, time ranges, fields and result sizes. This Harr route is intentionally read-only and reaches private Elasticsearch through Kibana's Console proxy.
<!-- harr-mcp:kibana:end -->
<!-- harr-mcp:websearch:start -->
- Web research, real-time facts, or public information beyond local repositories: FIRST discover and use `websearch::webSearchPrime` through `{{CTX_TOOLS}}`. Keep queries targeted and fold related lookups into one query: every Web Search call is billed per call by the GLM Coding Plan, so repeated small calls spend credits without adding evidence. Never use web search for questions the local repository or Harr Kibana/GitLab routes can answer.
<!-- harr-mcp:websearch:end -->
<!-- harr-mcp:webreader:start -->
- Reading a specific public web page by URL: use `webreader::webReader` through `{{CTX_TOOLS}}` before opening a browser. Prefer the exact page found by a `websearch` hit; large pages enter the context as input tokens, so prefer targeted URLs over crawling link lists and avoid re-reading the same page.
<!-- harr-mcp:webreader:end -->
<!-- harr-mcp:zread:start -->
- Open-source GitHub repository research (docs, structure, file contents): prefer `zread::search_doc`, `zread::get_repo_structure`, and `zread::read_file` through `{{CTX_TOOLS}}` over cloning the repository. Use exact repo/file locators and keep queries narrow; these calls are billed per call by the GLM Coding Plan.
<!-- harr-mcp:zread:end -->
<!-- harr-host:codex:start -->
- Use `{{CTX_READ}}` only for missing exact evidence; `{{CTX_SEARCH}}` only for a concrete unresolved text/symbol question; `{{CTX_GLOB}}` only for a narrowly scoped unknown path; `{{CTX_SHELL}}` only for runtime/command evidence plus Git and Kubernetes operations.
- For code, locate symbols/structure with CodeGraph, then `{{CTX_READ}}` only for needed line ranges (`lines=`); avoid whole-file reads when scope is known. If output says `truncated`, read missing relevant ranges before drawing conclusions. Keep the 4096-token LeanCTX budget.
<!-- harr-host:codex:end -->
<!-- harr-host:zcode,opencode:start -->
- Use `{{CTX_READ}}` for exact evidence, `{{CTX_SEARCH}}` for a concrete unresolved text/symbol question, `{{CTX_GLOB}}` for a narrowly scoped unknown path, and `{{CTX_SHELL}}` for runtime/command evidence plus Git and Kubernetes operations.
- For code, locate symbols/structure with CodeGraph first, then `{{CTX_READ}}` only for needed line ranges; avoid whole-file reads when scope is known.
<!-- harr-host:zcode,opencode:end -->
- Never do broad repository inventory after CodeGraph. Do not duplicate one Harr-managed investigation through gateway and a direct MCP; Harr-managed direct MCPs are diagnostic/on-demand bypasses only.
<!-- harr-host:codex:start -->
- Use `{{CTX_CALL}}` only for a known, non-editing LeanCTX capability with no direct `ctx_*` route. Never use it to edit workspace files or discover edit/patch tools; use the native host editor directly.
<!-- harr-host:codex:end -->
{{HOST_NATIVE_POLICY}} Build/test only on explicit request.
<!-- harr-tool-policy:end -->
