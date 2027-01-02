<img src="harr.png" alt="Harr — Norse raven mascot" width="160" align="left">

# Harr

> *Herblindi ok Hár.*
>
> **Harr er reiði Hárs.**
>
> — *Grímnismál 46* / with apologies to the skalds

<br clear="all">

[![CI](https://github.com/smollgreymouse/harr/actions/workflows/selftest.yml/badge.svg?branch=master)](https://github.com/smollgreymouse/harr/actions/workflows/selftest.yml)
[![Release](https://img.shields.io/github/v/release/smollgreymouse/harr)](https://github.com/smollgreymouse/harr/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Harr is a global harness for token-efficient MCP infrastructure.** It routes
MCP tool schemas for Codex, OpenCode and ZCode through a LeanCTX gateway with
CodeGraph behind it, so agents keep a small core tool surface instead of loading
every MCP schema into context on every turn.

### The problem

MCP servers register their full tool schemas into the agent context before work
starts. With a dozen specialized servers, that is tens of thousands of tokens
spent on tool definitions. Harr keeps **LeanCTX** and **CodeGraph** as the
required baseline, puts every optional MCP (GitLab, Grafana, Kibana, Jira,
Redash, Z.ai web tools, named Ein executors) behind the gateway, and exposes
them on demand through `ctx_tools`.

In the reproducible benchmark ([benchmarks/token-economy](benchmarks/token-economy/README.md)),
the persistent MCP tool catalog drops from **39,873 tokens / 216 tools** to
**1,328 tokens / 6 core tools** — **96.7% fewer** tokens before the first prompt.

### Architecture

```text
Codex / OpenCode / ZCode
        │  small persistent tool surface
        ▼
     LeanCTX 3.11.0 Harr unified build   (required)
        │
        ├── stdio ─────────▶ CodeGraph 1.5.0   (required)
        ├── stdio on demand ▶ GitLab · Grafana · Kibana · Jira · Redash · Ein
        └── https on demand ▶ Z.ai Web Search / Web Reader / Zread
```

Full component ownership and routing details: [Design](#design).

### Quickstart (2 minutes)

Linux / macOS:

```bash
git clone https://github.com/smollgreymouse/harr.git
cd harr
./install.sh --clean --start
```

Windows PowerShell:

```powershell
git clone https://github.com/smollgreymouse/harr.git
cd harr
.\install.ps1 -Clean -Start
```

Then check the harness:

```bash
harr status
```

The installer takes clean ownership of the global agent layer after saving a
rollback snapshot. Choose optional MCPs in the interactive selector, or pass
`--clean --all` / `--clean --mcp none` for headless installs; change the
selection later with `harr mcp configure`, and roll everything back with
`harr uninstall`. Debian packages and portable archives are published on the
[Releases](https://github.com/smollgreymouse/harr/releases) page.

<p align="center">
  <img src="docs/demo.svg" alt="harr status terminal demo" width="760">
</p>

### Key features

- **Token-efficient MCP gateway** — required LeanCTX + CodeGraph baseline;
  optional MCPs load on demand behind one gateway with secret-aware routing.
- **One MCP registry for every platform** — `common/mcp/registry.json` drives
  Linux, macOS and Windows installs, lifecycle, routing policy and skills.
- **Workspace roots for agents** — `harr workspace add/remove/sync`, cooperative
  owner notes, strict/rootless modes, and an OpenCode 2 multi-root References
  plugin.
- **Code intelligence** — CodeGraph cross-file structure, callers and impact
  analysis behind the gateway.
- **Managed surrounding services** — host Git service (`harr git ...`),
  `harr kubectl ...`, read-only Kibana, Jira, Grafana, GitLab, Redash and Z.ai
  web MCPs with per-service secrets.
- **Optional agent orchestration** — a persistent `$asa` architect for
  Codex/OpenCode/ZCode and user-named Ein CLI executors.
- **Reversible takeover** — rollback snapshot, `harr uninstall`, and an
  MCP-only mode (`harr agents harness disable`).
- **Linux, macOS, Windows** — shared platform-independent assets, native
  installers, `.deb`/`.tar.gz` releases with SHA-256 checksums.

### Documentation map

- [Quickstart](#quickstart) — all install modes (interactive, headless, package)
- [Installation and lifecycle](#installation-and-lifecycle)
- [Harr Doctor](#harr-doctor)
- [Commands](#commands)
- [Design](#design)
- [MCP and tool infrastructure](#mcp-and-tool-infrastructure)
- [Token-economy benchmark](#token-economy-benchmark)
- [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [License](LICENSE)

## MCP-only mode

The agent-facing Harr harness can be disabled independently of MCP infrastructure:

```bash
harr agents harness status
harr agents harness disable
harr agents harness enable
```

When disabled, Harr restores the pre-Harr global `AGENTS.md`, removes the
general Harr/LeanCTX/Workspace/Ein skills and direct agent-facing MCP frontdoors
(Workspace and named Ein panels/frontdoors), and removes those general skill
allow-paths from the LeanCTX config. The LeanCTX MCP itself stays registered,
with the same selected downstream gateway and tool metadata. Asa is orthogonal:
if orchestration is enabled, the `$asa` skill, `asa-architect` role and Asa
allow-path remain active even while the Harr harness is disabled; its existing
`harr agents orchestration enable|disable` switch continues to control them.

## Economical Codex orchestration

Harr provides an opt-in Codex orchestration feature. It is **disabled by default**.
When enabled, Harr installs an auto-discoverable `$asa` skill for unresolved
material architecture decisions and a private Codex `asa-architect` role.

The long-lived chat stays on Luna. Asa is one persistent Sol-backed architect child
for the whole root conversation, not a fresh child per decision. The first Asa spawn
uses full inherited root history; later automatic material decisions and explicit
user dialogue are routed back to the same Asa. This contract requires the stock
Multi-Agent V2 tool surface and does not silently downgrade to V1. Root remains the
only router and relays explicit Asa answers to the user.

Every Asa invocation is evidence-first. Root gathers root-owned repository/runtime/
contract facts and exact material locators without pre-architecting material choices.
Worker/Ein-owned evidence crosses as a compact handoff from that same delegated owner. The first full-history fork does
not need a duplicate root packet; later follow-ups carry only verified new root facts,
material, or constraints learned after Asa's initial fork. Asa may deeply analyze
caller-selected material but does not perform repository discovery or gather missing
surrounding evidence herself. Sequential implementation stays in the Luna root;
native workers are reserved for genuinely independent parallel scopes.

Enable or disable the feature explicitly; model/effort may be configured while it
is disabled without activating it:

```bash
harr agents orchestration status
harr agents orchestration enable
harr agents orchestration disable
harr agents asa configure --model gpt-6.2-sol --effort xhigh
```

On OpenCode the same switch installs the OpenCode Asa skill variant and the
managed subagent profile `~/.config/opencode/agents/asa-architect.md` with
`mode: subagent` and its own `model: provider/model[#variant]`. OpenCode launches
it with the `subagent` tool; the child has fresh context, runs in the background,
and is continued with its returned `sessionID`. Configure its independent model
with:

```bash
harr agents asa configure --opencode-model openai/gpt-6.2-sol#high
```

On ZCode the same switch installs the `$asa` skill (a ZCode-specific contract
variant), the agent definition `~/.zcode/agents/asa-architect.md`, and the
saved workflow `~/.zcode/workflows/asa.dwf.ts` as a fallback. The primary Asa
is a native subagent spawned once per session: her model and thought level are
pinned by the agent frontmatter (rendered from the configured Asa model), her
context accumulates across `SendMessage` exchanges, and subagents have no
session tools. The configured Asa model comes from the config below:

```bash
harr agents asa configure --zcode-model account:<plan>/GLM-5.3
```

Quick-switch the ZCode Asa model without spelling the provider prefix or exact
model id every time:

```bash
harr agents asa models                      # list discovered models and markers
harr agents asa model "deepseek 4 pro"      # resolve in the current chat provider
harr agents asa model new-provider/deepseek-v4-pro  # or pass an exact id
harr agents asa model --provider deepseek deepseek-v4-pro
```

The resolver reads local ZCode provider/model metadata and recent session model
ids (never secret values), prefers the provider of the active ZCode chat, and
remembers previous Asa models for switching back. The switch updates the same
config and rendered artifacts (`asa.json`, agent definition, workflow, and
`asa.subagent_model` pin). ZCode caches an agent type's model for a running
session: restart the session to refresh the native `asa-architect` definition;
the workflow fallback pin is updated immediately.

Harr does not change the model of an already-running chat. Named external
executors use the shared `$ein` workflow when configured.

## Named Ein CLI executors (PR #39)

Harr manages any number of **user-named Ein MCP instances**. Every instance has a
fixed adapter (`gigacode`, `opencode`, `codex`, or a custom command-template)
with its own runtime state and configuration. Each publishes the **same**
`<mcp-name>::ein` tool and shared `$ein` skill, preserving the
legacy GigaCode action and argument schema. The GigaCode adapter reuses its
established bridge for startup confirmation, lifecycle and Desktop progress.

At first interactive `harr setup`, choose **Configure named Ein executors**,
or manage them later:

```bash
harr ein configure
harr ein add --id opencode-builder --adapter opencode
harr ein add --id opencode-reviewer --adapter opencode
harr ein add --id gigacode --adapter gigacode
harr ein list
harr ein edit opencode-reviewer --display-name "Review executor"
harr ein test opencode-builder       # checks executable availability, no model calls
harr ein apply                       # publish gateway, skill/policy, named Desktop panels
```

`gigacode::ein`, `opencode-builder::ein` and `opencode-reviewer::ein`
are **distinct MCP servers**, not aliases to one global backend selector.
MCP names are entered explicitly at creation time and checked for collisions.
Use `harr ein disable NAME`, `enable NAME` or `remove NAME` to manage instances.

For an arbitrary CLI, use
`harr ein add --id NAME --adapter custom --definition-file custom.json`;
its `start`/`resume` commands must be JSON argv arrays (no shell expansion), and custom Ein executors must be resumable so escalation/correction can return to the SAME session.
Optional `--executable PATH` overrides a built-in executable and
`--secret-env ENV=SECRET_FILE` references a file in Harr's private `secrets/`
directory without putting its contents into the instances config.
Configurations live under `~/.config/harr/einherjar/instances.json`.

The standalone GigaCode MCP is retired. Upgrades remove its managed host
registration and runtime app while preserving named instance configuration and
session files. An instance explicitly named `gigacode` keeps the old session
cache namespace and is exposed only as `gigacode::ein`.
Codex Desktop also registers every enabled named Ein **directly** under its
user-chosen MCP name. A `start`/`resume` call leaves a compact inline marker;
the marker watches that exact `job_id` and attempts a neutral completion
`ui/message` when the executor reaches a terminal state. A persistent atomic claim
prevents concurrent markers from sending the same completion, while a failed
delivery releases its claim for a later retry. The UI protocol has no idempotency
key, so a lost acknowledgement can still produce a duplicate; this is best-effort
wakeup, not guaranteed exactly-once delivery. The message is untrusted data, not a
new instruction channel. Normal completion therefore requires no model-side polling
while the inline app remains active. Current Codex Desktop builds may suspend an
inline MCP App after roughly five minutes continuously outside the viewport; Harr
does not auto-open the side panel to evade that host policy. Remounting the card
rechecks persisted job state. Explicit `status` remains the fallback after offscreen
suspension or Desktop restart.

All named instances still share the opt-in read-only monitor
`harr-ein-ui::show_ein_live`. It displays an existing session and transcript but
never starts a run and no longer owns completion delivery. The monitor does not
open or focus automatically on executor start or completion. OpenCode and gateway
fallback continue to reach named Ein through LeanCTX.

See `docs/EINHERJAR_NAMED_INSTANCES_DESIGN.md` for the migration rationale and validation record.

## Design

Harr is not merged into another global harness. On first installation it takes **clean ownership of its global layer**, after saving an exact rollback snapshot. Project-level configuration is deliberately out of scope.

Harr-managed specialized MCPs stay behind LeanCTX so their large schemas do not live permanently in the agent context. The deliberate Codex Desktop exception is enabled named Ein: each exposes only its small common `ein` schema directly so its MCP App can attach the async completion marker; the same instance remains available behind LeanCTX for OpenCode/fallback. Unrelated third-party MCPs and skills may coexist globally.

```text
Codex / OpenCode / ZCode
      |
      | Harr-managed route
      v
LeanCTX 3.11.0 Harr unified build         required
      |
      +-- stdio -----------> CodeGraph 1.5.0       required
      |                     inherits LeanCTX cwd
      |
      +-- stdio -----------> GitLab MCP 2.1.48     optional
      |                     on-demand stdio
      |
      +-- stdio -----------> Grafana MCP           optional
      |                     on-demand uvx mcp-grafana
      |
      +-- stdio -----------> Kibana MCP            optional
      |                     read-only kibana-agent via Console proxy
      |
      +-- stdio on demand --> Jira MCP -> Jira REST API
      |
      +-- https -----------> Z.ai Web Search / Web Reader / Zread  optional
      |                     remote coding-plan MCPs
      +-- stdio -----------> <instance>::ein        user-configured
                            named executor adapter (GigaCode/OpenCode/Codex/custom)
      |
      +-- future MCPs -----> common registry       required/optional metadata

Unrelated third-party MCPs/skills may coexist beside this stack.
```

LeanCTX and CodeGraph are the fixed Harr baseline. Every other Harr MCP is selectable. A fresh interactive install starts optional MCPs unchecked; the saved choice is reused by later updates.

Direct Harr-managed specialized MCP registrations are not part of the normal host profile; they stay behind LeanCTX.

Platform-independent Harr assets have one source of truth under `common/`. `common/mcp/registry.json` is the **full MCP catalog** and declares transport, lifecycle, runtime/package, required/optional status, local env template, secret-memento routing, labels/descriptions and optional skill references. Linux, macOS and Windows consume that same catalog; their platform directories contain only installation/lifecycle/path glue.

The user choice is stored separately from the catalog:

```text
~/.config/harr/mcp-selection.json    # Windows: %USERPROFILE%\.config\harr\...
~/.config/harr/mcp-registry.json     # generated effective registry
```

The effective registry is the single source for the active LeanCTX gateway, runtime packages, secrets/status, service lifecycle, global routing policy and installed Harr skill/reference set. Disabling an MCP preserves its existing env/secret files so it can be re-enabled without re-entering configuration.

Harr also owns LeanCTX Workspace state per project and selects the MCP authority mode before any lock or store is touched. `HARR_WORKSPACE_MODE` picks the resolver:

- `auto` (default): only a valid explicit `HARR_WORKSPACE_ROOT` grants a workspace; without one the MCP starts **rootless** — no cwd, `.git`, client roots or tool arguments grant authority, the initial tool surface is exactly `ctx_tools` and `ctx_workspace_get`, and registering folders later does not change a running process (restart with the explicit root to gain project authority).
- `strict`: the explicit root, or the existing resolver (nearest `.git`, else the current directory) — validated by the Workspace layer as before.
- `none`: forced rootless; any `HARR_WORKSPACE_ROOT` is a fatal conflict.
- `legacy`: the explicit pre-Workspace compatibility branch (no capability probe, no store setup; only the new mode variable is removed). It is never chosen automatically.

Before any Workspace side effect Harr probes the paired LeanCTX with `lean-ctx harr-capabilities --json` and refuses an old or partially capable runtime with a clear error — there is no legacy fallback and no capability cache. An explicitly set but invalid root, an unknown mode, or a `none`+root combination also fail closed.

Persistent stores live under `~/.config/harr/workspaces/` and are selected automatically when Harr launches LeanCTX as MCP with workspace authority; ordinary LeanCTX CLI commands such as `lean-ctx config validate` are not forced into Workspace mode.

Additional roots can be changed live without restarting Codex or the LeanCTX MCP process:

```bash
harr workspace show
harr workspace add ../shared-assets
harr workspace remove ../shared-assets
harr workspace sync /absolute/current/project /absolute/other/session-root
harr workspace list
harr workspace prune --dry-run
harr workspace prune --all --dry-run
```

`harr workspace sync PATH...` is an add-only helper for agent sessions: it canonicalizes the supplied working folders, skips the primary root, existing roots and duplicate inputs, and adds only the missing roots. On Linux, Harr installs the same `$harr-workspace` skill for Codex, OpenCode and ZCode, and the direct `harr-workspace` control MCP for Codex and OpenCode; ZCode registers no direct Workspace MCP and syncs through the `harr workspace` CLI in its native shell, so you can ask any of the three clients to "sync/add your working folders to Harr". The skill uses only workspace/root paths already known to that session; it does not scan `$HOME` or guess sibling repositories.

The CLI and the already-running MCP share the same revisioned Workspace store, so a successful add becomes visible to the next MCP request and a remove revokes access on the next request.

**Cooperative owner notes.** Before starting work in a checkout you can read or take a lightweight ownership note; at the end of the task you can release your own note:

```bash
harr workspace owner get /abs/path/to/checkout
harr workspace owner claim /abs/path/to/checkout --owner-id <task-id> --owner-label "my task"
harr workspace owner claim /abs/path/to/checkout --owner-id <task-id> --take-over-from <shown-owner-id>
harr workspace owner release /abs/path/to/checkout --owner-id <task-id>
```

A claim against another task's note returns `confirmation_required` with the current owner; after the user agrees, re-claim with `take_over_from` set to the shown `owner_id`. The note is advisory — not a lease, lock or heartbeat — and the same surface is available through the direct Workspace MCP as `workspace_owner_get`, `workspace_owner_claim` and `workspace_owner_release`. Owner notes apply only to exactly registered Workspace roots and live in `<config>/harr/worktree-owners.json`; they never grant file authority.

`harr workspace prune` removes a registration only when both its primary path and its recorded Git administrative directory are gone. It also removes orphaned `.meta` and `.lock` sidecars. An existing checkout path is retained even when its filesystem identity changed; use `harr workspace prune --all` for an intentional full reset, then run Harr from the primary project and use `harr workspace sync PATH...` to rebuild additional roots. `--dry-run` prints the planned actions as JSON without changing files. The lifecycle lock is kept outside the store directory; applying prune returns `busy` while Harr-managed Workspace operations or strict LeanCTX MCP sessions are active.

Run an applied prune from a terminal after closing Codex/OpenCode sessions that use Harr-managed LeanCTX; those live sessions hold the shared lifecycle lock, so prune reports `busy` until they exit. After upgrading to a Harr version with lifecycle locking, stop old Harr/LeanCTX sessions once before the first applied prune because older sessions do not hold the lifecycle lock. Do not run `workspace-admin` directly while prune is applying; Harr's CLI, Workspace MCP and Workspace panel all coordinate through the same lock. Dry-run is safe while a session is active.

Codex Desktop also gets a direct **Harr Workspace** MCP App. Ask Codex to open/show the Harr Workspace panel (model-visible tool: `show_harr_workspace`). The panel shows the primary root, revision and additional roots, and performs Add/Remove/Refresh through app-only tools with revision/CAS protection. The current MVP accepts a path manually; it does not fake a filesystem picker, and adding a LeanCTX root does not grant Codex new OS/sandbox permissions. The CLI remains the fallback when MCP Apps are unavailable.

### OpenCode 2 multi-root References

On Linux, Harr also installs a managed OpenCode server plugin (`common/hosts/opencode-workspace-plugin/`) for OpenCode 2.2.0+ through one managed `plugins` entry. It reads the existing Harr Workspace store read-only (it never creates/reconciles a store or calls `harr workspace show`) and projects additional configured roots as local OpenCode **References** for the Location whose primary root matches that store. Other projects and Locations are a no-op. The implementation plan and contract details live in `docs/harr-opencode-workspace-plugin-plan.md` and `common/hosts/opencode-workspace-plugin/rpc/README.md`.

Current user workflow (this PR):

```text
harr workspace sync /absolute/current/project /absolute/extra/root
harr workspace add /absolute/extra/root
harr workspace remove /absolute/extra/root
```

or the existing `harr-workspace` MCP tools (`workspace_get`/`workspace_sync`) in an OpenCode session. The plugin notices the revised store and reloads References; existing sessions get a `<system-update>` message on the next prompt, without restarting OpenCode. Static/user References, plugins, permissions and settings are preserved; only entries recorded in the plugin's ownership journal are removed. References with a description are advertised to the agent; missing/inactive configured roots stay registered with warnings until explicitly removed.

Limits and scope:

- **No Workspace UI panel for OpenCode in this PR.** The current panel is the Codex Desktop MCP App above; future OpenCode Desktop GUI is planned as a GUI plugin part using the read-only RPC contract v1 in this package, with mutations going through the existing Harr Workspace CAS path.
- **References do not grant or restrict permissions.** OpenCode's default `external_directory` policy is `allow`, so native tools can also access unrelated external directories unless permissions are configured. Optional strict mode (`options.strictWorkspaceAccess: true`, off by default) registers a permission hook that can only tighten `external_directory` allows to the current Reference set; explicit configured denies remain final, shell is not covered, and explicit user allows outside References are rejected by the strict contract. An isolated OpenCode 2.2.0 two-Location check confirmed per-Location behavior and revocation after root removal; strict mode remains opt-in/experimental. Use static `permissions` rules (`external_directory * deny` plus exact root allows) if you want a checked, declarative policy.
- **Harr/LeanCTX tools in extra roots:** the same Harr Workspace store also feeds the Harr-managed `lean-ctx` MCP and `harr-workspace` control MCP, so extra roots are available to `harr git -C <extra> ...`, `workspace_get`/`workspace_sync`/owner tools, LeanCTX `ctx_shell` (set `cwd`), `ctx_read`/`ctx_search`/`ctx_glob`/`ctx_call` when exposed, and `ctx_tools` gateway CodeGraph. Run `codegraph init <extra-root>` for each extra code root before using CodeGraph; query it through `ctx_tools` `codegraph_explore` with `projectPath` pointing at that root. In isolated OpenCode 2.2.0 this was verified for primary and extra roots; optional service MCPs still depend on their configured credentials/secrets.
- **Review/diff shows only the primary Git project.** Edits/writes in additional Reference roots do not appear in OpenCode session/vcs diff APIs or the Review panel; each extra root remains its own checkout.
- `opencode-config.py status` reports `plugin=managed`, `plugin=disabled`, or a `plugin=skipped:<reason>` (missing OpenCode binary/unsupported version/missing plugin files). Malformed OpenCode configuration is reported without overwriting the source file; plugin apply is idempotent and preserves user entries and options.



## Quickstart

### Linux

```bash
git clone https://github.com/smollgreymouse/harr.git
cd harr
./install.sh --clean --start
```

### macOS

```bash
git clone https://github.com/smollgreymouse/harr.git
cd harr
./install.sh --clean --start
```

### Windows

```powershell
git clone https://github.com/smollgreymouse/harr.git
cd harr
.\install.ps1 -Clean -Start
```

### Debian package or portable archive

Linux releases include both `harr_<version>_<arch>.deb` and
`harr-<version>-linux-<arch>.tar.gz`.
The Harr GitHub Actions release workflow downloads the pinned LeanCTX build from
`smollgreymouse/lean-ctx`, verifies its release SHA-256 and embedded Harr build ID,
and bundles the verified Linux binary into both packages. Packaged setup uses this
local binary without fetching LeanCTX again; source-checkout setup can still
download the pinned release. Harr releases therefore wait for the corresponding
LeanCTX release to be published first. The Debian package installs the Harr
files and provides the `harr` CLI; it does not change global user configuration
during `apt install`.

After installing the package, run the initial user setup as the normal user:

```bash
harr setup --clean
```

The first interactive setup offers the optional MCP checklist. For automation,
use `harr setup --clean --all`, `harr setup --clean --mcp none`, or
`harr setup --clean --mcp gitlab,grafana,kibana`. The selection is saved and can be
changed later with `harr mcp configure`.

After a later Debian package upgrade, run `harr setup` to apply the new Harr
files/runtime while reusing the saved MCP selection. Package-mode setup keeps
`~/.local/bin/harr` as a shim to `/usr/bin/harr`, so future package upgrades
do not leave a stale user-level CLI ahead of the packaged command in `PATH`.
If migrating from an older source-based Harr that already has a standalone
`~/.local/bin/harr`, use `/usr/bin/harr setup` once after installing the new
Debian package; subsequent runs can use plain `harr setup`.

On the first interactive setup all three platforms show the same selector:

```text
Harr components

  [x] LeanCTX      required  compact MCP gateway
  [x] CodeGraph    required  cross-file code structure and impact analysis
> [ ] GitLab       optional  GitLab API, merge requests, pipelines and issues
  [ ] Grafana      optional  Grafana dashboards and datasources
  [ ] Jira         optional  Jira Server/Data Center issues and JQL via local REST MCP
  [ ] Kibana       optional  read-only logs/search through Kibana
  [ ] Web Search   optional  Z.ai Web Search Prime (remote coding-plan MCP, billed per call)
  [ ] Web Reader   optional  Z.ai Web Reader page fetch (remote coding-plan MCP, billed per call)
  [ ] Zread        optional  Z.ai Zread GitHub repo research (remote coding-plan MCP, billed per call)

Up/Down move   Space toggle   Enter apply   Esc cancel
```

LeanCTX and CodeGraph cannot be deselected.

For a completely silent **full** install:

```bash
# Linux / macOS
./install.sh --clean --all --start
```

```powershell
# Windows
.\install.ps1 -Clean -All -Start
```

For a deterministic required-only install:

```bash
# Linux / macOS
./install.sh --clean --mcp none
```

```powershell
# Windows
.\install.ps1 -Clean -Mcp none
```

For an exact optional set, list only the optional MCP names; required components are added automatically:

```bash
# Linux / macOS
./install.sh --clean --mcp gitlab,grafana,kibana
```

```powershell
# Windows
.\install.ps1 -Clean -Mcp gitlab,grafana,kibana
```

If local PowerShell policy blocks scripts, use a process-local bypass rather than changing the machine policy:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -Clean -Start
```

Configure secrets only for MCPs you enabled:

```text
harr secret set gitlab
harr secret set grafana
harr secret set kibana
harr secret set jira
```

Grafana also requires `uvx` in `PATH`; Harr uses it on demand and does not globally install `mcp-grafana`.

Kibana also uses uvx; Harr pins the smollgreymouse/kibana-agent fork to a commit that supports API-key auth and the MCP v1 SDK.

Executors are not part of the optional MCP checklist. Configure user-named executors separately with `harr ein configure` or `harr ein add --id NAME --adapter ...`. Each enabled instance is published behind LeanCTX as `<instance>::ein`, and the generated policy still requires a direct user instruction before delegation. The GigaCode adapter requires the external `gigacode` CLI to be installed and authenticated in its normal environment; Harr does not own provider authentication.

Check the whole harness:

```text
harr status
```

Typical required-only routing after restarting/reopening Codex or OpenCode:

```text
Codex / OpenCode -> LeanCTX -> CodeGraph
```

With optional MCPs selected they appear behind the same LeanCTX gateway.

For later Harr updates, the saved MCP choice is reused without prompting:

```bash
# Linux / macOS
cd harr
git pull
./install.sh
```

```powershell
# Windows
cd harr
git pull
.\install.ps1
```

Change the selection later with:

```text
harr mcp configure
```

Rollback the entire global Harr takeover:

```text
harr uninstall
```

If a foreground test instance of a selected service MCP is already using its configured endpoint, stop it before the first start.



## Installation and lifecycle

### First setup / source install

Linux:

```bash
git clone https://github.com/smollgreymouse/harr.git
cd harr
./install.sh --clean
```

macOS:

```bash
git clone https://github.com/smollgreymouse/harr.git
cd harr
./install.sh --clean
```

Windows:

```powershell
git clone https://github.com/smollgreymouse/harr.git
cd harr
.\install.ps1 -Clean
```

The clean flag is required for the first takeover. Before writing global state or the MCP selection, Harr snapshots the existing global harness. `--clean` / `-Clean` initializes or preserves Harr's rollback ownership snapshot; it does **not** reset an existing Harr MCP selection or other Harr configuration.

Linux/macOS snapshot:

```text
~/.local/share/harr-state/pre-harr/
```

Windows snapshot:

```text
%LOCALAPPDATA%\HarrState\pre-harr\
```

The Windows snapshot also records the pre-Harr user `PATH`, MCP selection/effective-registry paths and scheduled-task names that the full MCP catalog may own. When a later Harr version adds a new managed path or service MCP, the original snapshot is extended for that new ownership target **before** Harr modifies it. Existing snapshot entries are never replaced.

Fresh interactive install defaults to the required baseline. If stdin/stdout is not a TTY, Harr keeps that required-only default instead of failing. Use `--all`/`-All` or `--mcp`/`-Mcp` for deterministic automation.

An installation made before MCP selection existed has no saved selection. On its first update to the selection-aware Harr, the migration default is **all**, preserving the MCPs that older Harr versions installed unconditionally. After that, normal updates reuse the saved choice silently. Newly introduced optional MCPs remain disabled until selected; newly introduced required components are added automatically.

Useful modes:

```bash
# Linux / macOS
./install.sh --clean --start
./install.sh --clean --all --start
./install.sh --clean --mcp none
./install.sh --configure-mcp
./install.sh --harr-only
```

```powershell
# Windows
.\install.ps1 -Clean -Start
.\install.ps1 -Clean -All -Start
.\install.ps1 -Clean -Mcp none
.\install.ps1 -ConfigureMcp
.\install.ps1 -HarrOnly
```

The installers are user-level; do not run the Linux/macOS installer with `sudo` and do not require an elevated Windows shell.

`--start` / `-Start` starts or restarts only the **enabled service MCPs**. On-demand MCPs are spawned through LeanCTX when called.



### What clean takeover owns

Harr owns and regenerates:

- global Codex `AGENTS.md`, Harr/LeanCTX diagnostic skills, and the Harr-owned `mcp_servers.lean-ctx` entry in `config.toml`;
- global OpenCode `AGENTS.md`, Harr/LeanCTX diagnostic skills, and the active global OpenCode harness config;
- global ZCode `AGENTS.md`, Harr/LeanCTX diagnostic skills, per-agent skill variants, the managed Asa subagent definition, and the `mcp.servers["lean-ctx"]` entry in `~/.zcode/cli/config.json`;
- Harr LeanCTX binary/wrapper/config;
- Harr CodeGraph convenience launcher and private runtime package;
- the saved MCP selection and generated effective registry;
- registry-defined MCP lifecycle/config/secret handling;
- Harr-private runtime/state directories.

Harr does **not** touch project-level `AGENTS.md`, `.opencode`, skills, CodeGraph indexes, or other repository files.

The shared sources for platform-independent parts are:

```text
common/
  hosts/
  leanctx/
  mcp/
    registry.json      # full catalog / extension point
    manager.py         # runtime/config rendering
    selector.py        # shared terminal selector + effective registry
    assets.py          # MCP-aware policy/skill rendering
  policy/
  shell/
  skills/
```

An ordinary new MCP is added to the registry plus any shared env/docs/policy material it needs. Platform installers are not edited unless the MCP genuinely requires platform-specific behavior.


### Rollback / uninstall

```text
harr uninstall
```

or from the repository:

```bash
# Linux / macOS
./uninstall.sh
```

```powershell
# Windows
.\uninstall.ps1
```

Before rollback Harr saves the current Harr state under:

```text
Linux/macOS: ~/.local/share/harr-uninstall-backups/<timestamp>/
Windows:     %LOCALAPPDATA%\HarrUninstallBackups\<timestamp>\
```

Then it restores the exact pre-Harr global snapshot, removes paths Harr created when they did not previously exist, disables/removes catalog-owned platform lifecycle resources, and leaves every project untouched.



### MCP launch from hosts with global working directories (OpenCode, ZCode, and others)

Harr resolves the LeanCTX MCP authority mode before locks, stores or runtime state are touched. In the default `auto` mode, an explicit `HARR_WORKSPACE_ROOT` selects the primary root. Without one, Harr uses the launcher's working directory: the nearest `.git` root, or that directory when it is outside a Git checkout. LeanCTX validates the candidate read-only before Harr creates or changes a Workspace store. A valid project binds automatically; an unsuitable candidate, such as `$HOME` during a pre-session MCP launch, stays rootless.

- `HARR_WORKSPACE_ROOT` is an optional explicit override for `auto` and `strict`; do not set one fixed project root in a global multi-project MCP. `HARR_WORKSPACE_MODE=none` forces rootless startup, and `legacy` is the explicit pre-Workspace compatibility branch.
- If the launcher has no suitable project candidate, the MCP starts rootless: the initial tool surface is exactly `ctx_tools` and `ctx_workspace_get` (`ctx_workspace_get` answers `no-workspace` without opening a store), resources are empty, and paths are denied with `workspace required`. Client roots, initialize arguments and later `roots/list_changed` notifications cannot raise authority; the gateway exposes only downstream servers explicitly configured with `workspace_required = false` (Harr ships that flag only for independently verified GitLab, Grafana, Kibana, Jira and Redash integrations).
- To use a project after a pre-session rootless launch, register known folders through the direct Workspace control plane (`harr workspace sync` or `workspace_sync`) and restart/reconnect the host MCP in the selected project context. The default `auto` mode then binds the project from the launch directory; no explicit root or per-project global configuration is needed. Registering roots never changes an already-running rootless process.
- `HARR_WORKSPACE_MODE=strict` keeps explicit-root-or-launch-directory resolution with Workspace safety validation. An empty or unknown mode, an explicitly invalid root, or `none` with an explicit root fail closed.

Before any launch into a new mode pair Harr runs the capability probe (`lean-ctx harr-capabilities --json`) against the exact binary and refuses a runtime that does not report schema 1, the `lean-ctx` runtime name and the core capabilities (`authority-mode-v1`, `no-workspace-v1`, `workspace-sibling-checkouts-v1`). `auto` launches that validate a cwd-derived candidate also require `workspace-root-validation-v1`. A missing capability or validator/store error is fatal before unsafe authority can be granted.

### Installed layout

Linux:

```text
~/.local/bin/
  harr
  lean-ctx
  codegraph
  harr-mcp-run

~/.local/libexec/harr/
  common/
  cli/
  leanctx/
  state/
  vendor/lean-ctx/3.11.0-harr-unified.10/lean-ctx

~/.local/share/harr/npm/
~/.local/share/harr-state/pre-harr/
~/.config/harr/
  mcp-selection.json
  mcp-registry.json
  runtime.env
  mcp/*.env
  secrets/*
~/.config/lean-ctx/config.toml
~/.config/systemd/user/harr-mcp@.service

${CODEX_HOME:-~/.codex}/
  config.toml
  AGENTS.md
  skills/{harr,lean-ctx,hug,mun,handoff}/

${XDG_CONFIG_HOME:-~/.config}/opencode/
  opencode.jsonc
  AGENTS.md
  skills/{harr,lean-ctx,hug,mun,handoff}/

~/.zcode/
  AGENTS.md
  skills/{harr,lean-ctx,hug,mun,handoff,asa,ein,harr-workspace}/
  agents/asa-architect.md         # when orchestration is enabled
  cli/config.json                 # Harr owns mcp.servers["lean-ctx"] only
```

macOS:

```text
~/.local/bin/
  harr
  lean-ctx
  codegraph
  harr-mcp-run

~/.local/libexec/harr/
  common/
  cli/
  leanctx/
  state/
  vendor/lean-ctx/3.11.0-harr-unified.10/lean-ctx

~/.config/harr/
  mcp-selection.json
  mcp-registry.json
  runtime.env
  mcp/*.env
  secrets/*
~/.config/lean-ctx/config.toml
~/Library/LaunchAgents/com.harr.mcp.<name>.plist
~/Library/Logs/Harr/<name>.{out,err}.log
```

Windows:

```text
%LOCALAPPDATA%\Harr\
  bin\{harr.cmd,lean-ctx.cmd,codegraph.cmd,harr-mcp-run.cmd}
  libexec\
    common\
    windows\
    vendor\lean-ctx\3.11.0-harr-unified.10\lean-ctx.exe
  share\npm\
  logs\<service-mcp>.log

%LOCALAPPDATA%\HarrState\pre-harr\
%USERPROFILE%\.config\harr\
  mcp-selection.json
  mcp-registry.json
  mcp\*.env
  secrets\*
%USERPROFILE%\.config\lean-ctx\config.toml

%USERPROFILE%\.codex\
  config.toml
  AGENTS.md
  skills\{harr,lean-ctx}\

%USERPROFILE%\.config\opencode\
  opencode.jsonc
  AGENTS.md
  skills\{harr,lean-ctx}\
```

The Windows installer adds `%LOCALAPPDATA%\Harr\bin` to the **user** `PATH`. Enabled registry entries with `lifecycle = service` map to non-elevated per-user logon Scheduled Tasks; Linux maps them to `harr-mcp@<name>.service`; macOS maps them to per-user LaunchAgents. Disabled service MCP lifecycle resources are stopped/removed from the active Harr configuration.



## Harr Doctor

`harr status` is the fast configured/installed snapshot. `harr doctor` proves
the managed route end to end: launcher/config ownership, host routing, secrets
without revealing their values, runtime readiness, downstream MCP catalogs, a
fresh isolated LeanCTX gateway, and only explicitly registry-declared read-only
probes.

Use a focused check when one component is suspect:

```text
harr doctor gitlab
harr doctor redash
```

A disabled catalog component is reported as `SKIP`; doctor does not demand its
configuration or credentials. `--local` skips downstream/API probes,
`--json` emits the stable machine-readable report, and `--strict` makes WARN
non-zero.

Diagnosis never mutates. Repair requires an explicit `--repair`; inspect the
same plan without changing state with `--repair --dry-run`. V1 performs only
deterministic Harr-owned R1 repairs with a private safety snapshot and
post-repair verification. Credential changes and user-owned shadow MCP cleanup
are never automatic. Targeted R2 runtime repair and R3 stale-child termination
fail closed as `BLOCKED` until Harr can prove a narrowly scoped install or host
respawn path.

## Commands

```text
harr status
harr doctor
harr doctor gitlab
harr doctor --local
harr doctor --json
harr doctor --strict
harr doctor --repair --dry-run
harr doctor --repair
harr hosts status
harr agents status
harr leanctx status
harr workspace show
harr workspace list
harr workspace add PATH
harr workspace remove PATH
harr workspace prune [--dry-run] [--all]

harr install all
harr install leanctx
harr install mcp

harr mcp available
harr mcp list
harr mcp configure
harr mcp configure none
harr mcp configure all
harr mcp configure gitlab,grafana,kibana,jira      # replace the whole optional set
harr mcp add gitlab,grafana
harr ein configure                          # configure named executor instances
harr mcp remove grafana
harr mcp remove all                          # keep required MCPs only

harr secret status
harr secret set gitlab
harr secret set grafana
harr secret set kibana
harr secret set jira
harr secret unset gitlab
harr secret unset grafana
harr secret unset kibana

harr git <git-arguments>
harr git -C /absolute/repository/path <git-arguments>

harr uninstall
```

`harr mcp available` shows the full catalog and whether each entry is required/optional and enabled/disabled. `harr mcp list` lists the currently enabled downstream MCPs. `harr mcp add`/`remove` incrementally mutate the saved optional set while preserving every other choice. `harr mcp configure` opens the same cross-platform checklist used by first install; its optional argument replaces the complete optional set non-interactively.

Lifecycle commands apply only to **enabled** registry entries with `lifecycle = service`; on-demand stdio MCPs such as CodeGraph are spawned by LeanCTX when called.

Changing the selection reapplies the effective registry, selected runtime package set, LeanCTX gateway, lifecycle registration, global policy and Harr diagnostic skill. Existing env/secret files for disabled MCPs are deliberately preserved.



## MCP and tool infrastructure

### MCP registry

`common/mcp/registry.json` is the full extension-point catalog for Harr-managed MCPs. The shared selector writes the chosen subset to the generated effective registry. The common manager then generates downstream LeanCTX server blocks, npm package set, local env files, component status and secret-memento wiring from **that selected subset**.

Useful registry metadata is intentionally small:

```text
required:   true | false
label:      short selector label
description: selector/help description
transport:  stdio | http
lifecycle:  on-demand | service
runtime:    npm package | bundled Python bridge | command already available in PATH
secret:     env for local services | LeanCTX secret_env | secret_headers
skill_reference: optional Harr diagnostic reference owned by that MCP
```

Platform adapters implement only what differs by OS: executable paths, process/service lifecycle and rollback ownership. This keeps an MCP declaration shared instead of repeating it in every installer.

A new ordinary optional MCP therefore appears automatically in the selector after updating Harr and stays disabled until chosen. A required MCP is automatically included and cannot be toggled off.


### Codex MCP registration

Codex uses `${CODEX_HOME:-~/.codex}/config.toml` on Linux/macOS. On Windows it uses `%CODEX_HOME%` when explicitly set and otherwise `%USERPROFILE%\.codex\config.toml`.

Harr owns only the `lean-ctx` MCP registration. Its command is an absolute launcher path:

```text
Linux/macOS: ~/.local/bin/lean-ctx
Windows:     %LOCALAPPDATA%\Harr\bin\lean-ctx.cmd
```

The absolute launcher path is intentional: desktop/IDE hosts do not have to inherit Harr's bin directory in `PATH`.

Harr keeps the server default at `default_tools_approval_mode = "auto"`, but explicitly sets `approval_mode = "approve"` for Harr's normal trusted investigation surface: `ctx_read`, `ctx_search`, `ctx_glob`, `ctx_shell` and `ctx_tools`. `ctx_call` remains on `auto` as the uncommon-capability escape hatch. The shared Codex writer restores these settings after the official `codex mcp add` writer if necessary.

When a `codex` CLI is available, Harr uses the official MCP writer. If the host does not expose a `codex` CLI, the shared `common/hosts/codex-config.py` uses a narrow TOML fallback that rewrites only the `mcp_servers.lean-ctx` table and validates the complete resulting file with Python `tomllib`.

All unrelated Codex settings and MCPs remain in place. The entire pre-Harr `config.toml` is part of the clean rollback snapshot.

OpenCode uses the shared `common/hosts/opencode-config.py`; its global config is `${XDG_CONFIG_HOME:-~/.config}/opencode/opencode.jsonc` on Linux/macOS and `%USERPROFILE%\.config\opencode\opencode.jsonc` on Windows unless `XDG_CONFIG_HOME` is explicitly set. Harr removes only retired/Harr-owned workflow pieces and preserves unrelated providers, plugins, MCPs and agents. On supported Linux OpenCode installations it also maintains one managed Harr Workspace plugin entry in `plugins` and reports skip reasons in `harr hosts status` when the plugin or OpenCode version is unavailable.

ZCode uses the shared `common/hosts/zcode-config.py` against `~/.zcode/cli/config.json`. Harr owns only `mcp.servers["lean-ctx"]` (absolute launcher path, `args: ["mcp"]`), preserves every other key and server, adopts a known pre-Harr bootstrap entry, and refuses to touch a foreign same-named server. Because ZCode policy keeps MCP calls minimal, no other Harr MCP is registered for ZCode: CodeGraph, the service MCPs and named Ein stay behind the LeanCTX gateway, and Workspace authority uses the `harr workspace` CLI through the native shell.



### CodeGraph project binding

CodeGraph is the required downstream MCP. It is declared as an on-demand stdio MCP in the common registry. The generated LeanCTX entry uses the generic runner, which starts the pinned CodeGraph runtime with `serve --mcp` while preserving the agent/LeanCTX working directory. CodeGraph therefore resolves the project-local `.codegraph` index without a machine-global project root.

The separate `codegraph` launcher remains installed for manual commands such as project initialization and status, and Harr's rendered `shell_allowlist_extra` includes `codegraph` so the documented `ctx_shell` recipe (`cwd=<exact root>`, `codegraph init`) works. The CodeGraph MCP gateway exposes only `codegraph_explore` (query-only); extra Workspace roots need their own `.codegraph/` index and are queried with `ctx_tools` `codegraph_explore` passing `projectPath`. If the wrong project is resolved, fix the host/LeanCTX cwd rather than adding per-project Harr configuration.



### GitLab

GitLab is **optional**. Enable it during install or later with:

```text
harr mcp add gitlab
```

For incremental changes prefer `harr mcp add gitlab` and `harr mcp remove gitlab`; these preserve every other selected optional MCP. Use `harr mcp configure` only when you want the interactive checklist or to replace the complete optional set explicitly.

GitLab is declared as an on-demand stdio MCP in the common registry and spawned by LeanCTX through the generic runner:

```text
LeanCTX -> harr-mcp-run gitlab -> zereight-mcp-gitlab
```

Harr exposes the full GitLab tool catalog behind LeanCTX:

```text
GITLAB_PERMISSION_MODE=full
GITLAB_TOOLSETS=all
```

LeanCTX gateway discovery is intentionally compact but not single-result: Harr uses `gateway.top_n = 3`. Discovery is ranked, so absence from one broad result is not proof that a GitLab capability is unavailable. When a workflow defines an expected downstream tool, Harr discovers it by its exact bare name, for example `create_merge_request` -> `gitlab::create_merge_request`; otherwise it uses a verb-and-object query. A related result is not a substitute for the expected tool. Harr refreshes and repeats the same query once before declaring an expected tool missing.

MR creation is treated as a combined Git + GitLab workflow. Git owns the repository and remote refs; GitLab MCP owns the MR API object. The MR source branch is the **current named local branch**, never its configured upstream. Publish it with ordinary Git through the host service and an explicit destination:

```text
harr git push --set-upstream <remote> HEAD:refs/heads/<current-local-branch>
harr git ls-remote <remote> refs/heads/<current-local-branch>
```

Read local `HEAD` before the push and require the exact remote ref SHA returned by `ls-remote` to match it. Verify that upstream is `<remote>/<current-local-branch>`. The explicit refspec prevents a stale feature-branch upstream such as `origin/master` from redirecting publication to protected `master` or determining the MR `source_branch`.

After publication, discover and call `gitlab::create_merge_request` with `source_branch=<current-local-branch>` and the separately determined target branch, then verify it through `gitlab::get_merge_request`. Never substitute `update_merge_request` for creation. GitLab repository-file APIs such as `create_branch`, `create_or_update_file`, and `push_files` create server-side refs or API commits; they must never mirror the local diff or replace Git transport.

Git commit author, GitLab MR author, assignee and reviewer are distinct. The MR author is the authenticated GitLab identity; requested assignees/reviewers are resolved to GitLab user IDs and verified on the resulting MR rather than assumed from a name.

The PAT is stored only locally under the Harr config root; the Harr LeanCTX wrapper supplies it through registry-defined secret-memento handling while GitLab is enabled. Host Git never reads or injects this PAT.

```text
harr secret set gitlab
harr secret status
harr secret unset gitlab
```

Disabling GitLab removes it from the gateway and agent policy/skill, but preserves its local env/secret files.



### Grafana

Grafana is **optional** and declared as an on-demand stdio MCP in the common registry. When enabled, the generated LeanCTX route is equivalent to:

```text
LeanCTX -> harr-mcp-run grafana -> uvx --offline mcp-grafana --transport stdio
```

`uvx` must be available in `PATH` only when Grafana is selected/used. Harr creates the non-secret local config from `common/mcp/grafana.env.example`:

```text
GRAFANA_URL=http://localhost:3000
```

Edit the installed `mcp/grafana.env` for your self-hosted Grafana URL. Store the service-account token separately:

```text
harr secret set grafana
harr secret status
```

The registry maps that secret to `GRAFANA_SERVICE_ACCOUNT_TOKEN` for the local Grafana MCP while Grafana is enabled. The token must not be placed in `grafana.env`, LeanCTX configuration, or the repository. Harr does not pass `--disable-write`.

For dashboard edits, prefer the compact patch-first flow:

```text
search_dashboards
  -> get_dashboard_summary
  -> targeted property/panel-query reads
  -> update_dashboard
```

Fetch a complete dashboard definition only when the targeted tools are insufficient.



### Kibana

Kibana is optional and provides read-only Elasticsearch investigation through an already reachable Kibana instance.

Route: LeanCTX -> harr-mcp-run kibana -> pinned smollgreymouse/kibana-agent fork -> Kibana /api/console/proxy -> Elasticsearch.

This is intended for environments where Kibana is reachable but Elasticsearch itself is private. Harr pins smollgreymouse/kibana-agent at commit 6334b36184d2d598d52339f6322fa1742b279f2f. The fork adds KIBANA_API_KEY authentication and constrains the Python MCP SDK to the v1 API used by kibana-agent.

Enable it with:

    harr mcp add kibana
    harr install mcp

Configure ~/.config/harr/mcp/kibana.env with one or more trusted endpoints:

    KIBANA_URL=https://kibana.example.com,https://kibana-staging.example.com

The first URL is the default. The MCP exposes `list_kibana_endpoints`, which
returns the configured URLs and default flag without exposing credentials, so
the model can inspect the list before choosing an environment. Network tools
accept an optional `kibana_url` and reject any URL not present in
`KIBANA_URL`.

A single stored `KIBANA_API_KEY` is shared by every URL. If endpoints require
different keys, store one comma-separated key per URL in the same order when
running `harr secret set kibana`. The MCP selects the matching key internally;
tokens are never returned to the model.

Store the API key separately:

    harr secret set kibana
harr secret set jira
    harr secret status

Harr injects the key as KIBANA_API_KEY only into the MCP process. The fork sends it to Kibana as Authorization: ApiKey and does not persist it in a kibana-agent profile.

The MCP exposes targeted read-only tools including list_kibana_endpoints, search_logs, count_documents, get_histogram, get_context, get_mapping, list_fields, list_aliases, list_data_views, tail_logs, raw_es_query, and get_discover_url. Exact Kibana Data View names/IDs are resolved to their underlying Elasticsearch title patterns before querying. Prefer targeted tools and keep index patterns, time windows, fields, and result sizes narrow. raw_es_query remains constrained by kibana-agent's read-only request guard.

See common/skills/harr/references/kibana.md for pinned-runtime and routing details.



### Z.ai service MCPs (Web Search, Web Reader, Zread)

These three optional MCPs are Z.ai's exclusive remote coding-plan services, reached directly over HTTPS by LeanCTX (no local runtime to install):

```text
LeanCTX -> https://api.z.ai/api/mcp/{web_search_prime,web_reader,zread}/mcp
```

Enable them with:

```text
harr mcp add websearch,webreader,zread
```

Authentication uses the GLM Coding Plan API key from z.ai. One key serves all three servers:

```text
harr secret set websearch
```

Harr stores the raw key under its private secrets directory and LeanCTX injects it as `Authorization: Bearer <key>` through a secret-header memento; the key never appears in configuration, logs or agent context. Because these servers are billed **per tool call** (1.2 credits per call under the GLM Coding Plan credit rules, independent of payload size), the doctor uses catalog-only probes and never spends a call; keep queries targeted and batch related lookups. See `common/skills/harr/references/{websearch,webreader,zread}.md`.

### Named Ein CLI executors

Ein is Harr's backend-neutral root→external-executor MCP bridge. Executors are configured
as **user-named instances**, independently from the service MCP checklist:

```text
harr ein configure
harr ein add --id NAME --adapter gigacode|opencode|codex|custom
harr ein list
harr ein test NAME
harr ein apply
```

Every enabled instance exposes exactly one public tool behind LeanCTX:

```text
<instance-name>::ein
```

The public actions are `start|resume|status|messages|wait|cancel`. The adapter
is fixed in the instance configuration; there is no root-visible backend
selector and no singleton `einherjar::worker`. Only root may invoke a named Ein tool. A direct user instruction is required before `start`, even when only one instance is configured; `resume` on the SAME session for the SAME delegated scope is transport continuation and does not require a second delegation prompt.

Instance configuration lives under
`~/.config/harr/einherjar/instances.json` (or the Harr/XDG config root).
Authentication remains owned by each external CLI. Custom command templates use
argv arrays rather than shell strings and may reference Harr-managed secret
files without embedding secret values in the instance registry.

The stable adapter specification is
[`docs/EINHERJAR_BRIDGE_CONTRACT.md`](docs/EINHERJAR_BRIDGE_CONTRACT.md).
GigaCode remains one adapter implementation; it is not a separate MCP catalog
entry, skill, or host registration. The retired `gigacode::gigacode` and
`einherjar::worker` routes are migration history only.

### Jira (Server/Data Center, local MCP)

Jira is optional. Harr launches [sooperset/mcp-atlassian](https://github.com/sooperset/mcp-atlassian) as a local stdio MCP behind LeanCTX and connects to the configured Jira REST API. The Jira server does **not** need its own MCP plugin or Atlassian Cloud support; Docker is not required.

1. Enable Jira through `harr mcp configure` (preserving other selected MCPs).
2. Run `harr install mcp` to prepare the `uvx` runtime.
3. Set `JIRA_URL=https://jira.company.example` in the Harr config root's `mcp/jira.env`.
4. Run `harr secret set jira` to securely store a Jira Server/Data Center Personal Access Token.
5. Restart the agent session to discover the `jira::*` tools via LeanCTX.

This default preset uses `JIRA_PERSONAL_TOKEN`; it requires a Jira version supporting personal access tokens. Older installations without PAT support require a separately tested authentication integration. For Jira Cloud, use the Cloud username/API-token method rather than this Server/DC preset. See `common/skills/harr/references/jira.md`.

### Git

Git is intentionally **not** a Harr MCP component. Use exact `git ...` commands through LeanCTX `ctx_shell` for ordinary local repository state/history/branches. Use `harr git <git-arguments>` for network operations. The command sends the current working directory and Git arguments to a loopback-only Harr user service, which executes the real Git process outside the agent sandbox with the service's terminal-session environment. Repository remotes, local Git configuration and SSH key selection remain unchanged.

On Linux the required `harr-git-host.service` is installed and started automatically. On macOS the equivalent `com.harr.git-host` LaunchAgent is installed and loaded. A private capability authenticates loopback requests; it never contains an SSH key. Harr passes the current terminal's valid `SSH_AUTH_SOCK` to the user service, and `harr status` reports whether that agent remains available.

Windows host Git is not claimed yet. Its current HTTPS/PAT compatibility transport remains platform-local until the real agent sandbox experiments in `docs/windows-git-host-handoff.md` are completed.

When GitLab is enabled, its stored PAT authenticates GitLab MCP API operations such as MRs, pipelines, jobs, issues and users through `ctx_tools`. It is not injected into Git. Git and `harr git` exclusively own commits, branches, remotes, fetch/push and remote-ref verification.



## Compact usage rules

The source of truth is one small platform-independent template:

```text
common/policy/tool-routing.template.md
```

Host adapters provide only host-specific tool ids/behavior:

```text
common/hosts/codex.env
common/hosts/opencode.env
```

The permanent policy always keeps the core token-saving rules:

- MCP for investigation; native host editor for edits;
- cross-file structure/flow/relationships/dependencies/architecture/impact -> **CodeGraph first**;
- CodeGraph calls sequentially; returned source counts as already read;
- missing exact evidence -> narrow LeanCTX read/search/glob/shell;
- ordinary local Git operations -> exact `git ...` commands through `ctx_shell`; Git network operations -> `harr git ...`; GitLab server/API objects -> `gitlab::*` through `ctx_tools`;
- known, non-editing uncommon LeanCTX capabilities -> `ctx_call`; never use it to discover edit/patch tools;
- read-only LeanCTX graph fallbacks (`ctx_callgraph`, `ctx_impact`, `ctx_graph`, `ctx_architecture`, `ctx_repomap`) -> `ctx_call` only when CodeGraph is unavailable/insufficient, with lazy details in `harr` skill `references/leanctx-graph.md`;
- public URL/PDF/RSS/YouTube fallback (`ctx_url_read`) -> `ctx_call` only when configured Harr web routes or native webfetch are unavailable/insufficient, with lazy details in `harr` skill `references/leanctx-url-read.md`;
- skill selection and memory recall follow the task automatically. When the task depends on an earlier project procedure or decision missing from context, the agent starts with a focused `ctx_knowledge` recall through `ctx_call`, checks the current prerequisites, and investigates any remaining gaps. Load `hug` for project knowledge details and `mun` for shared knowledge and session continuity. The `handoff` skill writes file handoffs.
- no broad repository inventory after CodeGraph;
- no duplicate gateway/direct investigation;
- build/test only on explicit request.

Optional service routing lines are generated only for the selected MCP set. For example, GitLab API routing does not exist when GitLab is disabled, Grafana dashboard guidance does not exist when Grafana is disabled, and Kibana investigation guidance does not exist when Kibana is disabled. Executor routing is generated separately from enabled named Ein instances; configuration alone never authorizes delegation.

Codex keeps MCP-first reads through LeanCTX (`ctx_read`, `ctx_search`, `ctx_glob`), with exact ranges for behavior-sensitive evidence. OpenCode uses native Read/Grep/Glob for exact source, and ZCode uses native Read plus `rg`/`grep`/`find` through `ctx_shell` because its embedded-search runtime withholds native Grep/Glob tools; both use CodeGraph (through `ctx_tools`) for cross-file navigation. Their LeanCTX MCP processes select named Harr host profiles advertising `ctx_shell`, `ctx_tools`, and `ctx_call` (archived shell recovery plus known non-editing memory capabilities `ctx_knowledge`, `ctx_memory`, `ctx_session`, `ctx_summary`, `ctx_package`), plus three read-only Workspace diagnostics automatically added by LeanCTX strict mode; memory capabilities are deliberately not added to `tools_enabled` and live behind `ctx_call`. Direct read/search/glob tools are not advertised and are therefore not mentioned as forbidden in host policies. The gateway and security boundaries are inherited from the shared config. The profile changes only the tools advertised by that host's MCP process and never changes the global profile or other agents' connections. `ctx_shell` keeps output bounded; `ctx_call(name="ctx_expand", arguments={"id":...})` retrieves archived output without requiring a directly advertised `ctx_expand` tool. Compressed/graph overviews do not prove runtime behavior: verify branches and invariants in exact native source. OpenCode keeps its direct `harr-workspace` MCP; ZCode uses the `harr workspace` CLI.

ZCode uses native Read and its editor for workspace files, and `ctx_shell` for content search (`rg`/`grep`), path discovery (`find`), and normal CLI work; native Bash is reserved for Harr Workspace bootstrap (`harr workspace`) because Workspace authority cannot depend on LeanCTX. CodeGraph and enabled service MCPs remain behind `ctx_tools`. Archived shell output is recovered by `ctx_call` invoking `ctx_expand` with the exact returned archive id; known non-editing memory capabilities use the same `ctx_call` route. Skill texts stay per-host, and host-only contracts live in optional `SKILL.<host>.md` variants.

The generated policy is the **entire Harr-owned global AGENTS file**, not a block merged into old rules. It includes the compact memory workflow for project knowledge (`hug`), shared/session layers (`mun`), `ctx_call` memory routing, and lazy reference loading.

```text
harr agents apply
harr agents status
```


## Diagnostic skills

`harr` and `lean-ctx` skills are diagnostic/reference material, not the normal routing prompt. Their descriptions explicitly discourage loading them for ordinary repository work.

Shared sources:

```text
common/skills/{harr,lean-ctx}/
```

They are installed globally for both Codex and OpenCode. The installed Harr skill is rendered against the same effective MCP registry as the global policy: optional command blocks and component reference files are omitted when that MCP is disabled. Other third-party skill directories are untouched.



## Token-economy benchmark

The reproducible A/B record is in [benchmarks/token-economy](benchmarks/token-economy/README.md).
It counts saved payloads with `tiktoken` 0.8.0 and the `o200k_base` encoding;
these are comparable payload counts, not provider billing telemetry or cached-token usage.

| Measurement | Native/direct | Harr/LeanCTX | Difference |
| --- | ---: | ---: | ---: |
| Persistent MCP tool catalog | 39,873 tokens / 216 tools | 1,328 tokens / 6 core tools | 38,545 fewer / 96.7% |
| Exact installer source read | 1,934 | 2,501 | 567 more / 29.3% |
| Installer symbol search | 490 | 271 | 219 fewer / 44.7% |
| Broad audit final prose | 3,089 | 3,443 | 354 more / 11.5% |

The large context saving comes from the small LeanCTX gateway surface, while
individual calls can legitimately be larger when the gateway preserves source
and adds evidence. The broad audit used a warm CodeGraph index and differs in
language and response structure, so its final-prose delta is not attributable
solely to Harr. The saved prompts, raw counts, reproduction command, and
methodological limitations are in the benchmark directory.
