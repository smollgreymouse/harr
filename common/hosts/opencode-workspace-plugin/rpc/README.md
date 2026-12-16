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
