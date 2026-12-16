import pathDefault from "node:path";
import { canonicalPath as defaultCanonicalPath, isPathInsideOrEqual } from "./identity.js";

function normalizeAllowlist(allowlist, deps) {
  const values = Array.isArray(allowlist) ? allowlist : [];
  const out = [];
  const seen = new Set();
  for (const value of values) {
    if (typeof value !== "string" || !value.trim()) continue;
    const canonical = deps.canonicalPath(value, deps);
    if (canonical && !seen.has(canonical)) {
      seen.add(canonical);
      out.push(canonical);
    }
  }
  return out;
}

function resourceBoundary(resource, deps) {
  if (typeof resource !== "string" || !resource.trim()) return null;
  let value = resource.trim();
  if (value === "*") return null;
  if (value.endsWith("/*")) value = value.slice(0, -2);
  else if (value.endsWith("\\*")) value = value.slice(0, -2);
  if (value.includes("*") || value.includes("?")) return null;
  if (!value) return null;
  return deps.canonicalPath(value, deps);
}

/**
 * Pure strict-mode permission decision.
 *
 * The strict mode may only tighten an existing allow decision for
 * external_directory access. It never turns ask/deny into allow, never
 * overrides an explicit configured deny (OpenCode does not invoke the hook
 * for configured denies), and leaves all other actions untouched.
 */
export function evaluateStrictPermission(event, allowlist, deps = {}) {
  const effect = event?.effect;
  if (!event || event.action !== "external_directory" || effect !== "allow") {
    return { effect };
  }
  const canonicalPath = deps.canonicalPath || defaultCanonicalPath;
  const path = deps.path || pathDefault;
  const normalizedDeps = { ...deps, canonicalPath, path };
  const allowedRoots = normalizeAllowlist(allowlist, normalizedDeps);
  const resources = Array.isArray(event.resources) ? event.resources : [];
  if (resources.length === 0) {
    return { effect: "deny", message: "External directory access is not covered by the Harr Workspace references" };
  }
  for (const resource of resources) {
    const boundary = resourceBoundary(resource, normalizedDeps);
    if (!boundary) {
      return { effect: "deny", message: "External directory access is not covered by the Harr Workspace references" };
    }
    const covered = allowedRoots.some((root) => isPathInsideOrEqual(boundary, root));
    if (!covered) {
      return { effect: "deny", message: "External directory access is not covered by the Harr Workspace references" };
    }
  }
  return { effect: "allow" };
}
