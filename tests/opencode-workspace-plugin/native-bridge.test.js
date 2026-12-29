import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { EventEmitter } from "node:events";

import { createWorkspaceNativeBridge } from "../../common/hosts/opencode-workspace-plugin/server/native-bridge.js";
import { registerWorkspaceRpc } from "../../common/hosts/opencode-workspace-plugin/server/rpc.js";
import { createDiagnostics } from "../../common/hosts/opencode-workspace-plugin/core/diagnostics.js";
import { mergeNativeDirs, diffAgainstStore, writeBridgeWal, readBridgeWal } from "../../common/hosts/opencode-workspace-plugin/core/native.js";

function tempRoot() {
  return fs.mkdtempSync(path.join(os.tmpdir(), "harr-opencode-plugin-bridge-"));
}

function canonicalize(p) {
  try {
    return fs.realpathSync(p);
  } catch {
    return path.resolve(p);
  }
}

function makeFixture(root) {
  const project = path.join(root, "project");
  const extra1 = path.join(root, "extra1");
  const userRef = path.join(root, "user-ref");
  const mainWt = path.join(root, "main-wt");
  const featureWt = path.join(root, "feature-wt");
  fs.mkdirSync(path.join(project, ".git"), { recursive: true });
  fs.mkdirSync(extra1, { recursive: true });
  fs.mkdirSync(userRef, { recursive: true });
  fs.mkdirSync(mainWt, { recursive: true });
  fs.mkdirSync(featureWt, { recursive: true });
  const digest = "0123456789abcdef01234567";
  const identity = {
    project: fs.realpathSync(project),
    digest,
    configHome: path.join(root, "config"),
    stateHome: path.join(root, "state"),
    storeDir: path.join(root, "config", "harr", "workspaces"),
    storePath: path.join(root, "config", "harr", "workspaces", `${digest}.json`),
    sidecarDir: path.join(root, "state", "harr", "opencode-refs"),
    sidecarPath: path.join(root, "state", "harr", "opencode-refs", `${digest}.json`),
    logPath: path.join(root, "state", "harr", "opencode-refs", "opencode-workspace-plugin.log"),
  };
  fs.mkdirSync(identity.storeDir, { recursive: true });
  return {
    project: identity.project,
    extra1: fs.realpathSync(extra1),
    userRef: fs.realpathSync(userRef),
    mainWt: fs.realpathSync(mainWt),
    featureWt: fs.realpathSync(featureWt),
    identity,
  };
}

function writeStore(identity, { id = "workspace-uuid", revision = 1, primary, additional }) {
  fs.writeFileSync(identity.storePath, JSON.stringify({ id, revision, primary, additional }));
}

function bridgeWalPath(identity) {
  return path.join(identity.sidecarDir, `${identity.digest}.bridge-wal.json`);
}

function makeEventStream() {
  const queue = [];
  let notify = null;
  let subscribed = null;
  return {
    types: null,
    aborted: false,
    subscribe({ types, signal }) {
      this.types = types;
      subscribed = this;
      signal?.addEventListener("abort", () => {
        this.aborted = true;
        if (notify) notify();
      });
      const self = this;
      return {
        [Symbol.asyncIterator]() {
          return {
            next() {
              if (queue.length) return Promise.resolve({ value: queue.shift(), done: false });
              if (self.aborted) return Promise.resolve({ done: true });
              return new Promise((resolve) => {
                notify = () => {
                  notify = null;
                  if (queue.length) resolve({ value: queue.shift(), done: false });
                  else resolve({ done: true });
                };
              });
            },
          };
        },
      };
    },
    push(type) {
      queue.push({ type });
      if (notify) notify();
    },
    get wasSubscribed() {
      return subscribed !== null;
    },
  };
}

function makeNativeContext(fixture, stream) {
  const worktreeInputs = [];
  return {
    reference: {
      async list() {
        return { data: [{ name: "user-static", path: fixture.userRef }] };
      },
    },
    session: {
      async list() {
        return [
          { projectID: "proj-1", location: { directory: fixture.mainWt, project: { id: "proj-1", canonical: fixture.project } } },
          { projectID: "foreign-1", location: { directory: path.join(fixture.project, "..", "elsewhere"), project: { id: "foreign-1", canonical: "/tmp/elsewhere" } } },
        ];
      },
    },
    worktree: {
      async list(input) {
        worktreeInputs.push(input);
        return { worktrees: [{ directory: fixture.featureWt }] };
      },
    },
    event: {
      subscribe(options) {
        return stream.subscribe(options);
      },
    },
    get worktreeInputs() {
      return worktreeInputs;
    },
  };
}

function makeBridge(fixture, ctx, diagnostics, timers) {
  return createWorkspaceNativeBridge({
    ctx,
    identity: fixture.identity,
    options: { pollIntervalMs: 3600000, debounceMs: 5 },
    diagnostics,
    canonicalize,
    setIntervalFn: () => ({ unref() {} }),
    clearIntervalFn: () => {
      timers.intervalCleared = true;
    },
    setTimeoutFn: (fn) => {
      timers.flush = fn;
      return timers.timer;
    },
    clearTimeoutFn: () => {
      timers.flush = null;
    },
  });
}

async function settle() {
  for (let i = 0; i < 10; i += 1) await new Promise((resolve) => setImmediate(resolve));
}

test("native bridge: initial observation, WAL pending diff, diff-gated refresh", async () => {
  const root = tempRoot();
  try {
    const f = makeFixture(root);
    // Store already knows extra1; everything native beyond primary+extra1 is pending.
    writeStore(f.identity, { revision: 1, primary: f.project, additional: [f.extra1] });
    const stream = makeEventStream();
    const timers = { flush: null, timer: 1, intervalCleared: false };
    const mockCtx = makeNativeContext(f, stream);
    const diagnostics = createDiagnostics({ location: f.project, writeFile: false });
    const bridge = makeBridge(f, mockCtx, diagnostics, timers);

    assert.equal(await bridge.start(), true);
    assert.equal(stream.wasSubscribed, true);
    assert.deepEqual(stream.types, [
      "session.root_selection.updated",
      "reference.updated",
      "worktree.updated",
      "worktree.resolved",
    ]);
    assert.deepEqual(mockCtx.worktreeInputs, [{ projectID: "proj-1" }]);
    // Foreign-project sessions are skipped entirely: no dirs, no worktree queries.
    assert.ok(!bridge.getSnapshot().dirs.some((dir) => dir.canonical.includes("elsewhere")));

    const snap = bridge.getSnapshot();
    assert.equal(snap.status, "active");
    assert.equal(snap.primary, f.project);
    const dirSet = new Set(snap.dirs.map((dir) => dir.canonical));
    assert.ok(dirSet.has(f.project));
    assert.ok(dirSet.has(f.userRef));
    assert.ok(dirSet.has(f.mainWt));
    assert.ok(dirSet.has(f.featureWt));
    const origins = new Map(snap.dirs.map((dir) => [dir.canonical, dir.origin]));
    assert.equal(origins.get(f.mainWt), "selection");
    assert.equal(origins.get(f.featureWt), "worktree");
    assert.equal(origins.get(f.userRef), "reference");

    const pending = bridge.getPending();
    const pendingSet = new Set(pending.map((entry) => entry.canonical));
    assert.ok(pendingSet.has(f.userRef));
    assert.ok(pendingSet.has(f.mainWt));
    assert.ok(pendingSet.has(f.featureWt));
    assert.ok(!pendingSet.has(f.extra1));
    assert.ok(!pendingSet.has(f.project));

    const walOnDisk = JSON.parse(fs.readFileSync(bridgeWalPath(f.identity), "utf8"));
    assert.equal(walOnDisk.schemaVersion, 1);
    assert.ok(walOnDisk.pending.some((entry) => entry.canonical === f.featureWt));

    // Diff-gate: identical native state and store revision → no change, WAL untouched.
    const stats1 = bridge.getStats();
    const walBefore = fs.readFileSync(bridgeWalPath(f.identity), "utf8");
    const again = await bridge.refresh("poll");
    assert.equal(again.ok, true);
    assert.equal(again.changed, false);
    assert.equal(fs.readFileSync(bridgeWalPath(f.identity), "utf8"), walBefore);
    assert.ok(bridge.getStats().collects > stats1.collects);

    // Native worktree creation discovered by poll: becomes pending, origin worktree.
    fs.mkdirSync(path.join(root, "feature-wt2"), { recursive: true });
    mockCtx.worktree.list = async () => ({ worktrees: [{ directory: f.featureWt }, { directory: path.join(root, "feature-wt2") }] });
    const after = await bridge.refresh("poll");
    assert.equal(after.changed, true);
    assert.ok(after.pending.some((entry) => entry.canonical === fs.realpathSync(path.join(root, "feature-wt2"))));

    bridge.cleanup();
    assert.equal(timers.intervalCleared, true);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("native bridge: event fast path, fail-closed on broken store, abort on cleanup", async () => {
  const root = tempRoot();
  try {
    const f = makeFixture(root);
    writeStore(f.identity, { revision: 1, primary: f.project, additional: [] });
    const stream = makeEventStream();
    const timers = { flush: null, timer: 1, intervalCleared: false };
    const mockCtx = makeNativeContext(f, stream);
    const diagnostics = createDiagnostics({ location: f.project, writeFile: false });
    const bridge = makeBridge(f, mockCtx, diagnostics, timers);
    await bridge.start();

    // Event fast path: root selection on a fresh worktree path.
    fs.mkdirSync(path.join(root, "select-wt"), { recursive: true });
    const selectDir = fs.realpathSync(path.join(root, "select-wt"));
    mockCtx.session.list = async () => [{ projectID: "proj-1", location: { directory: selectDir, project: { id: "proj-1", canonical: f.project } } }];
    stream.push("session.root_selection.updated");
    await settle();
    assert.equal(typeof timers.flush, "function");
    timers.flush();
    await settle();
    const snap = bridge.getSnapshot();
    assert.ok(snap.dirs.some((dir) => dir.canonical === selectDir && dir.origin === "selection"));
    assert.ok(bridge.getPending().some((entry) => entry.canonical === selectDir));

    // Broken store: fail closed — refresh reports not-ok, WAL keeps its last content.
    const walBefore = fs.readFileSync(bridgeWalPath(f.identity), "utf8");
    fs.writeFileSync(f.identity.storePath, "{bad json");
    const broken = await bridge.refresh("poll");
    assert.equal(broken.ok, false);
    assert.equal(broken.storeKnown, false);
    assert.equal(fs.readFileSync(bridgeWalPath(f.identity), "utf8"), walBefore);
    assert.ok(diagnostics.all().some((event) => event.code === "store-invalid-json"));

    // Cleanup aborts the event stream.
    bridge.cleanup();
    assert.equal(stream.aborted, true);
    assert.equal(bridge.isClosed(), true);
    const afterClose = await bridge.refresh("poll");
    assert.equal(afterClose.status, "closed");
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("native bridge rpc: workspace.refresh returns observe-mode summary", async () => {
  const root = tempRoot();
  try {
    const f = makeFixture(root);
    writeStore(f.identity, { revision: 2, primary: f.project, additional: [f.extra1] });
    const stream = makeEventStream();
    const timers = { flush: null, timer: 1, intervalCleared: false };
    const mockCtx = makeNativeContext(f, stream);
    const diagnostics = createDiagnostics({ location: f.project, writeFile: false });
    const bridge = makeBridge(f, mockCtx, diagnostics, timers);
    await bridge.start();

    let registered = null;
    const rpcCtx = {
      rpc: {
        async register(_definition, handlers) {
          registered = handlers;
          return { async dispose() {} };
        },
      },
    };
    const registration = await registerWorkspaceRpc({
      ctx: rpcCtx,
      sync: { getSnapshot: () => ({}) },
      bridge,
      diagnostics,
      mode: "observe",
      loadDefinition: async () => ({ id: "harr-workspace", methods: {}, events: {} }),
    });
    assert.ok(registration);
    const result = await registered["workspace.refresh"]();
    assert.equal(result.ok, true);
    assert.equal(result.mode, "observe");
    assert.equal(result.status, "active");
    assert.equal(result.snapshot.primary, f.project);
    assert.ok(result.pending.some((entry) => entry.canonical === f.userRef));
    assert.equal(result.storeRevision, 2);

    // Disabled bridge degrades to a structured unsupported answer.
    await registerWorkspaceRpc({
      ctx: rpcCtx,
      sync: { getSnapshot: () => ({}) },
      bridge: null,
      diagnostics,
      mode: "disabled",
      loadDefinition: async () => ({ id: "harr-workspace", methods: {}, events: {} }),
    });
    const unsupported = await registered["workspace.refresh"]();
    assert.equal(unsupported.ok, false);
    assert.equal(unsupported.status, "unsupported");
    assert.equal(unsupported.reason, "bridge-disabled");
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("native bridge: default canonicalize, wrapped list shapes, apply failures degrade without crashing", async () => {
  const root = tempRoot();
  try {
    const f = makeFixture(root);
    writeStore(f.identity, { revision: 1, primary: f.project, additional: [f.extra1] });
    const stream = makeEventStream();
    const timers = { flush: null, timer: 1, intervalCleared: false };
    const diagnostics = createDiagnostics({ location: f.project, writeFile: false });
    // Regression 1.4.5-a: index.js never passed canonicalize — the bridge must
    // work with its built-in canonicalizer instead of crashing before the WAL.
    // Regression 1.4.5-b: session.list and worktree.list answer wrapped shapes.
    const ctx = {
      reference: {
        async list() {
          return { data: [{ name: "user-static", path: f.userRef }] };
        },
      },
      session: {
        async list() {
          return { data: [{ projectID: "proj-1", location: { directory: f.mainWt, project: { id: "proj-1", canonical: f.project } } }] };
        },
      },
      worktree: {
        async list() {
          return { data: [{ directory: f.featureWt }] };
        },
      },
      event: {
        subscribe(options) {
          return stream.subscribe(options);
        },
      },
    };
    const bridge = createWorkspaceNativeBridge({
      ctx,
      identity: f.identity,
      options: { pollIntervalMs: 3600000, debounceMs: 5 },
      diagnostics,
      setIntervalFn: () => ({ unref() {} }),
      clearIntervalFn: () => {
        timers.intervalCleared = true;
      },
      setTimeoutFn: (fn) => {
        timers.flush = fn;
        return timers.timer;
      },
      clearTimeoutFn: () => {
        timers.flush = null;
      },
    });
    assert.equal(await bridge.start(), true);
    const snap = bridge.getSnapshot();
    assert.equal(snap.status, "active");
    const dirSet = new Set(snap.dirs.map((dir) => dir.canonical));
    assert.ok(dirSet.has(f.userRef));
    assert.ok(dirSet.has(f.mainWt));
    assert.ok(dirSet.has(f.featureWt));
    assert.ok(fs.existsSync(bridgeWalPath(f.identity)));

    // Regression 1.4.5-c: an applyState crash must degrade the snapshot, keep
    // the WAL untouched, and let the next refresh recover the full flow.
    let throwOnce = true;
    const flakyBridge = createWorkspaceNativeBridge({
      ctx,
      identity: f.identity,
      options: { pollIntervalMs: 3600000, debounceMs: 5 },
      diagnostics,
      canonicalize: (raw) => {
        if (throwOnce) throw new Error("boom");
        return canonicalize(raw);
      },
      setIntervalFn: () => ({ unref() {} }),
      clearIntervalFn: () => {},
      setTimeoutFn: (fn) => {
        timers.flush = fn;
        return timers.timer;
      },
      clearTimeoutFn: () => {
        timers.flush = null;
      },
    });
    const failed = await flakyBridge.refresh("initial");
    assert.equal(failed.ok, false);
    assert.equal(failed.status, "unavailable");
    assert.equal(failed.error, "boom");
    assert.equal(flakyBridge.getSnapshot().status, "unavailable");
    assert.ok(diagnostics.all().some((event) => event.code === "bridge.apply-error"));
    throwOnce = false;
    const recovered = await flakyBridge.refresh("poll");
    assert.equal(recovered.ok, true);
    assert.equal(recovered.status, "active");
    assert.ok(recovered.pending.some((entry) => entry.canonical === f.featureWt));
    flakyBridge.cleanup();
    bridge.cleanup();
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("native bridge: fork worktree rescan on scan triggers only", async () => {
  const root = tempRoot();
  try {
    const f = makeFixture(root);
    writeStore(f.identity, { revision: 1, primary: f.project, additional: [] });
    const stream = makeEventStream();
    const timers = { flush: null, timer: 1, intervalCleared: false };
    const refreshCalls = [];
    const diagnostics = createDiagnostics({ location: f.project, writeFile: false });
    const ctx = {
      reference: {
        async list() {
          return { data: [] };
        },
      },
      session: {
        async list() {
          return { data: [{ projectID: "proj-1", location: { directory: f.mainWt, project: { id: "proj-1", canonical: f.project } } }] };
        },
      },
      worktree: {
        async refresh(input) {
          refreshCalls.push(input);
          if (refreshCalls.length === 1) throw new Error("git boom");
        },
        async list() {
          return { data: refreshCalls.length >= 2 ? [{ directory: f.featureWt }] : [] };
        },
      },
      event: {
        subscribe(options) {
          return stream.subscribe(options);
        },
      },
    };
    const bridge = createWorkspaceNativeBridge({
      ctx,
      identity: f.identity,
      options: { pollIntervalMs: 3600000, debounceMs: 5 },
      diagnostics,
      canonicalize,
      setIntervalFn: () => ({ unref() {} }),
      clearIntervalFn: () => {
        timers.intervalCleared = true;
      },
      setTimeoutFn: (fn) => {
        timers.flush = fn;
        return timers.timer;
      },
      clearTimeoutFn: () => {
        timers.flush = null;
      },
    });

    // Init does NOT rescan (deadlock guard: Worktree.refresh awaits plugin
    // activation, which cannot have completed during plugin setup).
    assert.equal(await bridge.start(), true);
    assert.deepEqual(refreshCalls, []);
    assert.ok(diagnostics.all().some((event) => event.code === "bridge.observed"));

    // Event trigger: no rescan — the registry is already fresh behind the event.
    stream.push("session.root_selection.updated");
    await settle();
    timers.flush();
    await settle();
    assert.equal(refreshCalls.length, 0);

    // Poll trigger #1: rescan attempted, its failure degrades to a warn while
    // list is still consulted.
    const first = await bridge.refresh("poll");
    assert.equal(refreshCalls.length, 1);
    assert.deepEqual(refreshCalls[0], { projectID: "proj-1" });
    assert.equal(first.ok, true);
    assert.ok(diagnostics.all().some((event) => event.code === "bridge.worktree-refresh-error"));

    // Poll trigger #2: rescan succeeds, discovered worktree lands in pending.
    const after = await bridge.refresh("poll");
    assert.equal(refreshCalls.length, 2);
    assert.deepEqual(refreshCalls[1], { projectID: "proj-1" });
    assert.equal(after.ok, true);
    assert.ok(after.pending.some((entry) => entry.canonical === f.featureWt));
    bridge.cleanup();
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("native bridge: hanging worktree rescan times out and never overlaps", async () => {
  const root = tempRoot();
  try {
    const f = makeFixture(root);
    writeStore(f.identity, { revision: 1, primary: f.project, additional: [] });
    const timers = { flush: null, timer: 1, intervalCleared: false };
    const refreshCalls = [];
    let releaseScan = null;
    const diagnostics = createDiagnostics({ location: f.project, writeFile: false });
    const ctx = {
      reference: {
        async list() {
          return { data: [] };
        },
      },
      session: {
        async list() {
          return { data: [{ projectID: "proj-1", location: { directory: f.mainWt, project: { id: "proj-1", canonical: f.project } } }] };
        },
      },
      worktree: {
        refresh(input) {
          refreshCalls.push(input);
          return new Promise((resolve) => {
            releaseScan = resolve;
          });
        },
        async list() {
          return { data: [{ directory: f.featureWt }] };
        },
      },
    };
    // Real timers throughout: the scan timeout race needs genuine milliseconds.
    // The scan timer is unref'd (production never relies on it for liveness),
    // so the test holds a ref'd keepalive interval while awaiting the race.
    const keepalive = setInterval(() => {}, 500);
    const bridge = createWorkspaceNativeBridge({
      ctx,
      identity: f.identity,
      options: { pollIntervalMs: 3600000, debounceMs: 5, scanTimeoutMs: 60 },
      diagnostics,
      canonicalize,
      setIntervalFn: () => ({ unref() {} }),
      clearIntervalFn: () => {
        timers.intervalCleared = true;
      },
    });

    // Poll #1: rescan starts and hangs; the race times out, observation still
    // completes with the registry list.
    const first = await bridge.refresh("poll");
    assert.equal(first.ok, true);
    assert.equal(refreshCalls.length, 1);
    assert.ok(first.pending.some((entry) => entry.canonical === f.featureWt));
    assert.ok(diagnostics.all().some((event) => event.code === "bridge.worktree-refresh-timeout"));

    // Poll #2 while the first scan is still hanging: no new rescan starts.
    const second = await bridge.refresh("poll");
    assert.equal(refreshCalls.length, 1);
    assert.equal(second.ok, true);

    // Release the hanging scan; the next poll may rescan again.
    releaseScan();
    await settle();
    const third = await bridge.refresh("poll");
    assert.equal(refreshCalls.length, 2);
    assert.equal(third.ok, true);
    bridge.cleanup();
    clearInterval(keepalive);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("native bridge: hanging ctx list surfaces are raced, observation completes", async () => {
  const root = tempRoot();
  try {
    const f = makeFixture(root);
    writeStore(f.identity, { revision: 1, primary: f.project, additional: [] });
    const timers = { flush: null, timer: 1, intervalCleared: false };
    const diagnostics = createDiagnostics({ location: f.project, writeFile: false });
    const ctx = {
      reference: {
        list() {
          return new Promise(() => {}); // hang: the 1.4.8 live reload-style hang
        },
      },
      session: {
        async list() {
          return { data: [{ projectID: "proj-1", location: { directory: f.mainWt, project: { id: "proj-1", canonical: f.project } } }] };
        },
      },
      worktree: {
        async list() {
          return { data: [{ directory: f.featureWt }] };
        },
      },
    };
    const keepalive = setInterval(() => {}, 500);
    const bridge = createWorkspaceNativeBridge({
      ctx,
      identity: f.identity,
      options: { pollIntervalMs: 3600000, debounceMs: 5, listTimeoutMs: 60 },
      diagnostics,
      canonicalize,
      setIntervalFn: () => ({ unref() {} }),
      clearIntervalFn: () => {
        timers.intervalCleared = true;
      },
    });

    assert.equal(await bridge.start(), true);
    const snap = bridge.getSnapshot();
    assert.equal(snap.status, "active");
    const dirSet = new Set(snap.dirs.map((dir) => dir.canonical));
    assert.ok(dirSet.has(f.mainWt));
    assert.ok(dirSet.has(f.featureWt));
    assert.ok(!dirSet.has(f.project) || snap.dirs.some((dir) => dir.canonical === f.project));
    assert.ok(diagnostics.all().some((event) => event.code === "bridge.reference-list-timeout"));
    bridge.cleanup();
    clearInterval(keepalive);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("native bridge write mode: pending flushes through harr workspace sync, verifies, records applied", async () => {
  const root = tempRoot();
  try {
    const f = makeFixture(root);
    writeStore(f.identity, { revision: 1, primary: f.project, additional: [f.extra1] });
    const stream = makeEventStream();
    const timers = { flush: null, timer: 1, intervalCleared: false };
    const mockCtx = makeNativeContext(f, stream);
    const diagnostics = createDiagnostics({ location: f.project, writeFile: false });
    const calls = [];
    let onFlushed = 0;
    const spawnFn = (command, args, opts) => {
      const child = new EventEmitter();
      child.stderr = new EventEmitter();
      child.kill = () => {};
      calls.push({ command, args, opts });
      queueMicrotask(() => {
        // Simulate `harr workspace sync <primary> <paths...>`: fold paths into the store.
        const newPaths = args.slice(3);
        const store = JSON.parse(fs.readFileSync(f.identity.storePath, "utf8"));
        store.additional = [...new Set([...store.additional, ...newPaths])];
        store.revision += 1;
        fs.writeFileSync(f.identity.storePath, JSON.stringify(store));
        child.emit("exit", 0, null);
      });
      return child;
    };
    const bridge = createWorkspaceNativeBridge({
      ctx: mockCtx,
      identity: f.identity,
      options: { nativeBridge: "write", harrBin: "/fake/harr", pollIntervalMs: 3600000, debounceMs: 5, onFlushed: () => (onFlushed += 1) },
      diagnostics,
      canonicalize,
      spawnFn,
      setIntervalFn: () => ({ unref() {} }),
      clearIntervalFn: () => {
        timers.intervalCleared = true;
      },
      setTimeoutFn: (fn) => {
        timers.flush = fn;
        return timers.timer;
      },
      clearTimeoutFn: () => {
        timers.flush = null;
      },
    });

    assert.equal(await bridge.start(), true);
    assert.equal(calls.length, 1);
    assert.equal(calls[0].command, "/fake/harr");
    assert.deepEqual(calls[0].args.slice(0, 3), ["workspace", "sync", f.project]);
    assert.equal(calls[0].opts.cwd, f.project);
    const synced = calls[0].args.slice(3);
    assert.ok(synced.includes(f.userRef));
    assert.ok(synced.includes(f.mainWt));
    assert.ok(synced.includes(f.featureWt));
    assert.ok(!synced.includes(f.extra1));

    // Flush verified: store grew, pending drained, applied recorded, hook fired.
    assert.equal(bridge.getPending().length, 0);
    const storeAfter = JSON.parse(fs.readFileSync(f.identity.storePath, "utf8"));
    assert.equal(storeAfter.revision, 2);
    assert.ok(storeAfter.additional.includes(f.featureWt));
    const wal = JSON.parse(fs.readFileSync(bridgeWalPath(f.identity), "utf8"));
    assert.equal(wal.pending.length, 0);
    assert.ok(wal.applied.some((entry) => entry.canonical === f.featureWt));
    assert.equal(onFlushed, 1);
    assert.ok(diagnostics.all().some((event) => event.code === "bridge.flushed"));
    assert.equal(bridge.getStats().flushes, 1);
    bridge.cleanup();
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("native bridge write mode: failed flush stays pending and retries on the next trigger", async () => {
  const root = tempRoot();
  try {
    const f = makeFixture(root);
    writeStore(f.identity, { revision: 1, primary: f.project, additional: [f.extra1] });
    const stream = makeEventStream();
    const timers = { flush: null, timer: 1, intervalCleared: false };
    const mockCtx = makeNativeContext(f, stream);
    const diagnostics = createDiagnostics({ location: f.project, writeFile: false });
    const calls = [];
    let mode = "fail";
    const spawnFn = (command, args, opts) => {
      const child = new EventEmitter();
      child.stderr = new EventEmitter();
      child.kill = () => {};
      calls.push({ command, args, opts });
      queueMicrotask(() => {
        if (mode === "fail") {
          child.stderr.emit("data", "store locked");
          child.emit("exit", 1, null);
        } else if (mode === "verify-fail") {
          child.emit("exit", 0, null); // exit 0 but store untouched
        } else if (mode === "spawn-error") {
          child.emit("error", new Error("ENOENT"));
        } else {
          const newPaths = args.slice(3);
          const store = JSON.parse(fs.readFileSync(f.identity.storePath, "utf8"));
          store.additional = [...new Set([...store.additional, ...newPaths])];
          store.revision += 1;
          fs.writeFileSync(f.identity.storePath, JSON.stringify(store));
          child.emit("exit", 0, null);
        }
      });
      return child;
    };
    const bridge = createWorkspaceNativeBridge({
      ctx: mockCtx,
      identity: f.identity,
      options: { nativeBridge: "write", harrBin: "/fake/harr", pollIntervalMs: 3600000, debounceMs: 5 },
      diagnostics,
      canonicalize,
      spawnFn,
      setIntervalFn: () => ({ unref() {} }),
      clearIntervalFn: () => {},
      setTimeoutFn: (fn) => {
        timers.flush = fn;
        return timers.timer;
      },
      clearTimeoutFn: () => {
        timers.flush = null;
      },
    });

    // CLI failure: pending retained, store untouched, warn logged.
    assert.equal(await bridge.start(), true);
    assert.equal(calls.length, 1);
    assert.ok(bridge.getPending().length > 0);
    assert.ok(diagnostics.all().some((event) => event.code === "bridge.flush-error"));
    assert.equal(JSON.parse(fs.readFileSync(f.identity.storePath, "utf8")).revision, 1);

    // Next trigger retries; exit 0 without store change fails verification.
    mode = "verify-fail";
    const verifyFail = await bridge.refresh("poll");
    assert.equal(calls.length, 2);
    assert.equal(verifyFail.ok, true);
    assert.ok(bridge.getPending().length > 0);
    assert.ok(diagnostics.all().some((event) => event.code === "bridge.flush-verify-failed"));

    // Spawn error degrades to flush-error.
    mode = "spawn-error";
    await bridge.refresh("poll");
    assert.equal(calls.length, 3);
    assert.ok(bridge.getPending().length > 0);

    // Success on the next retry.
    mode = "ok";
    const okResult = await bridge.refresh("poll");
    assert.equal(calls.length, 4);
    assert.equal(okResult.pending.length, 0);
    assert.equal(bridge.getPending().length, 0);
    assert.equal(bridge.getStats().flushes, 1);
    assert.ok(JSON.parse(fs.readFileSync(f.identity.storePath, "utf8")).additional.includes(f.featureWt));
    bridge.cleanup();
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("native core helpers: merge priority, store diff, WAL roundtrip", () => {
  const merge = mergeNativeDirs(
    [
      { path: "/tmp/a", origin: "reference" },
      { path: "/tmp/a", origin: "worktree" },
      { path: "/tmp/b/", origin: "selection" },
      { path: "", origin: "reference" },
    ],
    { canonicalize: (p) => path.resolve(p) },
  );
  assert.deepEqual(merge.dirs, [
    { canonical: path.resolve("/tmp/a"), origin: "worktree" },
    { canonical: path.resolve("/tmp/b"), origin: "selection" },
  ]);
  const same = mergeNativeDirs(
    [
      { path: "/tmp/b", origin: "selection" },
      { path: "/tmp/a", origin: "worktree" },
    ],
    { canonicalize: (p) => path.resolve(p) },
  );
  assert.equal(same.hash, merge.hash);
  assert.equal(diffAgainstStore(merge.dirs, { ok: false }).storeKnown, false);
  const diff = diffAgainstStore(merge.dirs, { ok: true, store: { id: "x", revision: 1, primary: path.resolve("/tmp/a"), additional: [path.resolve("/tmp/b")] } });
  assert.deepEqual(diff.pending, []);

  const root = tempRoot();
  try {
    const walPath = path.join(root, "wal.json");
    writeBridgeWal(walPath, { digest: "d1", pending: [{ canonical: "/tmp/a", origin: "worktree", reason: "poll", ts: "t" }], updatedAt: "t" });
    const read = readBridgeWal(walPath, "d1");
    assert.equal(read.ok, true);
    assert.equal(read.wal.pending.length, 1);
    assert.equal(readBridgeWal(walPath, "other").ok, false);
    fs.writeFileSync(walPath, "{bad");
    assert.equal(readBridgeWal(walPath, "d1").error.code, "bridge-wal-invalid-json");
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});
