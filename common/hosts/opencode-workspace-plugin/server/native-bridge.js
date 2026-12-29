import fsDefault from "node:fs";
import pathDefault from "node:path";
import { spawn } from "node:child_process";
import { readWorkspaceStore } from "../core/store-reader.js";
import { canonicalPath } from "../core/identity.js";
import { readBridgeWal, writeBridgeWal, mergeNativeDirs, diffAgainstStore, BRIDGE_WAL_MAX_APPLIED } from "../core/native.js";

const BRIDGE_EVENT_TYPES = Object.freeze([
  "session.root_selection.updated",
  "reference.updated",
  "worktree.updated",
  "worktree.resolved",
]);

const EVENT_REASONS = Object.freeze({
  "session.root_selection.updated": "root-selection",
  "reference.updated": "reference",
  "worktree.updated": "worktree",
  "worktree.resolved": "worktree-resolved",
});

function normalizeMergedList(result) {
  const data = Array.isArray(result?.data) ? result.data : Array.isArray(result) ? result : [];
  return data.map((entry) => {
    if (Array.isArray(entry)) return { name: entry[0], path: entry[1]?.path || "" };
    return { name: entry?.name || "", path: entry?.path || entry?.source?.path || "" };
  });
}

function normalizeWorktreeList(result) {
  const data = Array.isArray(result)
    ? result
    : Array.isArray(result?.data)
      ? result.data
      : Array.isArray(result?.worktrees)
        ? result.worktrees
        : [];
  return data.map((entry) => (typeof entry === "string" ? entry : entry?.directory || entry?.path || ""));
}

function normalizeSessionList(result) {
  const data = Array.isArray(result)
    ? result
    : Array.isArray(result?.data)
      ? result.data
      : Array.isArray(result?.sessions)
        ? result.sessions
        : [];
  return data.filter((session) => session && typeof session === "object");
}

/**
 * Resolve `outcome` when `call` settles ("ok" / the error), or "timeout"
 * after `ms`. The underlying call keeps running either way — the caller
 * guards re-entry with its own in-flight flag.
 */
function raceWithTimeout(call, ms, setTimeoutFn, clearTimeoutFn) {
  let timer = null;
  let outcome = "timeout";
  const delay = new Promise((resolve) => {
    timer = setTimeoutFn(resolve, Number.isInteger(ms) && ms > 0 ? ms : 10000);
    if (timer && typeof timer.unref === "function") timer.unref();
  });
  const watched = Promise.resolve()
    .then(() => call)
    .then(
      () => {
        outcome = "ok";
      },
      (error) => {
        outcome = error;
      },
    );
  const settled = Promise.race([watched, delay]).then(() => {
    if (timer) clearTimeoutFn(timer);
    return outcome;
  });
  return { settled, watched };
}

/**
 * Native-side bridge: observe and (in write mode) mirror.
 *
 * Mirrors the fork's native multi-root state (session main selection,
 * references, worktrees of the involved projects) into a canonical directory
 * set and records the diff against the Harr Workspace store into a WAL
 * sidecar. In `observe` mode the WAL is only recorded; in `write` mode the
 * bridge flushes pending paths through the standard `harr workspace sync`
 * CLI (never a direct store write), verifies by re-reading the store and
 * keeps an applied history for deterministic recovery. Failures stay pending
 * and are retried on the next trigger.
 */
export function createWorkspaceNativeBridge({
  ctx,
  identity,
  options = {},
  diagnostics,
  fs = fsDefault,
  path = pathDefault,
  canonicalize = (raw) => canonicalPath(raw, { fs: fsDefault, path: pathDefault }),
  setIntervalFn = setInterval,
  clearIntervalFn = clearInterval,
  setTimeoutFn = setTimeout,
  clearTimeoutFn = clearTimeout,
  now = () => new Date(),
  spawnFn = spawn,
}) {
  const walPath = path.join(identity.sidecarDir, `${identity.digest}.bridge-wal.json`);
  const debounceMs = Number.isInteger(options.debounceMs) && options.debounceMs >= 0 ? options.debounceMs : 250;
  const listTimeoutMs = Number.isInteger(options.listTimeoutMs) && options.listTimeoutMs > 0 ? options.listTimeoutMs : 5000;
  const flushTimeoutMs = Number.isInteger(options.flushTimeoutMs) && options.flushTimeoutMs > 0 ? options.flushTimeoutMs : 30000;
  const writeMode = options.nativeBridge === "write";
  const harrBin = typeof options.harrBin === "string" && options.harrBin.trim() ? options.harrBin.trim() : "harr";

  // The fork's ctx surfaces must never be able to stall observation (live
  // 1.4.8: reference.reload hung headless; list surfaces get the same guard).
  async function raceList(call, code) {
    let timer = null;
    let timedOut = false;
    try {
      const result = await Promise.race([
        Promise.resolve().then(call),
        new Promise((resolve) => {
          timer = setTimeoutFn(() => {
            timedOut = true;
            resolve(undefined);
          }, listTimeoutMs);
          if (timer && typeof timer.unref === "function") timer.unref();
        }),
      ]);
      if (timedOut) {
        diagnostics?.warn?.(`${code}-timeout`, `${code} did not settle within ${listTimeoutMs}ms; skipping this source`);
        return undefined;
      }
      return result;
    } finally {
      if (timer) clearTimeoutFn(timer);
    }
  }

  let closed = false;
  let started = false;
  let refreshing = false;
  let pendingReason = null;
  let debounceTimer = null;
  let pollTimer = null;
  let abortController = null;
  let eventTask = null;
  let lastHash = null;
  let lastStoreKey = null;
  let lastPendingKey = null;
  let scanInFlight = null;
  let flushInFlight = null;
  let snapshot = {
    status: "unavailable",
    error: "not-started",
    primary: identity.project,
    dirs: [],
    projectIDs: [],
    hash: "",
    collectedAt: null,
  };
  let wal = readBridgeWal(walPath, identity.digest, { fs });
  if (!wal.ok) {
    diagnostics?.warn?.(wal.error.code, wal.error.message);
    wal = { ok: true, wal: { schemaVersion: 1, digest: identity.digest, pending: [], applied: [], updatedAt: null } };
  }
  let stats = { collects: 0, changes: 0, events: 0, polls: 0, walWrites: 0, flushes: 0, flushedPaths: 0, flushFailures: 0, lastReason: null };

  function storeKeyOf(store) {
    return store ? JSON.stringify({ id: store.id, revision: store.revision }) : null;
  }

  async function collect(rescan = false) {
    const entries = [{ path: identity.project, origin: "primary" }];
    const projectIDs = new Set();

    // References: the merged set across sources (config, user, plugin transforms).
    try {
      if (typeof ctx?.reference?.list === "function") {
        const listed = await raceList(() => ctx.reference.list(), "bridge.reference-list");
        for (const ref of normalizeMergedList(listed)) {
          if (ref.path) entries.push({ path: ref.path, origin: "reference" });
        }
      }
    } catch (error) {
      diagnostics?.warn?.("bridge.reference-list-error", `Cannot list native references: ${error?.message || error}`);
    }

    // Sessions: the main-root selection (including a selected main worktree)
    // and the project IDs whose worktrees are part of the allowed set.
    // Sessions of OTHER projects are skipped: ctx.session.list spans every
    // location, and mirroring foreign paths into this Workspace store would
    // widen LeanCTX authorization beyond this primary (live 1.4.8 catch).
    try {
      if (typeof ctx?.session?.list === "function") {
        const sessions = await raceList(() => ctx.session.list(), "bridge.session-list");
        for (const session of normalizeSessionList(sessions)) {
          const projectCanonical = canonicalize(session?.location?.project?.canonical || session?.location?.directory || "");
          if (!projectCanonical || projectCanonical !== identity.project) continue;
          const directory = session?.location?.directory;
          if (directory) entries.push({ path: directory, origin: "selection" });
          const projectID = session?.projectID || session?.location?.project?.id;
          if (projectID) projectIDs.add(String(projectID));
        }
      }
    } catch (error) {
      diagnostics?.warn?.("bridge.session-list-error", `Cannot list native sessions: ${error?.message || error}`);
    }

    // Worktree candidates of every involved project (native per-session
    // candidates; external git worktrees appear via refresh/poll, fork-native
    // ones also via worktree.updated). On scan triggers the fork's
    // worktree.refresh({projectID}) re-discovers external git worktrees into
    // its own registry first — the bridge never runs git itself, so the
    // worktree model stays wholly in the fork.
    //
    // DEADLOCK GUARD (live 1.4.7 report): Worktree.refresh internally awaits
    // plugin activation of the location (strategies may come from plugins).
    // Calling it during plugin setup (init) self-deadlocks, and on an
    // unactivated headless location it never returns. So: never rescan on
    // init, race every rescan against a timeout, and never overlap scans.
    for (const projectID of projectIDs) {
      if (rescan && !scanInFlight && typeof ctx?.worktree?.refresh === "function") {
        try {
          const scan = raceWithTimeout(ctx.worktree.refresh({ projectID }), options.scanTimeoutMs, setTimeoutFn, clearTimeoutFn);
          const scanSettled = scan.watched.then(() => {}, () => {});
          scanInFlight = scanSettled;
          scanSettled.then(() => {
            if (scanInFlight === scanSettled) scanInFlight = null;
          });
          const outcome = await scan.settled;
          if (outcome === "timeout") {
            diagnostics?.debug?.("bridge.worktree-refresh-timeout", `Worktree re-discovery of ${projectID} did not settle within the scan timeout; retrying on the next scan trigger`);
          } else if (outcome !== "ok") {
            diagnostics?.warn?.("bridge.worktree-refresh-error", `Cannot re-discover worktrees of ${projectID}: ${outcome?.message || outcome}`);
          }
        } catch (error) {
          scanInFlight = null;
          diagnostics?.warn?.("bridge.worktree-refresh-error", `Cannot start worktree re-discovery of ${projectID}: ${error?.message || error}`);
        }
      }
      try {
        if (typeof ctx?.worktree?.list === "function") {
          const listed = await raceList(() => ctx.worktree.list({ projectID }), "bridge.worktree-list");
          for (const directory of normalizeWorktreeList(listed)) {
            if (directory) entries.push({ path: directory, origin: "worktree" });
          }
        }
      } catch (error) {
        diagnostics?.warn?.("bridge.worktree-list-error", `Cannot list worktrees of ${projectID}: ${error?.message || error}`);
      }
    }

    return { entries, projectIDs: Array.from(projectIDs).sort() };
  }

  function walPendingChanged(pending, reason) {
    const pendingKey = JSON.stringify(pending.map((dir) => [dir.canonical, dir.origin]));
    if (pendingKey === lastPendingKey) return false;
    wal.wal = {
      schemaVersion: 1,
      digest: identity.digest,
      pending: pending.map((dir) => {
        const prior = (wal.wal?.pending || []).find((entry) => entry.canonical === dir.canonical);
        return {
          canonical: dir.canonical,
          origin: dir.origin,
          reason: prior?.reason || reason,
          ts: prior?.ts || now().toISOString(),
        };
      }),
      applied: wal.wal?.applied || [],
      updatedAt: now().toISOString(),
    };
    const write = writeBridgeWal(walPath, wal.wal, { fs, path });
    if (write.ok) stats.walWrites += 1;
    else diagnostics?.warn?.(write.error.code, write.error.message);
    lastPendingKey = pendingKey;
    return true;
  }

  function spawnCapture(command, args, cwd, ms) {
    return new Promise((resolve) => {
      let child;
      try {
        child = spawnFn(command, args, { cwd, stdio: ["ignore", "pipe", "pipe"] });
      } catch (error) {
        resolve({ ok: false, error: String(error?.message || error) });
        return;
      }
      let stderr = "";
      let settled = false;
      let timer = null;
      const finish = (result) => {
        if (settled) return;
        settled = true;
        if (timer) clearTimeoutFn(timer);
        resolve(result);
      };
      if (child?.stderr && typeof child.stderr.on === "function") {
        child.stderr.on("data", (chunk) => {
          if (stderr.length < 2048) stderr += String(chunk);
        });
      }
      if (typeof child?.on === "function") {
        child.on("error", (error) => finish({ ok: false, error: String(error?.message || error) }));
        child.on("exit", (code, signal) => finish({ ok: code === 0, code, signal, stderr: stderr.trim().slice(0, 300) }));
      } else {
        finish({ ok: false, error: "spawn returned no process" });
        return;
      }
      timer = setTimeoutFn(() => {
        try {
          child.kill?.("SIGTERM");
        } catch {
          // Best-effort kill.
        }
        finish({ ok: false, error: `timeout after ${ms}ms` });
      }, ms);
      if (timer && typeof timer.unref === "function") timer.unref();
    });
  }

  // Write mode: pending native paths go into the Workspace store ONLY through
  // the standard `harr workspace sync` CLI (never a direct store write), then
  // the store is re-read to verify; failures stay pending for the next trigger.
  async function flushPending(pending, reason) {
    if (flushInFlight) return flushInFlight;
    const promise = (async () => {
      const paths = pending.map((dir) => dir.canonical);
      const result = await spawnCapture(harrBin, ["workspace", "sync", identity.project, ...paths], identity.project, flushTimeoutMs);
      if (!result.ok) {
        stats.flushFailures += 1;
        const detail = result.code !== undefined ? `exit ${result.code}` : result.error || "error";
        diagnostics?.warn?.(
          "bridge.flush-error",
          `harr workspace sync failed (${detail}${result.stderr ? `: ${result.stderr}` : ""}); keeping ${paths.length} path(s) pending for retry`,
        );
        return { ok: false };
      }
      const storeAfter = readWorkspaceStore(identity.storePath, identity.project, { fs, path });
      const known = storeAfter.ok ? new Set([storeAfter.store.primary, ...storeAfter.store.additional]) : new Set();
      const missing = pending.filter((dir) => !known.has(dir.canonical));
      if (!storeAfter.ok || missing.length > 0) {
        stats.flushFailures += 1;
        diagnostics?.warn?.(
          "bridge.flush-verify-failed",
          `Store verification after sync failed (${storeAfter.ok ? `${missing.length} path(s) missing` : storeAfter.error?.code || "store unreadable"}); keeping ${paths.length} path(s) pending for retry`,
        );
        return { ok: false };
      }
      stats.flushes += 1;
      stats.flushedPaths += paths.length;
      wal.wal = {
        schemaVersion: 1,
        digest: identity.digest,
        pending: wal.wal?.pending || [],
        applied: [
          ...(wal.wal?.applied || []),
          ...pending.map((dir) => ({ canonical: dir.canonical, origin: dir.origin, appliedAt: now().toISOString() })),
        ].slice(-BRIDGE_WAL_MAX_APPLIED),
        updatedAt: now().toISOString(),
      };
      diagnostics?.info?.("bridge.flushed", `Synced ${paths.length} native path(s) into the Workspace store (${reason}, rev ${storeAfter.store.revision})`);
      try {
        options.onFlushed?.();
      } catch (error) {
        diagnostics?.warn?.("bridge.on-flushed-error", `onFlushed hook failed: ${error?.message || error}`);
      }
      return { ok: true, store: storeAfter };
    })();
    flushInFlight = promise;
    promise.then(
      () => {
        if (flushInFlight === promise) flushInFlight = null;
      },
      () => {
        if (flushInFlight === promise) flushInFlight = null;
      },
    );
    return promise;
  }

  async function applyState(reason) {
    if (closed) return { ok: false, status: "closed" };
    let collected;
    try {
      collected = await collect(reason === "poll" || reason === "rpc");
      stats.collects += 1;
    } catch (error) {
      snapshot = { ...snapshot, status: "unavailable", error: String(error?.message || error), collectedAt: now().toISOString() };
      diagnostics?.error?.("bridge.collect-error", `Native state collection failed: ${error?.message || error}`);
      return { ok: false, status: "unavailable", error: String(error?.message || error) };
    }

    const merged = mergeNativeDirs(collected.entries, { canonicalize });
    const store = readWorkspaceStore(identity.storePath, identity.project, { fs, path });
    const storeKey = storeKeyOf(store.ok ? store.store : null);

    const changed = lastHash === null || merged.hash !== lastHash || storeKey !== lastStoreKey;
    snapshot = {
      status: "active",
      error: undefined,
      primary: identity.project,
      dirs: merged.dirs,
      projectIDs: collected.projectIDs,
      hash: merged.hash,
      collectedAt: now().toISOString(),
    };

    if (!store.ok) {
      // Fail closed: without a readable store there is nothing to diff the
      // native set against — keep the last WAL untouched.
      diagnostics?.warn?.(store.error?.code || "bridge-store-error", store.error?.message || "Workspace store unreadable");
      if (changed) {
        lastHash = merged.hash;
        stats.changes += 1;
      }
      stats.lastReason = reason;
      return { ok: false, status: "active", changed, reason, error: store.error?.code || "bridge-store-error", storeKnown: false };
    }

    lastHash = merged.hash;
    lastStoreKey = storeKey;
    if (changed) stats.changes += 1;
    stats.lastReason = reason;

    const diff = diffAgainstStore(merged.dirs, store);
    walPendingChanged(diff.pending, reason);

    let pending = diff.pending;
    let storeRevision = store.store.revision;
    if (writeMode && pending.length > 0) {
      const outcome = await flushPending(pending, reason);
      if (outcome.ok && outcome.store) {
        pending = diffAgainstStore(merged.dirs, outcome.store).pending;
        storeRevision = outcome.store.store.revision;
        walPendingChanged(pending, reason);
      }
    }

    diagnostics?.debug?.(
      "bridge.observed",
      `Native state (${reason}): ${merged.dirs.length} canonical dir(s), ${pending.length} pending, hash ${merged.hash}`,
    );
    return {
      ok: true,
      status: "active",
      changed,
      reason,
      dirs: merged.dirs,
      pending,
      storeRevision,
    };
  }

  async function refresh(reason) {
    if (closed) return { ok: false, status: "closed", reason };
    if (refreshing) {
      pendingReason = reason;
      return { ok: true, status: "queued", reason };
    }
    refreshing = true;
    try {
      return await applyState(reason);
    } catch (error) {
      // The bridge must never take the plugin down: observation failures are
      // diagnostics and a degraded snapshot, the WAL and store stay untouched.
      snapshot = { ...snapshot, status: "unavailable", error: String(error?.message || error), collectedAt: now().toISOString() };
      diagnostics?.error?.("bridge.apply-error", `Native observation failed: ${error?.message || error}`);
      return { ok: false, status: "unavailable", reason, error: String(error?.message || error) };
    } finally {
      refreshing = false;
      if (pendingReason && !closed) {
        const next = pendingReason;
        pendingReason = null;
        void refresh(next);
      }
    }
  }

  function scheduleRefresh(reason) {
    stats.events += 1;
    if (debounceTimer) clearTimeoutFn(debounceTimer);
    debounceTimer = setTimeoutFn(() => {
      debounceTimer = null;
      void refresh(reason);
    }, debounceMs);
  }

  function startPolling() {
    const pollMs = Number.isInteger(options.pollIntervalMs) && options.pollIntervalMs > 0 ? options.pollIntervalMs : 30000;
    pollTimer = setIntervalFn(() => {
      stats.polls += 1;
      void refresh("poll");
    }, pollMs);
    if (pollTimer && typeof pollTimer.unref === "function") pollTimer.unref();
  }

  async function startEventStream() {
    if (typeof ctx?.event?.subscribe !== "function") {
      diagnostics?.info?.("bridge.events-unavailable", "ctx.event.subscribe is unavailable; polling only");
      return;
    }
    abortController = new AbortController();
    try {
      const events = await ctx.event.subscribe({ types: [...BRIDGE_EVENT_TYPES], signal: abortController.signal });
      if (!events || typeof events[Symbol.asyncIterator] !== "function") throw new Error("event.subscribe did not return an async iterable");
      eventTask = (async () => {
        try {
          for await (const event of events) {
            const reason = EVENT_REASONS[event?.type] || "event";
            scheduleRefresh(reason);
          }
        } catch (error) {
          if (!closed && !abortController?.signal?.aborted) {
            diagnostics?.warn?.("bridge.event-stream-error", `Native event stream failed: ${error?.message || error}`);
          }
        }
      })();
    } catch (error) {
      abortController = null;
      diagnostics?.warn?.("bridge.event-subscribe-error", `Cannot subscribe to native events: ${error?.message || error}`);
    }
  }

  async function start() {
    if (closed || started) return started;
    started = true;
    const first = await refresh("initial");
    if (!first.ok) {
      diagnostics?.warn?.("bridge.initial-failed", `Initial native observation failed: ${first.error || first.status}`);
    }
    startPolling();
    await startEventStream();
    return true;
  }

  function cleanup() {
    if (closed) return;
    closed = true;
    if (debounceTimer) clearTimeoutFn(debounceTimer);
    debounceTimer = null;
    if (pollTimer) clearIntervalFn(pollTimer);
    pollTimer = null;
    try {
      abortController?.abort();
    } catch {
      // Best-effort cleanup.
    }
    abortController = null;
    eventTask = null;
    diagnostics?.debug?.("bridge.cleanup", "Stopped native Workspace bridge observation");
  }

  function publicSnapshot() {
    return {
      status: snapshot.status,
      error: snapshot.error,
      primary: snapshot.primary,
      hash: snapshot.hash,
      dirCount: snapshot.dirs.length,
      dirs: snapshot.dirs.map((dir) => ({ canonical: dir.canonical, origin: dir.origin })),
      projectIDs: [...snapshot.projectIDs],
      collectedAt: snapshot.collectedAt,
    };
  }

  return {
    start,
    refresh,
    cleanup,
    getSnapshot: publicSnapshot,
    getPending: () => (wal.wal?.pending || []).map((entry) => ({ ...entry })),
    getStats: () => ({ ...stats }),
    isClosed: () => closed,
  };
}
