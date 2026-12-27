export async function registerWorkspaceRpc({ ctx, sync, bridge, diagnostics, mode = "observe", loadDefinition } = {}) {
  if (!ctx?.rpc || typeof ctx.rpc.register !== "function") {
    diagnostics?.debug?.("rpc.unavailable", "ctx.rpc.register is unavailable; read-only RPC skipped");
    return null;
  }
  try {
    const load = loadDefinition || (async () => (await import("../rpc/index.js")).HarrWorkspace);
    const HarrWorkspace = await load();
    const registration = await ctx.rpc.register(HarrWorkspace, {
      "workspace.getSnapshot": async () => sync.getSnapshot(),
      "workspace.getDiagnostics": async () => ({ events: diagnostics?.recent?.() || [] }),
      "workspace.refresh": async () => {
        if (!bridge) {
          return {
            ok: false,
            mode,
            status: "unsupported",
            reason: "bridge-disabled",
            changed: false,
            snapshot: emptyBridgeSnapshot(),
            pending: [],
          };
        }
        const result = await bridge.refresh("rpc");
        return {
          ok: result.ok === true,
          mode,
          status: result.status || "active",
          reason: result.reason || "rpc",
          changed: result.changed === true,
          snapshot: bridge.getSnapshot(),
          pending: bridge.getPending(),
          ...(result.storeRevision !== undefined ? { storeRevision: result.storeRevision } : {}),
          ...(result.error ? { error: String(result.error) } : {}),
        };
      },
    });
    diagnostics?.info?.("rpc.registered", "Registered read-only Workspace RPC v1 (with native bridge refresh)");
    return registration || null;
  } catch (error) {
    diagnostics?.warn?.("rpc.register-error", `Cannot register Workspace RPC: ${error?.message || error}`);
    return null;
  }
}

function emptyBridgeSnapshot() {
  return {
    status: "unavailable",
    primary: "",
    hash: "",
    dirCount: 0,
    dirs: [],
    projectIDs: [],
    collectedAt: null,
  };
}
