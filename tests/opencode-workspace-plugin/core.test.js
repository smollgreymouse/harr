import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import crypto from "node:crypto";
import { fileURLToPath } from "node:url";

import {
  canonicalPath,
  digestForPrimary,
  resolvePrimaryRoot,
  resolveWorkspaceIdentity,
  xdgConfigHome,
  xdgStateHome,
} from "../../common/hosts/opencode-workspace-plugin/core/identity.js";
import { readWorkspaceStore } from "../../common/hosts/opencode-workspace-plugin/core/store-reader.js";
import { aliasCandidates, deriveAlias, isValidAlias, sanitizeAliasSegment } from "../../common/hosts/opencode-workspace-plugin/core/aliases.js";
import { emptyJournal, readJournal, writeJournal } from "../../common/hosts/opencode-workspace-plugin/core/ownership.js";
import { reconcileWorkspaceRefs } from "../../common/hosts/opencode-workspace-plugin/core/reconcile.js";
import { evaluateStrictPermission } from "../../common/hosts/opencode-workspace-plugin/core/permissions.js";
import { createDiagnostics } from "../../common/hosts/opencode-workspace-plugin/core/diagnostics.js";
import { validateWorkspaceSnapshot } from "../../common/hosts/opencode-workspace-plugin/rpc/schema.js";

const HERE = path.dirname(fileURLToPath(import.meta.url));

function tempRoot() {
  return fs.mkdtempSync(path.join(os.tmpdir(), "harr-opencode-plugin-core-"));
}

function storePathFor(digest) {
  return path.join("/tmp/config", "harr", "workspaces", `${digest}.json`);
}

test("identity: XDG defaults and store path formula", () => {
  assert.equal(xdgConfigHome({}, "/home/u"), "/home/u/.config");
  assert.equal(xdgStateHome({}, "/home/u"), "/home/u/.local/state");
  assert.equal(xdgConfigHome({ XDG_CONFIG_HOME: "/tmp/cfg" }, "/home/u"), "/tmp/cfg");
  const root = tempRoot();
  try {
    const project = path.join(root, "project");
    fs.mkdirSync(path.join(project, ".git"), { recursive: true });
    const identity = resolveWorkspaceIdentity(path.join(project, "sub"), {
      env: { XDG_CONFIG_HOME: path.join(root, "config"), XDG_STATE_HOME: path.join(root, "state") },
      home: path.join(root, "home"),
    });
    assert.equal(identity.project, canonicalPath(project));
    const expectedDigest = crypto.createHash("sha256").update(canonicalPath(project)).digest("hex").slice(0, 24);
    assert.equal(identity.digest, expectedDigest);
    assert.equal(identity.storePath, path.join(root, "config", "harr", "workspaces", `${expectedDigest}.json`));
    assert.equal(identity.sidecarPath, path.join(root, "state", "harr", "opencode-refs", `${expectedDigest}.json`));
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("identity: canonicalPath resolves existing and non-existing paths", () => {
  const root = tempRoot();
  try {
    const real = path.join(root, "real");
    fs.mkdirSync(real, { recursive: true });
    const link = path.join(root, "link");
    fs.symlinkSync(real, link);
    assert.equal(canonicalPath(link), fs.realpathSync(real));
    assert.equal(canonicalPath(path.join(link, "missing", "file")), path.join(fs.realpathSync(real), "missing", "file"));
    assert.equal(canonicalPath("~", { home: root }), root);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("store-reader: valid store, canonical dedupe, fail-closed errors", () => {
  const root = tempRoot();
  try {
    const primary = path.join(root, "primary");
    const extra = path.join(root, "extra");
    fs.mkdirSync(primary, { recursive: true });
    fs.mkdirSync(extra, { recursive: true });
    const storePath = path.join(root, "store.json");
    fs.writeFileSync(storePath, JSON.stringify({
      id: "f366a776-d7fd-4e7e-a691-d6460b24a9d9",
      revision: 3,
      primary,
      additional: [extra, extra, primary],
    }));
    const result = readWorkspaceStore(storePath, primary);
    assert.equal(result.ok, true);
    assert.equal(result.store.id, "f366a776-d7fd-4e7e-a691-d6460b24a9d9");
    assert.equal(result.store.revision, 3);
    assert.deepEqual(result.store.additional, [canonicalPath(extra)]);

    fs.writeFileSync(storePath, "{bad json");
    const bad = readWorkspaceStore(storePath, primary);
    assert.equal(bad.ok, false);
    assert.equal(bad.error.code, "store-invalid-json");

    fs.writeFileSync(storePath, JSON.stringify({ id: "x", revision: 1, primary: path.join(root, "other"), additional: [] }));
    const mismatch = readWorkspaceStore(storePath, primary);
    assert.equal(mismatch.ok, false);
    assert.equal(mismatch.error.code, "store-primary-mismatch");

    fs.writeFileSync(storePath, JSON.stringify({ id: "x", revision: 1, primary, additional: "not-list" }));
    const invalid = readWorkspaceStore(storePath, primary);
    assert.equal(invalid.ok, false);
    assert.equal(invalid.error.code, "store-invalid-schema");

    const missing = readWorkspaceStore(path.join(root, "missing.json"), primary);
    assert.equal(missing.ok, false);
    assert.equal(missing.missing, true);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("aliases: deterministic, collision-resistant, sanitized", () => {
  const a = "/tmp/projects/one/api";
  const b = "/tmp/projects/two/api";
  const aliasA = deriveAlias(a, 6);
  const aliasB = deriveAlias(b, 6);
  assert.match(aliasA, /^harr-ws:api-[0-9a-f]{6}$/);
  assert.notEqual(aliasA, aliasB);
  assert.equal(isValidAlias(aliasA), true);
  assert.equal(isValidAlias("bad alias"), false);
  assert.equal(isValidAlias("bad/alias"), false);
  assert.equal(isValidAlias("bad,alias"), false);
  assert.equal(isValidAlias("harr-ws:colon:ok"), true);
  assert.equal(sanitizeAliasSegment("  my project, `api`/v1  "), "my-project-api-v1");
  assert.equal(deriveAlias("/tmp/проект с пробелом", 8).includes(" "), false);
  const candidates = aliasCandidates(a);
  assert.equal(candidates[0].slice(-6), deriveAlias(a, 6).slice(-6));
  assert.equal(candidates[1].length, candidates[0].length + 2);
  assert.equal(candidates[2].length, candidates[0].length + 4);
});

test("ownership: atomic sidecar and fail-closed validation", () => {
  const root = tempRoot();
  try {
    const journalPath = path.join(root, "state", "harr", "opencode-refs", "abc.json");
    const journal = {
      ...emptyJournal("abc"),
      workspaceId: "11111111-1111-4111-8111-111111111111",
      revision: 2,
      managed: [{ alias: "harr-ws:extra-123456", canonicalPath: "/tmp/extra", state: "managed" }],
      appliedAt: "2026-01-01T00:00:00.000Z",
    };
    assert.equal(writeJournal(journalPath, journal).ok, true);
    assert.equal(fs.statSync(journalPath).mode & 0o077, 0);
    const read = readJournal(journalPath, "abc");
    assert.equal(read.ok, true);
    assert.equal(read.journal.managed[0].alias, "harr-ws:extra-123456");
    assert.equal(read.journal.workspaceId, "11111111-1111-4111-8111-111111111111");

    const missing = readJournal(path.join(root, "missing.json"), "abc");
    assert.equal(missing.ok, true);
    assert.equal(missing.journal.managed.length, 0);

    fs.writeFileSync(journalPath, "{bad");
    assert.equal(readJournal(journalPath, "abc").ok, false);
    fs.writeFileSync(journalPath, JSON.stringify({ ...journal, digest: "other" }));
    assert.equal(readJournal(journalPath, "abc").ok, false);
    fs.writeFileSync(journalPath, JSON.stringify({ ...journal, schemaVersion: 99 }));
    assert.equal(readJournal(journalPath, "abc").ok, false);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

function reconcileFixture({ additional, merged = [], journal = emptyJournal("digest"), revision = 1 }) {
  const root = "/tmp";
  const primary = path.join(root, "primary");
  const identity = { digest: "0123456789abcdef01234567", project: primary };
  const store = { id: "workspace-uuid", revision, primary, additional };
  const now = () => new Date("2026-01-02T03:04:05.000Z");
  return reconcileWorkspaceRefs({
    location: primary,
    identity,
    store,
    snapshot: { location: primary, primary, additional, revision, workspaceId: store.id },
    mergedRefs: merged,
    journal,
    canonicalPath: (value) => path.resolve(value),
    now,
  });
}

test("reconcile: primary only, add, stable resync, collision hash, covered-by-user, removal", () => {
  const root = "/tmp/projects";
  const primary = path.join(root, "service");
  const extra = path.join(root, "library");
  const extra2 = path.join(root, "configs");

  const initial = reconcileFixture({ additional: [] });
  assert.equal(initial.desired.length, 0);
  assert.equal(initial.journal.managed.length, 0);
  assert.equal(initial.journal.workspaceId, "workspace-uuid");

  const added = reconcileFixture({ additional: [extra], revision: 2 });
  assert.equal(added.desired.length, 1);
  assert.equal(added.desired[0].path, extra);
  const alias1 = added.desired[0].alias;
  assert.equal(added.actions.added.length, 1);
  assert.equal(added.journal.managed[0].state, "managed");

  const repeated = reconcileFixture({
    additional: [extra],
    revision: 2,
    journal: added.journal,
    merged: [[alias1, { type: "local", path: extra }]],
  });
  assert.equal(repeated.desired[0].alias, alias1);
  assert.equal(repeated.actions.unchanged.length, 1);
  assert.equal(repeated.actions.added.length, 0);

  const collisionAlias = deriveAlias(extra, 6);
  const collision = reconcileFixture({
    additional: [extra],
    revision: 2,
    merged: [[collisionAlias, { type: "local", path: "/tmp/projects/user-owned" }]],
  });
  assert.notEqual(collision.desired[0].alias, collisionAlias);
  assert.ok(collision.desired[0].alias.length > alias1.length);
  assert.equal(collision.actions.added.length, 1);

  const covered = reconcileFixture({
    additional: [extra],
    revision: 2,
    merged: [["user-ref", { type: "local", path: extra }]],
  });
  assert.equal(covered.desired.length, 0);
  assert.equal(covered.journal.managed[0].state, "covered-by-user");
  assert.equal(covered.actions.added.length, 0);
  assert.ok(covered.actions.warnings.some((w) => w.code === "covered-by-user-reference"));

  const removed = reconcileFixture({
    additional: [],
    revision: 3,
    journal: added.journal,
    merged: [[alias1, { type: "local", path: extra }]],
  });
  assert.equal(removed.desired.length, 0);
  assert.equal(removed.journal.managed.length, 0);
  assert.deepEqual(removed.actions.removed, [{ alias: alias1, path: extra }]);

  const duplicate = reconcileFixture({ additional: [extra, extra, extra2], revision: 4 });
  assert.equal(duplicate.desired.length, 2);
  assert.notEqual(duplicate.desired[0].alias, duplicate.desired[1].alias);
});

test("reconcile: static config override causes new alias and warning", () => {
  const primary = "/tmp/projects/service";
  const extra = "/tmp/projects/library";
  const first = reconcileFixture({ additional: [extra], revision: 1 });
  const oldAlias = first.desired[0].alias;
  const shadowed = reconcileFixture({
    additional: [extra],
    revision: 2,
    journal: first.journal,
    merged: [[oldAlias, { type: "local", path: "/tmp/projects/user-override" }]],
  });
  assert.equal(shadowed.desired.length, 1);
  assert.notEqual(shadowed.desired[0].alias, oldAlias);
  assert.ok(shadowed.actions.warnings.some((w) => w.code === "alias-conflict"));
  assert.equal(shadowed.journal.managed[0].alias, shadowed.desired[0].alias);
});

test("permissions: strict mode only tightens external_directory allow decisions", () => {
  const allowed = ["/tmp/primary", "/tmp/root"];
  assert.deepEqual(evaluateStrictPermission({ action: "read", resources: ["/tmp/root/a"], effect: "allow" }, allowed), { effect: "allow" });
  assert.equal(
    evaluateStrictPermission({ action: "external_directory", resources: ["/tmp/root/*"], effect: "allow" }, allowed).effect,
    "allow",
  );
  assert.equal(
    evaluateStrictPermission({ action: "external_directory", resources: ["/tmp/root/sub/*"], effect: "allow" }, allowed).effect,
    "allow",
  );
  assert.equal(
    evaluateStrictPermission({ action: "external_directory", resources: ["/tmp/forbidden/*"], effect: "allow" }, allowed).effect,
    "deny",
  );
  assert.equal(
    evaluateStrictPermission({ action: "external_directory", resources: ["/tmp/*"], effect: "allow" }, allowed).effect,
    "deny",
  );
  assert.equal(evaluateStrictPermission({ action: "external_directory", resources: ["/tmp/root/*"], effect: "ask" }, allowed).effect, "ask");
  assert.equal(evaluateStrictPermission({ action: "external_directory", resources: ["/tmp/root/*"], effect: "deny" }, allowed).effect, "deny");
  assert.equal(evaluateStrictPermission({ action: "external_directory", resources: ["*"], effect: "allow" }, allowed).effect, "deny");
  assert.equal(evaluateStrictPermission({ action: "external_directory", resources: [], effect: "allow" }, allowed).effect, "deny");
});

test("diagnostics and DTO schema validation", () => {
  const root = tempRoot();
  try {
    const logPath = path.join(root, "state", "plugin.log");
    const diag = createDiagnostics({ location: "/tmp/primary", logPath, now: () => new Date("2026-01-01T00:00:00.000Z"), bufferLimit: 2 });
    diag.info("a", "one");
    diag.warn("b", "two");
    diag.error("c", "three");
    const lines = fs.readFileSync(logPath, "utf8").trim().split("\n").map((line) => JSON.parse(line));
    assert.equal(lines.length, 3);
    assert.deepEqual(Object.keys(lines[0]).sort(), ["code", "level", "location", "message", "ts"]);
    assert.equal(diag.recent().length, 2);
    assert.equal(diag.recent()[1].code, "c");
    assert.equal(validateWorkspaceSnapshot({ location: "/tmp/p", roots: [], status: "active" }), true);
    assert.equal(validateWorkspaceSnapshot({ location: "/tmp/p", roots: [{ canonicalPath: "/tmp/e", description: "x", state: "configured", alias: "harr-ws:e-123456" }], status: "active", revision: 2 }), true);
    assert.equal(validateWorkspaceSnapshot({ location: "/tmp/p", roots: [{ canonicalPath: "/tmp/e", description: "x", state: "bad" }], status: "active" }), false);
    assert.equal(validateWorkspaceSnapshot({ location: "/tmp/p", roots: [], status: "unknown" }), false);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});
