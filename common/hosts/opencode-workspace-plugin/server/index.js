import fs from "node:fs";
import path from "node:path";
import { resolveWorkspaceIdentity, canonicalPath } from "../core/identity.js";
import { createDiagnostics } from "../core/diagnostics.js";
import { createWorkspaceReferenceSync } from "./references.js";
import { createWorkspaceNativeBridge } from "./native-bridge.js";
import { registerStrictPermissionHook } from "./permissions.js";
import { registerWorkspaceRpc } from "./rpc.js";

const NATIVE_BRIDGE_MODES = new Set(["observe", "write", "disabled"]);

function normalizeOptions(raw) {
  const value = raw && typeof raw === "object" && !Array.isArray(raw) ? raw : {};
  const pollIntervalMs = Number.isInteger(value.pollIntervalMs) && value.pollIntervalMs > 0
    ? value.pollIntervalMs
    : 30000;
  return {
    pollIntervalMs,
    strictWorkspaceAccess: value.strictWorkspaceAccess === true,
    // observe: record the native diff in the WAL only; write: flush pending
    // through `harr workspace sync` and disable Reference injection; disabled:
    // no bridge, legacy injection only. The deployed value comes from the
    // managed plugin options (opencode-config.py), never from agent input.
    nativeBridge: NATIVE_BRIDGE_MODES.has(value.nativeBridge) ? value.nativeBridge : "observe",
    harrBin: typeof value.harrBin === "string" ? value.harrBin : "",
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
      // Write mode: the bridge mirrors native roots into the store, so the
      // reference sync must not push References into the host.
      inject: options.nativeBridge !== "write",
    });
    // Live 1.4.8 report: ctx.reference.reload can hang during headless
    // activation (transform registers, reload never settles), and the bridge
    // must not be gated on the reference sync. Start the sync without
    // awaiting it, then give it a short grace period before wiring the rest;
    // the sync keeps running either way and its dispose stays in cleanup().
    const syncStarted = sync.start().catch((error) => {
      diagnostics?.warn?.("sync.start-error", `Workspace reference sync failed to start: ${error?.message || error}`);
      return false;
    });
    let bridge = null;
    if (options.nativeBridge !== "disabled") {
      bridge = createWorkspaceNativeBridge({
        ctx,
        identity,
        options: {
          ...options,
          // A successful write-mode flush changes the store; refresh the
          // sync snapshot/allowlist right away so RPC readers see it.
          onFlushed: () => {
            void sync.refresh("bridge-flush");
          },
        },
        diagnostics,
        fs,
        path,
        canonicalize: (raw) => canonicalPath(raw, { fs, path }),
      });
      await bridge.start();
    }
    const started = await Promise.race([
      syncStarted,
      new Promise((resolve) => {
        const timer = setTimeout(() => resolve(null), 5000);
        if (typeof timer === "object" && timer && typeof timer.unref === "function") timer.unref();
      }),
    ]);
    if (started === false) {
      sync.cleanup();
      if (bridge) bridge.cleanup();
      return () => {};
    }
    const permissionRegistration = await registerStrictPermissionHook({
      ctx,
      getAllowlist: sync.getAllowlist,
      diagnostics,
      enabled: options.strictWorkspaceAccess,
    });
    const rpcRegistration = await registerWorkspaceRpc({ ctx, sync, bridge, diagnostics, mode: options.nativeBridge });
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
      if (bridge) bridge.cleanup();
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
