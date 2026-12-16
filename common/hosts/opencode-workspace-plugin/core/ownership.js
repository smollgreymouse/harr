import fsDefault from "node:fs";
import pathDefault from "node:path";

export const SIDECAR_SCHEMA_VERSION = 1;
export const OWNER_REF_DESCRIPTION = "Harr Workspace root";

export function emptyJournal(digest = "") {
  return {
    schemaVersion: SIDECAR_SCHEMA_VERSION,
    digest,
    workspaceId: null,
    revision: 0,
    managed: [],
    appliedAt: null,
  };
}

function journalFail(code, message) {
  return { ok: false, error: { code, message } };
}

export function readJournal(journalPath, digest, deps = {}) {
  const fs = deps.fs || fsDefault;
  let raw;
  try {
    raw = fs.readFileSync(journalPath, "utf8");
  } catch (error) {
    if (error && error.code === "ENOENT") {
      return { ok: true, missing: true, journal: emptyJournal(digest) };
    }
    return journalFail("ownership-read-error", `Cannot read ownership journal: ${error?.message || error}`);
  }
  let parsed;
  try {
    parsed = JSON.parse(raw);
  } catch (error) {
    return journalFail("ownership-invalid-json", `Invalid ownership journal JSON: ${error?.message || error}`);
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    return journalFail("ownership-invalid-schema", "Ownership journal must be a JSON object");
  }
  if (parsed.schemaVersion !== SIDECAR_SCHEMA_VERSION) {
    return journalFail("ownership-invalid-schema", `Unsupported ownership journal schema version: ${parsed.schemaVersion}`);
  }
  if (parsed.digest && digest && parsed.digest !== digest) {
    return journalFail("ownership-digest-mismatch", "Ownership journal belongs to another Workspace store");
  }
  if (!Array.isArray(parsed.managed)) {
    return journalFail("ownership-invalid-schema", "Ownership journal managed must be an array");
  }
  for (const entry of parsed.managed) {
    if (!entry || typeof entry !== "object" || Array.isArray(entry)) {
      return journalFail("ownership-invalid-schema", "Ownership journal entry must be an object");
    }
    if (entry.state !== "managed" && entry.state !== "covered-by-user") {
      return journalFail("ownership-invalid-schema", "Ownership journal entry has an invalid state");
    }
    if (typeof entry.canonicalPath !== "string" || !entry.canonicalPath.trim()) {
      return journalFail("ownership-invalid-schema", "Ownership journal entry canonicalPath must be a non-empty string");
    }
    if (entry.state === "managed" && (typeof entry.alias !== "string" || !entry.alias.trim())) {
      return journalFail("ownership-invalid-schema", "Ownership journal managed entry alias must be a non-empty string");
    }
  }
  return {
    ok: true,
    missing: false,
    journal: {
      schemaVersion: SIDECAR_SCHEMA_VERSION,
      digest: typeof parsed.digest === "string" ? parsed.digest : digest,
      workspaceId: typeof parsed.workspaceId === "string" ? parsed.workspaceId : null,
      revision: Number.isInteger(parsed.revision) ? parsed.revision : 0,
      managed: parsed.managed.map((entry) => ({
        alias: typeof entry.alias === "string" ? entry.alias : null,
        canonicalPath: entry.canonicalPath,
        state: entry.state,
      })),
      appliedAt: typeof parsed.appliedAt === "string" ? parsed.appliedAt : null,
    },
  };
}

export function writeJournal(journalPath, journal, deps = {}) {
  const fs = deps.fs || fsDefault;
  const path = deps.path || pathDefault;
  const dir = path.dirname(journalPath);
  fs.mkdirSync(dir, { recursive: true, mode: 0o700 });
  const tmp = `${journalPath}.${process.pid}.${Date.now()}.tmp`;
  try {
    fs.writeFileSync(tmp, JSON.stringify(journal, null, 2) + "\n", { encoding: "utf8", mode: 0o600 });
    fs.renameSync(tmp, journalPath);
    return { ok: true };
  } catch (error) {
    try {
      if (fs.existsSync(tmp)) fs.unlinkSync(tmp);
    } catch {
      // Best-effort cleanup only.
    }
    return { ok: false, error: { code: "ownership-write-error", message: `Cannot write ownership journal: ${error?.message || error}` } };
  }
}
