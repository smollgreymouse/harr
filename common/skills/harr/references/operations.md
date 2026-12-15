# Harr operations

Harr owns installation, pinned versions, generated configuration, secrets and long-lived service lifecycle.

## Common commands

```text
harr status
harr install all
harr install leanctx
harr install mcp
harr leanctx apply
harr leanctx status
harr agents apply
harr agents status
harr agents harness status
harr agents harness enable
harr agents harness disable
harr agents orchestration status
harr agents orchestration enable
harr agents orchestration disable
harr agents asa status
harr agents asa configure --model MODEL --effort EFFORT
harr agents asa models
harr agents asa model [--provider PROVIDER] [--effort EFFORT] MODEL_QUERY
harr agents asa apply
harr git <git-arguments>
harr git -C /absolute/repository/path <git-arguments>
harr mcp available
harr mcp configure
harr mcp list
<!-- harr-mcp:gitlab:start -->
harr secret set gitlab
<!-- harr-mcp:gitlab:end -->
<!-- harr-mcp:grafana:start -->
harr secret set grafana
harr secret unset grafana
<!-- harr-mcp:grafana:end -->
harr secret status
```

`harr agents harness disable` switches Harr to MCP-only mode: the pre-Harr global routing policy is restored, general Harr/LeanCTX/Workspace/Ein skills and direct Harr agent-facing MCP frontdoors are removed, and LeanCTX remains registered with the same selected gateway and downstream tool metadata. Asa is orthogonal: when orchestration is enabled, `$asa` and its Codex role remain active even while the Harr harness is disabled, and `harr agents orchestration enable|disable` continues to control them independently.

LeanCTX and CodeGraph are always enabled. Optional MCPs are selected globally with `harr mcp configure`; the same saved selection drives LeanCTX gateway generation, runtime packages, secrets/status, service lifecycle, global routing policy and the installed Harr skill/reference set.

Only enabled registry entries with `lifecycle = service` belong under start/stop/restart/log commands. CodeGraph, GitLab and Grafana are all on-demand stdio servers behind LeanCTX and have no standalone services to manage.

Do not independently run upstream installers/upgraders for Harr-managed npm components; restore the selected pinned stack with `harr install all`. PATH runtimes declared by enabled registry entries (for example `uvx`) remain external prerequisites and are reported by `harr status` when unavailable.

## Git transport routing

- Local-only Git work uses exact `git ...` commands through `ctx_shell`.
- Linux remote Git using the user's terminal authentication uses exact `harr git ...` commands through `ctx_shell`.
- When the repository cannot be selected as the LeanCTX cwd, use `harr git -C /absolute/repository/path ...`.
- GitLab PAT authenticates GitLab MCP API operations; it is never injected into Git by the host bridge.
- `harr status` reports the host service and SSH-agent state. Load `git.md` for the full Git/MCP boundary and diagnostics.
