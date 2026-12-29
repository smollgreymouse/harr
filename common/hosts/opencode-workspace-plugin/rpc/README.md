# Harr Workspace RPC v1 (OpenCode plugin)

Read-only RPC contract for the Harr Workspace OpenCode server plugin. It is
defined in `rpc/index.js` with `Rpc.define` from `@opencode/plugin/rpc` and is
registered in the server plugin only when `ctx.rpc.register` is available.

## Identity

- Contract id: `harr-workspace`
- Package name: `harr-workspace` (stable identity; do not rename)
- Export: `./rpc` → `rpc/index.js`

The contract id is unique to this plugin. Future GUI or client code imports the
contract token and calls it through an OpenCode client / `ctx.client.rpc`.

## Methods (v1, read-only)

### `workspace.getSnapshot`

Input: `{}`

Output: `WorkspaceSnapshot`

```text
WorkspaceSnapshot {
  location: string,
  storeId?: string,
  workspaceId?: string,
  revision?: number,
  primary?: string,
  roots: [{
    canonicalPath: string,
    alias?: string,
    description: string,
    state: "configured" | "missing" | "covered-by-user"
  }],
  status: "active" | "no-store" | "error",
  error?: string
}
```

The server substitutes the calling plugin Location; clients cannot request
another project's snapshot.

### `workspace.getDiagnostics`

Input: `{}`

Output: `{ events: LogEvent[] }`

```text
LogEvent {
  ts: string,
  level: "debug" | "info" | "warn" | "error",
  code: string,
  message: string,
  location: string
}
```

Events are bounded (in-memory ring buffer) and never contain file contents or
secrets.

### `workspace.refresh`

Input: `{}`

Output: `WorkspaceRefreshResult`

```text
WorkspaceRefreshResult {
  ok: boolean,
  mode: "observe" | "write" | "disabled",
  status: "active" | "unavailable" | "closed" | "unsupported",
  reason: string,
  changed: boolean,
  snapshot: {
    status: string,
    error?: string,
    primary: string,
    hash: string,
    dirCount: number,
    dirs: [{ canonical: string, origin: "primary" | "reference" | "selection" | "worktree" }],
    projectIDs: string[],
    collectedAt: string?
  },
  pending: [{ canonical, origin, reason, ts }],
  storeRevision?: number,
  error?: string
}
```

Forces a full observation of the fork's native multi-root state (session main
selections, references, worktrees of the involved projects) and returns the
canonical directory set plus the pending diff against the Workspace store.

The bridge has three `nativeBridge` modes (managed plugin option):

- `observe` — records the diff into the WAL sidecar only; `pending` is the exact
  set a write mode would add. `pending` survives restarts.
- `write` — after each observation, non-empty `pending` is flushed through the
  standard `harr workspace sync` CLI (`harrBin` plugin option; primary passed
  first), then the store is re-read to verify every path landed. Successful
  paths move to the WAL `applied` history; failures stay `pending` with
  diagnostics (`bridge.flush-error` / `bridge.flush-verify-failed`) and are
  retried on the next trigger. In write mode the Plugin does NOT inject
  References into the host (the reference sync runs with `inject: false`,
  withdraws the ownership journal once and installs no store watcher) — the
  host's native root state is the source and the store is its mirror.
- `disabled` — no bridge; legacy reference injection only.

The refresh + verify step after an externally created `git worktree` is
`workspace.refresh` followed by reading `pending`/diagnostics (or simply
waiting for the ≤30s poll in write mode) — in write mode it replaces manual
path registration for OpenCode sessions.

## Event (v1)

### `workspace.changed`

```text
{
  location: string,
  storeId?: string,
  revision?: number,
  added: [{ alias: string, path: string }],
  removed: [{ alias: string, path: string }],
  error?: string
}
```

Emitted after a successful reconcile/reload and on fail-closed conditions with
an `error` field. OpenCode RPC events are live-only: disconnected subscribers
miss events. External clients receive events from every Location, so consumers
must filter by `event.location` and fetch a fresh `workspace.getSnapshot()` on
connect/reconnect.

## Mutation rule (future PRs)

RPC v1 is intentionally read-only. Any future `requestAddRoot` /
`requestRemoveRoot` method must go through the existing Harr Workspace
authority, i.e. invoke `harr workspace add|remove <path> --expected-revision
<rev>` (CAS) or the existing Workspace control plane; it must never write the
Workspace store directly and must never become a second source of truth for
allowed roots. The plugin's reference reconciler observes the resulting store
change through its watcher.

## Future GUI part (not in this PR)

A future OpenCode Desktop GUI plugin part (`./gui-experimental`, prebuilt CJS
bundle built/committed at release time) shares this package, `plugins` entry and
options. It calls `ctx.client.rpc(HarrWorkspace)` to read snapshots/diagnostics,
filters `workspace.changed` by location, and initiates future mutations only via
the Harr Workspace CAS path above.
