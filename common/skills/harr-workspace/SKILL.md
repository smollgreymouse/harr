---
name: harr-workspace
description: Synchronize the current agent session's already-known working folders with the Harr/LeanCTX Workspace, including explicit folders supplied after a rootless OpenCode/ZCode start. Use when the user asks to add, import, attach, or sync this session's roots, or when the agent creates a Git worktree/checkout that it will work in.
---
<!-- harr-managed-skill-v1 -->

# Harr Workspace session sync

Use this skill when the user asks the current agent/client to add **its own working folders** to Harr, or when an authorized task creates a new Git worktree/checkout that the agent must investigate or edit.

## Source of paths

Use only directories that are already explicit in the current session context:

- the current project/workspace root;
- additional workspace roots or working directories supplied by the host to this session (for example Codex extra/add-dir roots or OpenCode workspace roots);
- paths explicitly named by the user in the current request;
- the exact path returned by a successful Git worktree/checkout creation performed for the current user-authorized task.

Do **not** discover candidates by walking `$HOME`, listing sibling repositories, searching mounted filesystems, parsing unrelated process state, or guessing paths that were not already known to this session.

## Starting from a rootless global MCP

An OpenCode/ZCode MCP launched before a project is selected may be rootless because its inherited working directory is unsuitable, such as `$HOME`. If the user later provides the project path, that exact path is now known to the session and can be passed as `project` to `workspace_get` / `workspace_sync`; the direct Workspace control plane can initialize its store and register known additional folders. This sync does not grant access to the already-running rootless LeanCTX process. Restart/reconnect the host's MCP in the project context; Harr's default `auto` mode then binds the nearest Git root (or the project directory outside Git) after LeanCTX validates it. No explicit `HARR_WORKSPACE_ROOT` or per-project global configuration is needed.

If the host exposes only the current working directory and no additional roots, sync only that directory and report that no other session roots were available.

## Newly created Git worktrees

After a successful `git worktree add` / `harr git worktree add`, if the agent will work in that checkout, register its exact absolute directory **before** the first LeanCTX source search/read or shell command in the checkout. A worktree is not implicitly registered merely because its source repository is a Workspace root.

Use the **existing** direct `harr-workspace::workspace_get` and add-only `harr-workspace::workspace_sync`; pass `project` as the original, already-registered project root and `paths` as the new checkout path. Then confirm through `workspace_get` that the exact root is active. Do not derive `project` from the new, not-yet-authorized checkout or route Workspace control through `ctx_shell`. Do not sync `/tmp` or another broad parent in place of the exact checkout.

After the root is confirmed active, initialize CodeGraph for that checkout as described in [CodeGraph for newly attached roots](#codegraph-for-newly-attached-roots), before the first CodeGraph query for it.

If registration or verification fails, report the blocker and do not investigate the checkout with native search/read/shell as a fallback. An existing root remains unchanged. Do not register new worktrees unrelated to the authorized task.

## Execution boundary

Prefer the direct **Harr Workspace MCP** server `harr-workspace`. It intentionally runs outside the LeanCTX gateway so it can change the Workspace authority that LeanCTX itself consumes.

Use these tools when available:

- `harr-workspace::workspace_get` with the current project root;
- `harr-workspace::workspace_sync` with the current project root and the already-known session roots.

Do **not** route Workspace control through LeanCTX `ctx_shell`, `ctx_workspace_get`, or another LeanCTX MCP tool. A not-yet-authorized root cannot bootstrap its own authorization through LeanCTX.

If the direct `harr-workspace` MCP is unavailable, native `harr workspace ...` commands are a fallback only when the client has host filesystem access to Harr config. If native execution reports a read-only/sandbox denial for Harr state, stop and report that the Workspace control MCP is unavailable; do not weaken the sandbox.

## Action

1. Read the current Workspace with `harr-workspace::workspace_get`, passing the current project root as `project`.

2. Build the list of absolute working-folder paths already known to this session. Keep the current project root in the list; Harr will safely skip it as the primary root.

3. Call `harr-workspace::workspace_sync` once:

```text
project = /absolute/current/project
paths = [/absolute/current/project, /absolute/extra/root, ...]
```

`workspace_sync` only **adds** missing roots. It never removes existing roots. The server rejects filesystem root, the user home directory, and broad parents of the Workspace primary root. Harr canonicalizes paths, skips the primary root, already-present roots and duplicate inputs, and performs revisioned additions against the live Workspace store.

4. Read the Workspace again with `harr-workspace::workspace_get` and confirm which roots are active. If Harr returns Workspace `warnings`, surface them to the user together with any provided `remove_command`; do not remove a warned root automatically.

5. For each newly added code root, initialize CodeGraph as described below before the first CodeGraph query. Then report which roots were added or skipped and the initialization outcome.

## OpenCode References

On OpenCode, additional configured Workspace roots are also projected as native project **References** by the Harr OpenCode workspace plugin (when it is active for the primary project). Harr Workspace remains the sole source of truth:

- Add/remove roots only through Harr Workspace (`harr-workspace::workspace_sync`, `harr workspace add|remove|sync`); do not hand-edit References to add or remove Workspace roots.
- Existing OpenCode sessions receive a `<system-update>` delta on the next prompt when References change; a restart is not required. References without a description are not advertised in instructions.
- Missing/inactive configured roots stay registered with warnings; remove them explicitly with `harr workspace remove`.
- This PR has **no OpenCode Workspace UI panel**; the current Workspace panel is Codex-only and an OpenCode Desktop GUI is future work. For OpenCode use the CLI/MCP paths above.
- References do not grant filesystem permissions: OpenCode `external_directory`/edit rules and agent restrictions still apply. Review/diff in OpenCode only sees the primary Git project, not edits in extra roots.

## CodeGraph for newly attached roots

Whenever `workspace_sync` adds a code subproject root or a newly created Git worktree, initialize CodeGraph after `workspace_get` confirms that exact root is active and before the first CodeGraph query for it:

- Run `codegraph init` via `ctx_shell` with `cwd` set to the exact new root (Harr's rendered shell allowlist permits `codegraph`; the CodeGraph MCP `ctx_tools` surface is query-only and cannot initialize an index).
- Query that root via `ctx_tools` `codegraph::codegraph_explore` with `projectPath` set to the exact root after its `.codegraph/` index exists.
- A Git worktree needs its own index. Reuse an existing usable index when that exact directory already has one.
- If initialization fails, report the CodeGraph error and keep the confirmed Workspace registration in place.
- If the session started rootless, reconnect LeanCTX to the selected project before initializing CodeGraph.

## Cooperative owner notes

Before you start editing inside a registered checkout, read its owner note and, when starting real changes, claim it for your task identity; at the end of the task release your own note:

- `harr-workspace::workspace_owner_get` with `project` (registered root) and `root` (the exact checkout path);
- `harr-workspace::workspace_owner_claim` with `project`, `root` and a stable `owner_id` for this task (plus an optional human-readable `owner_label`);
- `harr-workspace::workspace_owner_release` with your own `owner_id` when done.

If the note belongs to another task, the claim returns `confirmation_required` with the current owner. Ask the user, and only after they agree re-claim with `take_over_from` set to the shown `owner_id`; if the answer says `owner_changed`, re-run get and ask again. The note is a courtesy marker — not a lease, lock or proof that the other task stopped — and releasing is only possible for your own `owner_id`.

### CLI fallback

For a non-sandboxed host that does not have the direct MCP registration, the equivalent commands are:

```text
harr workspace show
harr workspace sync /absolute/current/project /absolute/extra/root ...
harr workspace owner get /absolute/checkout
harr workspace owner claim /absolute/checkout --owner-id <task-id> --owner-label <label>
harr workspace owner release /absolute/checkout --owner-id <task-id>
harr workspace show
```

## Boundaries

- Never remove a Workspace root unless the user separately asks for removal.
- Never add `$HOME`, `/`, broad parent directories, or unrelated repositories merely because they are readable.
- Do not claim that adding a root grants the agent OS/sandbox permissions. It only authorizes that root inside Harr-managed LeanCTX; the client may still be unable to read/write it because of its own sandbox.
- When LeanCTX is already bound to the same primary root, do not restart Codex/OpenCode or LeanCTX after a successful sync; the live Workspace store makes added roots available to the next request. A rootless LeanCTX process remains rootless after sync and must be restarted/reconnected in the selected project context before it can access those folders.
