import fsDefault from "node:fs";
import { canonicalPath } from "./identity.js";

function fail(code, message, extra = {}) {
  return { ok: false, error: { code, message }, ...extra };
}

/**
 * Read the Harr Workspace store without side effects.
 *
 * The returned object is either:
 *   { ok: true, store: { id, revision, primary, additional } }
 * or
 *   { ok: false, missing?: true, error: { code, message } }
 *
 * A missing file, malformed JSON, invalid schema, or primary mismatch is a
 * failure. Callers must fail closed and must never treat a failure as an empty
 * Workspace.
 */
export function readWorkspaceStore(storePath, expectedPrimary, deps = {}) {
  const fs = deps.fs || fsDefault;
  let raw;
  try {
    raw = fs.readFileSync(storePath, "utf8");
  } catch (error) {
    if (error && error.code === "ENOENT") {
      return fail("store-missing", "Harr Workspace store does not exist", { missing: true });
    }
    return fail("store-read-error", `Cannot read Harr Workspace store: ${error?.message || error}`);
  }
  let parsed;
  try {
    parsed = JSON.parse(raw);
  } catch (error) {
    return fail("store-invalid-json", `Invalid Harr Workspace store JSON: ${error?.message || error}`);
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    return fail("store-invalid-schema", "Harr Workspace store must be a JSON object");
  }
  if (typeof parsed.id !== "string" || !parsed.id.trim()) {
    return fail("store-invalid-schema", "Harr Workspace store id must be a non-empty string");
  }
  if (!Number.isInteger(parsed.revision) || parsed.revision < 1) {
    return fail("store-invalid-schema", "Harr Workspace store revision must be a positive integer");
  }
  if (typeof parsed.primary !== "string" || !parsed.primary.trim()) {
    return fail("store-invalid-schema", "Harr Workspace store primary must be a non-empty string");
  }
  if (!Array.isArray(parsed.additional) || parsed.additional.some((item) => typeof item !== "string" || !item.trim())) {
    return fail("store-invalid-schema", "Harr Workspace store additional must be an array of paths");
  }
  const primary = canonicalPath(parsed.primary, deps);
  const expected = canonicalPath(expectedPrimary, deps);
  if (!primary || !expected || primary !== expected) {
    return fail("store-primary-mismatch", "Harr Workspace store primary does not match the OpenCode project root");
  }
  const additional = [];
  const seen = new Set();
  for (const rawPath of parsed.additional) {
    const canonical = canonicalPath(rawPath, deps);
    if (!canonical || canonical === primary || seen.has(canonical)) continue;
    seen.add(canonical);
    additional.push(canonical);
  }
  return {
    ok: true,
    store: {
      id: parsed.id,
      revision: parsed.revision,
      primary,
      additional,
    },
  };
}
