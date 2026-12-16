export async function registerWorkspaceRpc({ ctx, sync, diagnostics }) {
  if (!ctx?.rpc || typeof ctx.rpc.register !== "function") {
    diagnostics?.debug?.("rpc.unavailable", "ctx.rpc.register is unavailable; read-only RPC skipped");
    return null;
  }
  try {
    const { HarrWorkspace } = await import("../rpc/index.js");
    const registration = await ctx.rpc.register(HarrWorkspace, {
      "workspace.getSnapshot": async () => sync.getSnapshot(),
      "workspace.getDiagnostics": async () => ({ events: diagnostics?.recent?.() || [] }),
    });
    diagnostics?.info?.("rpc.registered", "Registered read-only Workspace RPC v1");
    return registration || null;
  } catch (error) {
    diagnostics?.warn?.("rpc.register-error", `Cannot register Workspace RPC: ${error?.message || error}`);
    return null;
  }
}
