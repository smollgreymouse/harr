import fs from "node:fs";
import path from "node:path";
import { resolveWorkspaceIdentity } from "../core/identity.js";
import { createDiagnostics } from "../core/diagnostics.js";
import { createWorkspaceReferenceSync } from "./references.js";
import { registerStrictPermissionHook } from "./permissions.js";
import { registerWorkspaceRpc } from "./rpc.js";

function normalizeOptions(raw) {
  const value = raw && typeof raw === "object" && !Array.isArray(raw) ? raw : {};
  const pollIntervalMs = Number.isInteger(value.pollIntervalMs) && value.pollIntervalMs > 0
    ? value.pollIntervalMs
    : 30000;
  return {
    pollIntervalMs,
    strictWorkspaceAccess: value.strictWorkspaceAccess === true,
  };
}

function projectDirectory(ctx) {
  const location = ctx?.location;
  const project = location?.project;
  const candidate = project?.directory || project?.canonical || location?.directory;
  return typeof candidate === "string" && candidate.trim() ? candidate : "";
}

export default {
  id: "harr-workspace",
  async setup(ctx) {
    const rawDirectory = projectDirectory(ctx);
    if (!rawDirectory) return () => {};
    const options = normalizeOptions(ctx?.options);
    let identity;
    try {
      identity = resolveWorkspaceIdentity(rawDirectory, { fs, path });
    } catch {
      return () => {};
    }
    if (!fs.existsSync(identity.storePath)) {
      // No Harr Workspace store for this project: complete no-op, never create
      // or reconcile a store from a plugin.
      return () => {};
    }
    const diagnostics = createDiagnostics({
      location: identity.project,
      logPath: identity.logPath,
      fs,
      path,
    });
    const sync = createWorkspaceReferenceSync({
      ctx,
      identity,
      options,
      diagnostics,
      fs,
      path,
    });
    const started = await sync.start();
    if (!started) {
      sync.cleanup();
      return () => {};
    }
    const permissionRegistration = await registerStrictPermissionHook({
      ctx,
      getAllowlist: sync.getAllowlist,
      diagnostics,
      enabled: options.strictWorkspaceAccess,
    });
    const rpcRegistration = await registerWorkspaceRpc({ ctx, sync, diagnostics });
    const removeListener = sync.addChangeListener((payload) => {
      try {
        rpcRegistration?.events?.emit?.("workspace.changed", {
          location: payload.location,
          storeId: payload.storeId,
          revision: payload.revision,
          added: payload.added,
          removed: payload.removed,
        });
      } catch (error) {
        diagnostics.warn("rpc.event-error", `Cannot emit workspace.changed: ${error?.message || error}`);
      }
    });
    let closed = false;
    return async () => {
      if (closed) return;
      closed = true;
      try {
        removeListener();
      } catch {
        // Best-effort cleanup.
      }
      sync.cleanup();
      try {
        if (permissionRegistration && typeof permissionRegistration.dispose === "function") {
          await permissionRegistration.dispose();
        }
      } catch {
        // Best-effort cleanup.
      }
      try {
        if (rpcRegistration && typeof rpcRegistration.dispose === "function") {
          await rpcRegistration.dispose();
        }
      } catch {
        // Best-effort cleanup.
      }
    };
  },
};
