import fsDefault from "node:fs";
import crypto from "node:crypto";
import pathDefault from "node:path";

/**
 * Pure helpers for the native-side Workspace bridge (observe-only).
 *
 * The bridge mirrors the fork's native session-root state (main selection,
 * references, worktrees of the involved projects) into a canonical directory
 * set. It never writes the Harr Workspace store; in observe mode it records
 * the diff it WOULD add into a dedicated WAL sidecar so a later bridge mode
 * (and post-restart recovery) replays the same deterministic set.
 */

export const BRIDGE_WAL_SCHEMA_VERSION = 1;
export const BRIDGE_WAL_MAX_PENDING = 500;
export const BRIDGE_WAL_MAX_APPLIED = 200;

// Origin priority when the same canonical path is seen from several sources:
// an explicit session selection is the strongest signal, the store primary the
// weakest (it is always present and never queued as pending).
export const ORIGIN_PRIORITY = Object.freeze({
  selection: 4,
  worktree: 3,
  reference: 2,
  primary: 1,
});

export function emptyBridgeWal(digest = "") {
  return {
    schemaVersion: BRIDGE_WAL_SCHEMA_VERSION,
    digest,
    pending: [],
    applied: [],
    updatedAt: null,
  };
}

function walFail(code, message) {
  return { ok: false, error: { code, message } };
}

export function readBridgeWal(walPath, digest, deps = {}) {
  const fs = deps.fs || fsDefault;
  let raw;
  try {
    raw = fs.readFileSync(walPath, "utf8");
  } catch (error) {
    if (error && error.code === "ENOENT") {
      return { ok: true, missing: true, wal: emptyBridgeWal(digest) };
    }
    return walFail("bridge-wal-read-error", `Cannot read native bridge WAL: ${error?.message || error}`);
  }
  let parsed;
  try {
    parsed = JSON.parse(raw);
  } catch (error) {
    return walFail("bridge-wal-invalid-json", `Invalid native bridge WAL JSON: ${error?.message || error}`);
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    return walFail("bridge-wal-invalid-schema", "Native bridge WAL must be a JSON object");
  }
  if (parsed.schemaVersion !== BRIDGE_WAL_SCHEMA_VERSION) {
    return walFail("bridge-wal-invalid-schema", `Unsupported native bridge WAL schema version: ${parsed.schemaVersion}`);
  }
  if (parsed.digest && digest && parsed.digest !== digest) {
    return walFail("bridge-wal-digest-mismatch", "Native bridge WAL belongs to another Workspace store");
  }
  if (!Array.isArray(parsed.pending)) {
    return walFail("bridge-wal-invalid-schema", "Native bridge WAL pending must be an array");
  }
  for (const entry of parsed.pending) {
    if (!entry || typeof entry !== "object" || Array.isArray(entry)) {
      return walFail("bridge-wal-invalid-schema", "Native bridge WAL entry must be an object");
    }
    if (typeof entry.canonical !== "string" || !entry.canonical.trim()) {
      return walFail("bridge-wal-invalid-schema", "Native bridge WAL entry canonical must be a non-empty string");
    }
    if (!(entry.origin in ORIGIN_PRIORITY)) {
      return walFail("bridge-wal-invalid-schema", `Native bridge WAL entry has an invalid origin: ${entry.origin}`);
    }
  }
  return {
    ok: true,
    missing: false,
    wal: {
      schemaVersion: BRIDGE_WAL_SCHEMA_VERSION,
      digest: typeof parsed.digest === "string" ? parsed.digest : digest,
      pending: parsed.pending.map((entry) => ({
        canonical: entry.canonical,
        origin: entry.origin,
        reason: typeof entry.reason === "string" ? entry.reason : "",
        ts: typeof entry.ts === "string" ? entry.ts : null,
      })),
      applied: Array.isArray(parsed.applied)
        ? parsed.applied
            .filter((entry) => entry && typeof entry === "object" && typeof entry.canonical === "string" && entry.canonical.trim())
            .map((entry) => ({
              canonical: entry.canonical,
              origin: entry.origin in ORIGIN_PRIORITY ? entry.origin : "reference",
              appliedAt: typeof entry.appliedAt === "string" ? entry.appliedAt : null,
            }))
            .slice(-BRIDGE_WAL_MAX_APPLIED)
        : [],
      updatedAt: typeof parsed.updatedAt === "string" ? parsed.updatedAt : null,
    },
  };
}

export function writeBridgeWal(walPath, wal, deps = {}) {
  const fs = deps.fs || fsDefault;
  const path = deps.path || pathDefault;
  const dir = path.dirname(walPath);
  const payload = {
    ...wal,
    schemaVersion: BRIDGE_WAL_SCHEMA_VERSION,
    pending: (wal.pending || []).slice(0, BRIDGE_WAL_MAX_PENDING),
    applied: (wal.applied || []).slice(-BRIDGE_WAL_MAX_APPLIED),
  };
  fs.mkdirSync(dir, { recursive: true, mode: 0o700 });
  const tmp = `${walPath}.${process.pid}.${Date.now()}.tmp`;
  try {
    fs.writeFileSync(tmp, JSON.stringify(payload, null, 2) + "\n", { encoding: "utf8", mode: 0o600 });
    fs.renameSync(tmp, walPath);
    return { ok: true };
  } catch (error) {
    try {
      if (fs.existsSync(tmp)) fs.unlinkSync(tmp);
    } catch {
      // Best-effort cleanup only.
    }
    return { ok: false, error: { code: "bridge-wal-write-error", message: `Cannot write native bridge WAL: ${error?.message || error}` } };
  }
}

/**
 * Merge observed native directories into a canonical set.
 *
 * `entries` is an iterable of { path, origin }. Returns the sorted canonical
 * directory list, the strongest origin per directory, and a stable hash of the
 * whole set for diff-gating.
 */
export function mergeNativeDirs(entries, { canonicalize, hashLength = 24 } = {}) {
  const byDir = new Map();
  for (const entry of entries || []) {
    const raw = entry && typeof entry.path === "string" ? entry.path : "";
    if (!raw.trim()) continue;
    const canonical = canonicalize(raw);
    if (!canonical) continue;
    const origin = ORIGIN_PRIORITY[entry.origin] ? entry.origin : "reference";
    const existing = byDir.get(canonical);
    if (!existing) {
      byDir.set(canonical, { canonical, origin });
      continue;
    }
    if (ORIGIN_PRIORITY[origin] > ORIGIN_PRIORITY[existing.origin]) existing.origin = origin;
  }
  const dirs = Array.from(byDir.values()).sort((left, right) => (left.canonical < right.canonical ? -1 : left.canonical > right.canonical ? 1 : 0));
  const hash = crypto
    .createHash("sha256")
    .update(dirs.map((dir) => `${dir.origin}:${dir.canonical}`).join("\n"), "utf8")
    .digest("hex")
    .slice(0, hashLength);
  return { dirs, hash };
}

/**
 * Diff the native directory set against the Workspace store.
 *
 * Returns the canonical native paths missing from the store (the set a bridge
 * write mode would add). A store read failure returns no pending entries:
 * fail closed — never queue adds that cannot be verified against the store.
 */
export function diffAgainstStore(dirs, storeResult) {
  if (!storeResult || !storeResult.ok || !storeResult.store) {
    return { pending: [], storeKnown: false };
  }
  const known = new Set([storeResult.store.primary, ...storeResult.store.additional]);
  const pending = dirs.filter((dir) => !known.has(dir.canonical));
  return { pending, storeKnown: true };
}
