---
name: lean-ctx
description: LeanCTX-specific troubleshooting/reference on a Harr-managed machine: minimal ctx_* surface, gateway semantics, automatic project binding and rootless startup, secret handling, and repair. Do not load for normal repository investigation; global Harr policy already defines tool order.
---
<!-- harr-managed-skill-v1 -->

# LeanCTX under Harr

Use this skill only for LeanCTX-specific behavior or failures. Normal tool routing is already injected into the host's global `AGENTS.md` by Harr.

Harr owns LeanCTX and currently pins the Harr progress-aware LeanCTX 3.11.0 build. Do not run upstream `lean-ctx setup`, `lean-ctx onboard`, or `lean-ctx update`.

## Rootless global host sessions

Harr-managed LeanCTX resolves authority when the MCP process starts. In the default `auto` mode, Harr passes its launcher working directory to LeanCTX's read-only Workspace validator: a suitable nearest Git root (or the directory itself outside a Git checkout) becomes the primary Workspace. An explicit `HARR_WORKSPACE_ROOT` overrides that candidate; `HARR_WORKSPACE_MODE=none` always starts rootless. A pre-session MCP launch with no project selected commonly inherits an unsuitable broad directory such as `$HOME`, so it safely remains rootless. In that mode, `ctx_workspace_get` reports `no-workspace`, file/path access is denied, and only `ctx_tools` plus `ctx_workspace_get` are exposed by LeanCTX.

When the user later supplies project folders, use the direct Harr Workspace control plane to initialize/read the chosen project and add the other known working folders. This updates the Workspace store but does not elevate an already-running rootless LeanCTX process. Reconnect/restart the host's project-context MCP so Harr launches LeanCTX from that project directory; default `auto` binds it without per-project configuration or a manually set root. Do not set one fixed root in a global multi-project MCP configuration.

### ZCode: refresh a bound session

ZCode may keep a healthy LeanCTX connection for an existing `sessionId` when that session's workspace changes. A reconnect with `revalidate: true` can reuse the old rootless connection, and disconnect/connect can reuse its pooled entry during the idle grace period. For an existing ZCode session, use the host operation `io.sessionLifecycleRestart(sessionId, workspace)`: it awaits closing that session's runtime resources, including its MCP lease, then activates the same session and workspace again. This gives LeanCTX a fresh launch from the selected project directory while leaving other session IDs alone. The operation restarts all runtime resources for that ZCode session, so preserve the host's normal stop validation and workspace activation checks. Do not close the shared MCP pool or change server isolation to refresh one session.

After the restart, check `ctx_workspace_get` for the expected primary/authorized Workspace and `ctx_tools list` for project-scoped services such as CodeGraph. Verify a second active chat still has its own working LeanCTX connection. The fresh-session and same-session-restart checks are recorded in [`tests/zcode-leanctx-session-binding-acceptance.md`](../../../tests/zcode-leanctx-session-binding-acceptance.md).

Direct Harr profile:

- `ctx_read`
- `ctx_shell`
- `ctx_search`
- `ctx_glob`
- `ctx_tools`
- `ctx_call`

The advertised surface is intentionally minimal; memory capabilities (`ctx_knowledge`, `ctx_memory`, `ctx_session`, `ctx_summary`, `ctx_package`) are deliberately not added to `tools_enabled` and live behind `ctx_call`. Use `ctx_call` for archived shell recovery and those known non-editing memory capabilities; do not use it to discover edit/patch tools. Editing stays native; `ctx_edit`/`ctx_patch` are disabled. The memory capabilities back the Harr `hug`/`mun` skills; follow the Harr memory workflow in the global policy and reveal detailed skill references lazily.

Investigation routing:

- For text/content lookup use `ctx_search`; for filenames use `ctx_glob`; then use `ctx_read` with a narrow range. Prefer these over shell equivalents such as `rg`, `grep`, `find`, `sed`, `cat`, `head`, or `tail`.
- Keep searches and reads bounded. When output is truncated, refine the query or read only the indicated lines instead of requesting the same large result again.
- Reserve `ctx_shell` for real CLI work such as Git, builds, tests, generators, project commands and Harr bridges. Avoid search/read pipelines through `ctx_shell` when native `ctx_*` tools fit.
- If shell output says LeanCTX blocked a command/segment before execution, report that as a policy rejection. Do not infer execution from trailing diagnostics, weaken shell security, or retry via another shell path. Treat exit 127 / `command not found` as a separate executable-availability problem only for commands that actually ran.

Git routing through `ctx_shell`:

- Local repository operations use one exact `git ...` command.
- Where `harr status` reports a ready host Git service, remote operations use one exact `harr git ...` command; do not attempt bare network Git first.
- Preserve repository cwd. If LeanCTX rejects that cwd because it belongs to another project root, use an allowed cwd and pass `harr git -C /absolute/repository/path ...`.
- GitLab MCP owns API objects such as merge requests, pipelines and users; Git/`harr git` own commits, branches, remotes and every fetch/push. Never mirror local commits through GitLab repository-file tools.
- Diagnose the host bridge with `harr status`; do not alter remotes, `IdentityFile`, `core.sshCommand`, or agent sockets to work around the sandbox.

Gateway facts:

- CodeGraph: stdio child `codegraph serve --mcp`; inherits LeanCTX cwd, so wrong project binding means diagnose cwd/root rather than creating per-project Harr config.
- GitLab: on-demand stdio child; PAT is restored by Harr's LeanCTX wrapper via secret-memento env and must never be printed.

Repair/diagnostics:

```bash
harr status
harr leanctx status
harr leanctx apply
harr install all
```
