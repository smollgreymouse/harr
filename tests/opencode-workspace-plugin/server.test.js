import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { createWorkspaceReferenceSync } from "../../common/hosts/opencode-workspace-plugin/server/references.js";
import { registerStrictPermissionHook } from "../../common/hosts/opencode-workspace-plugin/server/permissions.js";
import { createDiagnostics } from "../../common/hosts/opencode-workspace-plugin/core/diagnostics.js";

function tempRoot() {
  return fs.mkdtempSync(path.join(os.tmpdir(), "harr-opencode-plugin-server-"));
}

function makeFixture(root) {
  const project = path.join(root, "project");
  const extra1 = path.join(root, "extra1");
  const extra2 = path.join(root, "extra2");
  fs.mkdirSync(path.join(project, ".git"), { recursive: true });
  fs.mkdirSync(extra1, { recursive: true });
  fs.mkdirSync(extra2, { recursive: true });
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
  const rootCanonical = fs.realpathSync(root);
  return { project: identity.project, extra1: fs.realpathSync(extra1), extra2: fs.realpathSync(extra2), rootCanonical, identity };
}

function writeStore(identity, { id = "workspace-uuid", revision = 1, primary, additional }) {
  fs.writeFileSync(identity.storePath, JSON.stringify({ id, revision, primary, additional }));
}

function makeMockContext(project, staticRefs = []) {
  const pluginRefs = new Map();
  let transformCallback = null;
  let reloads = 0;
  let disposed = false;
  const editor = {
    list: () => Array.from(pluginRefs.entries()),
    add: (name, source) => pluginRefs.set(name, source),
    remove: (name) => pluginRefs.delete(name),
  };
  const ctx = {
    location: { directory: project, project: { directory: project, canonical: project } },
    reference: {
      async list() {
        return {
          location: { directory: project },
          data: [
            ...staticRefs.map((entry) => ({ name: entry.name, path: entry.path, source: { type: "local", path: entry.path } })),
            ...Array.from(pluginRefs.entries()).map(([name, source]) => ({ name, path: source.path, source })),
          ],
        };
      },
      async transform(callback) {
        transformCallback = callback;
        await callback(editor);
        return {
          async dispose() {
            disposed = true;
            pluginRefs.clear();
          },
        };
      },
      async reload() {
        reloads += 1;
        pluginRefs.clear();
        if (transformCallback) await transformCallback(editor);
      },
    },
  };
  return { ctx, pluginRefs, get reloads() { return reloads; }, get disposed() { return disposed; } };
}

test("reference sync: initial load, add, fail-closed, remove, cleanup", async () => {
  const root = tempRoot();
  try {
    const f = makeFixture(root);
    writeStore(f.identity, { revision: 1, primary: f.project, additional: [f.extra1] });
    const staticRefs = [{ name: "user-static", path: path.join(root, "user-ref") }];
    // create user ref dir so allowlist canonicalization is stable
    fs.mkdirSync(staticRefs[0].path, { recursive: true });
    const mock = makeMockContext(f.project, staticRefs);
    const diagnostics = createDiagnostics({ location: f.project, logPath: f.identity.logPath, writeFile: true });
    let watcherClosed = false;
    let intervalCleared = false;
    const sync = createWorkspaceReferenceSync({
      ctx: mock.ctx,
      identity: f.identity,
      options: { pollIntervalMs: 1000 },
      diagnostics,
      watch: () => ({ close() { watcherClosed = true; } }),
      setIntervalFn: () => ({ unref() {} }),
      clearIntervalFn: () => { intervalCleared = true; },
    });
    const changes = [];
    sync.addChangeListener((payload) => changes.push(payload));
    assert.equal(await sync.start(), true);
    assert.equal(mock.pluginRefs.size, 1);
    const initialAlias = [...mock.pluginRefs.keys()][0];
    let snap = sync.getSnapshot();
    assert.equal(snap.status, "active");
    assert.equal(snap.revision, 1);
    assert.equal(snap.roots.length, 1);
    assert.equal(snap.roots[0].canonicalPath, f.extra1);
    assert.equal(snap.roots[0].state, "configured");
    const allow = sync.getAllowlist();
    assert.ok(allow.includes(f.project));
    assert.ok(allow.includes(f.extra1));
    assert.ok(allow.includes(fs.realpathSync(staticRefs[0].path)));
    assert.equal(fs.existsSync(f.identity.sidecarPath), true);
    const journal1 = JSON.parse(fs.readFileSync(f.identity.sidecarPath, "utf8"));
    assert.equal(journal1.revision, 1);
    assert.equal(journal1.managed.length, 1);
    assert.equal(changes.length, 1);

    // Add a second root and ensure the first alias stays stable.
    writeStore(f.identity, { revision: 2, primary: f.project, additional: [f.extra1, f.extra2] });
    await sync.refresh("test");
    assert.equal(mock.pluginRefs.size, 2);
    assert.ok(mock.pluginRefs.has(initialAlias));
    snap = sync.getSnapshot();
    assert.equal(snap.revision, 2);
    assert.equal(snap.roots.length, 2);
    assert.equal(changes.length, 2);
    assert.equal(changes[1].added.length, 1);
    assert.equal(JSON.parse(fs.readFileSync(f.identity.sidecarPath, "utf8")).revision, 2);

    // Corrupt store must not mutate References or snapshot.
    fs.writeFileSync(f.identity.storePath, "{bad json");
    const beforeDesired = JSON.stringify([...mock.pluginRefs.entries()]);
    const beforeSnapshot = JSON.stringify(sync.getSnapshot());
    await sync.refresh("corrupt");
    assert.equal(JSON.stringify([...mock.pluginRefs.entries()]), beforeDesired);
    assert.equal(JSON.stringify(sync.getSnapshot()), beforeSnapshot);
    assert.ok(diagnostics.all().some((event) => event.code === "store-invalid-json"));

    // Restore a valid store that removes extra1.
    writeStore(f.identity, { revision: 3, primary: f.project, additional: [f.extra2] });
    await sync.refresh("remove");
    assert.equal(mock.pluginRefs.size, 1);
    snap = sync.getSnapshot();
    assert.equal(snap.revision, 3);
    assert.equal(snap.roots.length, 1);
    assert.equal(snap.roots[0].canonicalPath, f.extra2);
    assert.equal(changes[changes.length - 1].removed.length, 1);

    // Missing store fails closed and retains last References.
    fs.unlinkSync(f.identity.storePath);
    const beforeMissing = JSON.stringify([...mock.pluginRefs.entries()]);
    await sync.refresh("missing");
    assert.equal(JSON.stringify([...mock.pluginRefs.entries()]), beforeMissing);
    assert.ok(diagnostics.all().some((event) => event.code === "workspace-store-missing"));

    sync.cleanup();
    assert.equal(watcherClosed, true);
    assert.equal(intervalCleared, true);
    assert.equal(mock.disposed, true);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("reference sync: covered-by-user does not duplicate references", async () => {
  const root = tempRoot();
  try {
    const f = makeFixture(root);
    writeStore(f.identity, { revision: 1, primary: f.project, additional: [f.extra1] });
    const mock = makeMockContext(f.project, [{ name: "user-extra", path: f.extra1 }]);
    const diagnostics = createDiagnostics({ location: f.project, writeFile: false });
    const sync = createWorkspaceReferenceSync({
      ctx: mock.ctx,
      identity: f.identity,
      diagnostics,
      watch: () => null,
      setIntervalFn: () => ({ unref() {} }),
      clearIntervalFn: () => {},
    });
    assert.equal(await sync.start(), true);
    assert.equal(mock.pluginRefs.size, 0);
    const snapshot = sync.getSnapshot();
    assert.equal(snapshot.roots[0].state, "covered-by-user");
    const journal = JSON.parse(fs.readFileSync(f.identity.sidecarPath, "utf8"));
    assert.equal(journal.managed[0].state, "covered-by-user");
    sync.cleanup();
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("reference sync: inject=false disables transform/reload/watch and withdraws the journal", async () => {
  const root = tempRoot();
  try {
    const f = makeFixture(root);
    writeStore(f.identity, { revision: 1, primary: f.project, additional: [f.extra1] });
    const userRefDir = path.join(root, "user-ref");
    fs.mkdirSync(userRefDir, { recursive: true });
    fs.mkdirSync(f.identity.sidecarDir, { recursive: true });
    fs.writeFileSync(
      f.identity.sidecarPath,
      JSON.stringify({
        schemaVersion: 1,
        digest: f.identity.digest,
        workspaceId: "workspace-uuid",
        revision: 1,
        managed: [{ alias: "harr-ws:extra1", canonicalPath: f.extra1, state: "managed" }],
        appliedAt: "2026-01-01T00:00:00.000Z",
      }),
    );
    let transformCalls = 0;
    let reloadCalls = 0;
    let watchCalls = 0;
    let intervalCalls = 0;
    const mock = makeMockContext(f.project, [{ name: "user-static", path: userRefDir }]);
    const ctx = {
      ...mock.ctx,
      reference: {
        ...mock.ctx.reference,
        async transform() {
          transformCalls += 1;
          throw new Error("transform must not be called with inject=false");
        },
        async reload() {
          reloadCalls += 1;
          throw new Error("reload must not be called with inject=false");
        },
      },
    };
    const diagnostics = createDiagnostics({ location: f.project, writeFile: false });
    const sync = createWorkspaceReferenceSync({
      ctx,
      identity: f.identity,
      diagnostics,
      inject: false,
      watch: () => {
        watchCalls += 1;
        return { close() {} };
      },
      setIntervalFn: () => {
        intervalCalls += 1;
        return { unref() {} };
      },
      clearIntervalFn: () => {},
    });
    assert.equal(await sync.start(), true);
    assert.equal(transformCalls, 0);
    assert.equal(reloadCalls, 0);
    assert.equal(watchCalls, 0);
    assert.equal(intervalCalls, 0);
    const journal = JSON.parse(fs.readFileSync(f.identity.sidecarPath, "utf8"));
    assert.deepEqual(journal.managed, []);
    assert.ok(diagnostics.all().some((event) => event.code === "references.withdrawn" && /withdrew 1/.test(event.message)));
    assert.ok(diagnostics.all().some((event) => event.code === "references.applied" && /write mode/.test(event.message)));
    const allow = sync.getAllowlist();
    assert.ok(allow.includes(f.project));
    assert.ok(allow.includes(f.extra1));
    assert.ok(allow.includes(fs.realpathSync(userRefDir)));
    assert.equal(sync.getSnapshot().status, "active");
    sync.cleanup();
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("strict permission hook calls pure decision and only tightens allow", async () => {
  const root = tempRoot();
  try {
    let callback = null;
    let disposed = false;
    const ctx = {
      location: { directory: root },
      permission: {
        async hook(name, fn) {
          assert.equal(name, "evaluate");
          callback = fn;
          return { async dispose() { disposed = true; } };
        },
      },
    };
    const diagnostics = createDiagnostics({ writeFile: false });
    const registration = await registerStrictPermissionHook({
      ctx,
      getAllowlist: () => [root],
      diagnostics,
      enabled: true,
    });
    assert.ok(registration);
    const inside = { action: "external_directory", resources: [`${root}/*`], effect: "allow" };
    callback(inside);
    assert.equal(inside.effect, "allow");
    const outside = { action: "external_directory", resources: ["/tmp/elsewhere/*"], effect: "allow" };
    callback(outside);
    assert.equal(outside.effect, "deny");
    assert.ok(outside.message);
    const ask = { action: "external_directory", resources: ["/tmp/elsewhere/*"], effect: "ask" };
    callback(ask);
    assert.equal(ask.effect, "ask");
    await registration.dispose();
    assert.equal(disposed, true);
    assert.equal(await registerStrictPermissionHook({ ctx, getAllowlist: () => [root], diagnostics, enabled: false }), null);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});
