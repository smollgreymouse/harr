import fsDefault from "node:fs";
import pathDefault from "node:path";
import { canonicalPath } from "../core/identity.js";
import { readWorkspaceStore } from "../core/store-reader.js";
import { buildWorkspaceSnapshot } from "../core/snapshot.js";
import { emptyJournal, readJournal, writeJournal } from "../core/ownership.js";
import { reconcileWorkspaceRefs } from "../core/reconcile.js";

function normalizeMergedList(result) {
  const data = Array.isArray(result?.data) ? result.data : Array.isArray(result) ? result : [];
  return data.map((entry) => {
    if (Array.isArray(entry)) return { name: entry[0], path: entry[1]?.path || "", source: entry[1] };
    return entry;
  });
}

function desiredKey(desired) {
  return JSON.stringify((desired || []).map((item) => [item.alias, item.path, item.description]));
}

function addNotification(listener, fn) {
  if (typeof fn !== "function") return () => {};
  listener.push(fn);
  return () => {
    const index = listener.indexOf(fn);
    if (index >= 0) listener.splice(index, 1);
  };
}

export function createWorkspaceReferenceSync({
  ctx,
  identity,
  options = {},
  diagnostics,
  fs = fsDefault,
  path = pathDefault,
  canonicalize = canonicalPath,
  now = () => new Date(),
  watch = fs.watch,
  setIntervalFn = setInterval,
  clearIntervalFn = clearInterval,
  inject = true,
}) {
  const location = identity.project;
  const listeners = [];
  let registration = null;
  let watcher = null;
  let timer = null;
  let closed = false;
  let refreshing = false;
  let pendingReason = null;
  let currentDesired = [];
  let currentSnapshot = buildWorkspaceSnapshot({
    location,
    identity,
    storeResult: { ok: false, missing: true },
    journal: emptyJournal(identity.digest),
    fs,
  });
  let currentJournal = emptyJournal(identity.digest);
  let allowlist = [identity.project];
  let lastAcceptedKey = null;
  let lastGoodStore = null;

  const deps = { fs, path, canonicalPath: canonicalize };

  async function mergedReferences() {
    if (!ctx?.reference || typeof ctx.reference.list !== "function") return [];
    const listed = await ctx.reference.list();
    return normalizeMergedList(listed);
  }

  function setAllowlistFromMerged(merged) {
    const roots = [identity.project];
    for (const item of merged || []) {
      const raw = item?.path || item?.source?.path || "";
      if (!raw) continue;
      const canonical = canonicalize(raw, deps);
      if (canonical && !roots.includes(canonical)) roots.push(canonical);
    }
    allowlist = roots;
  }

  function computeDesiredTransform() {
    const transform = async (editor) => {
      const existing = typeof editor.list === "function" ? editor.list() : Array.isArray(editor.list) ? editor.list : [];
      diagnostics?.debug?.("references.transform", `Replaying ${currentDesired.length} Reference(s) for ${location}`);
      for (const ref of currentDesired) {
        editor.add(ref.alias, {
          type: "local",
          path: ref.path,
          description: ref.description,
        });
      }
      return existing;
    };
    return transform;
  }

  async function applyState(reason, { initial = false } = {}) {
    const read = readWorkspaceStore(identity.storePath, identity.project, deps);
    const journalRead = readJournal(identity.sidecarPath, identity.digest, deps);
    if (!read.ok) {
      if (read.missing) {
        if (!initial) {
          diagnostics?.error?.("workspace-store-missing", "Harr Workspace store disappeared; preserving last valid References");
        }
        return false;
      }
      diagnostics?.error?.(read.error.code, read.error.message);
      return false;
    }
    if (!journalRead.ok) {
      diagnostics?.error?.(journalRead.error.code, journalRead.error.message);
      return false;
    }

    const storeKey = JSON.stringify({
      id: read.store.id,
      revision: read.store.revision,
      primary: read.store.primary,
      additional: read.store.additional,
    });
    if (!initial && storeKey === lastAcceptedKey) return true;

    const mergedBefore = await mergedReferences();
    const snapshotBase = buildWorkspaceSnapshot({
      location,
      identity,
      storeResult: read,
      journal: journalRead.journal,
      fs,
    });
    const reconciled = reconcileWorkspaceRefs({
      location,
      identity,
      store: read.store,
      snapshot: {
        ...snapshotBase,
        primary: read.store.primary,
        additional: read.store.additional,
        workspaceId: read.store.id,
        revision: read.store.revision,
      },
      mergedRefs: mergedBefore,
      journal: journalRead.journal,
      canonicalPath: canonicalize,
      now,
    });
    const changed = initial || desiredKey(reconciled.desired) !== desiredKey(currentDesired);
    currentDesired = reconciled.desired;
    currentJournal = reconciled.journal;
    currentSnapshot = buildWorkspaceSnapshot({
      location,
      identity,
      storeResult: read,
      journal: currentJournal,
      fs,
    });
    lastAcceptedKey = storeKey;
    lastGoodStore = read.store;

    if (!initial && !changed) {
      diagnostics?.debug?.("references.noop", `Workspace revision ${read.store.revision} unchanged for ${location}`);
      return true;
    }

    if (!inject) {
      // Write mode: the bridge mirrors the host's native roots into the store,
      // so harr must NOT push References into the host. Withdraw any
      // harr-owned journal state once and keep snapshot/allowlist driven by
      // the store plus the host's own (non-injected) references.
      const previouslyManaged = journalRead.journal.managed.filter((entry) => entry.state === "managed").length;
      currentJournal = {
        schemaVersion: currentJournal.schemaVersion,
        digest: identity.digest,
        workspaceId: read.store.id,
        revision: read.store.revision,
        managed: [],
        appliedAt: now().toISOString(),
      };
      currentSnapshot = buildWorkspaceSnapshot({
        location,
        identity,
        storeResult: read,
        journal: currentJournal,
        fs,
      });
      setAllowlistFromMerged([
        ...mergedBefore,
        ...read.store.additional.map((additionalPath) => ({ path: additionalPath })),
      ]);
      const write = writeJournal(identity.sidecarPath, currentJournal, deps);
      if (!write.ok) diagnostics?.error?.(write.error.code, write.error.message);
      if (initial && previouslyManaged > 0) {
        diagnostics?.info?.(
          "references.withdrawn",
          `Injection disabled (write mode): withdrew ${previouslyManaged} harr-owned Reference(s) for ${location}`,
        );
      }
      for (const warning of reconciled.actions.warnings) {
        diagnostics?.warn?.(warning.code, `${warning.message}${warning.path ? ` (${warning.path})` : ""}`);
      }
      diagnostics?.info?.(
        "references.applied",
        `Workspace revision ${read.store.revision}: injection off (write mode), ${read.store.additional.length + 1} store root(s) observed (${reason})`,
      );
      return true;
    }

    if (!ctx?.reference || typeof ctx.reference.transform !== "function") {
      diagnostics?.error?.("references-api-missing", "OpenCode ctx.reference.transform is unavailable");
      return false;
    }
    if (!registration) {
      try {
        registration = await ctx.reference.transform(computeDesiredTransform());
      } catch (error) {
        diagnostics?.error?.("references-transform-error", `Cannot register Reference transform: ${error?.message || error}`);
        return false;
      }
    }
    try {
      if (typeof ctx.reference.reload === "function") await ctx.reference.reload();
    } catch (error) {
      diagnostics?.error?.("references-reload-error", `Cannot reload References: ${error?.message || error}`);
      return false;
    }
    const mergedAfter = await mergedReferences();
    setAllowlistFromMerged(mergedAfter);

    const write = writeJournal(identity.sidecarPath, currentJournal, deps);
    if (!write.ok) diagnostics?.error?.(write.error.code, write.error.message);
    for (const warning of reconciled.actions.warnings) {
      diagnostics?.warn?.(warning.code, `${warning.message}${warning.path ? ` (${warning.path})` : ""}`);
    }
    for (const root of currentSnapshot.roots) {
      if (root.state === "missing") {
        diagnostics?.warn?.("workspace-root-missing", `Configured root is missing: ${root.canonicalPath}`);
      }
    }
    diagnostics?.info?.(
      "references.applied",
      `Workspace revision ${read.store.revision}: ${currentDesired.length} managed Reference(s), ${reconciled.actions.added.length} added, ${reconciled.actions.removed.length} removed (${reason})`,
    );
    const payload = {
      location,
      storeId: identity.digest,
      revision: read.store.revision,
      added: reconciled.actions.added,
      removed: reconciled.actions.removed,
    };
    for (const listener of [...listeners]) {
      try {
        listener(payload);
      } catch (error) {
        diagnostics?.warn?.("references.listener-error", `Reference change listener failed: ${error?.message || error}`);
      }
    }
    return true;
  }

  async function refresh(reason) {
    if (closed) return;
    if (refreshing) {
      pendingReason = reason;
      return;
    }
    refreshing = true;
    try {
      await applyState(reason, { initial: false });
    } catch (error) {
      diagnostics?.error?.("references.refresh-error", `Reference refresh failed: ${error?.message || error}`);
    } finally {
      refreshing = false;
      if (pendingReason && !closed) {
        const nextReason = pendingReason;
        pendingReason = null;
        void refresh(nextReason);
      }
    }
  }

  function scheduleRefresh(reason) {
    void refresh(reason);
  }

  function startWatcher() {
    if (watcher || timer) return;
    try {
      if (typeof watch === "function") {
        watcher = watch(identity.storeDir, { persistent: false }, (_event, filename) => {
          if (!filename) return scheduleRefresh("watch");
          const name = String(filename);
          if (name === path.basename(identity.storePath)) scheduleRefresh("watch");
        });
      }
    } catch (error) {
      diagnostics?.warn?.("references.watch-error", `Cannot watch Workspace store directory: ${error?.message || error}`);
    }
    const pollMs = Number.isInteger(options.pollIntervalMs) && options.pollIntervalMs > 0 ? options.pollIntervalMs : 30000;
    try {
      timer = setIntervalFn(() => scheduleRefresh("timer"), pollMs);
      if (timer && typeof timer.unref === "function") timer.unref();
    } catch (error) {
      diagnostics?.warn?.("references.timer-error", `Cannot start Workspace poll timer: ${error?.message || error}`);
    }
  }

  async function start() {
    const ok = await applyState("initial", { initial: true });
    if (!ok) return false;
    // Injection watches the store to re-push References; in write mode the
    // bridge owns the store direction, so the watcher/poll are not installed.
    if (inject) startWatcher();
    return true;
  }

  function cleanup() {
    if (closed) return;
    closed = true;
    try {
      if (watcher && typeof watcher.close === "function") watcher.close();
    } catch {
      // Best-effort cleanup.
    }
    watcher = null;
    try {
      if (timer) clearIntervalFn(timer);
    } catch {
      // Best-effort cleanup.
    }
    timer = null;
    try {
      if (registration && typeof registration.dispose === "function") void registration.dispose();
    } catch {
      // Best-effort cleanup.
    }
    registration = null;
    diagnostics?.info?.("references.cleanup", `Stopped Workspace References sync for ${location}`);
  }

  return {
    start,
    refresh,
    cleanup,
    getSnapshot: () => currentSnapshot,
    getAllowlist: () => [...allowlist],
    getJournal: () => currentJournal,
    getStore: () => lastGoodStore,
    isClosed: () => closed,
    addChangeListener: (fn) => addNotification(listeners, fn),
  };
}
