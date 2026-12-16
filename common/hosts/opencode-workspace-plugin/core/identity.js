import crypto from "node:crypto";
import fsDefault from "node:fs";
import os from "node:os";
import pathDefault from "node:path";

const GLOBAL_HASH_LENGTH = 24;

function expandHome(raw, home) {
  const value = String(raw);
  if (value === "~") return home;
  if (value.startsWith("~/") || value.startsWith("~\\")) return pathDefault.join(home, value.slice(2));
  return value;
}

export function xdgConfigHome(env = process.env, home = os.homedir()) {
  const explicit = env.XDG_CONFIG_HOME;
  return explicit && explicit.trim() ? pathDefault.resolve(explicit) : pathDefault.join(home, ".config");
}

export function xdgStateHome(env = process.env, home = os.homedir()) {
  const explicit = env.XDG_STATE_HOME;
  return explicit && explicit.trim() ? pathDefault.resolve(explicit) : pathDefault.join(home, ".local", "state");
}

/**
 * Resolve an existing or not-yet-existing path to its canonical realpath.
 * Mirrors Python Path.resolve(strict=False) as closely as possible:
 * resolves existing symlinks and resolves the nearest existing ancestor.
 */
export function canonicalPath(raw, deps = {}) {
  const fs = deps.fs || fsDefault;
  const path = deps.path || pathDefault;
  const home = deps.home || os.homedir();
  if (typeof raw !== "string" || !raw.trim()) return "";
  let value = expandHome(raw, home);
  if (!path.isAbsolute(value)) value = path.resolve(value);
  else value = path.normalize(value);
  try {
    const real = typeof fs.realpathSync.native === "function" ? fs.realpathSync.native : fs.realpathSync;
    return real.call(fs, value);
  } catch {
    // Fall through to nearest-existing-ancestor resolution.
  }
  const suffix = [];
  let current = value;
  for (;;) {
    try {
      const real = typeof fs.realpathSync.native === "function" ? fs.realpathSync.native : fs.realpathSync;
      const resolved = real.call(fs, current);
      return suffix.length ? path.join(resolved, ...suffix.reverse()) : resolved;
    } catch {
      const parent = path.dirname(current);
      if (parent === current) return value;
      suffix.push(path.basename(current));
      current = parent;
    }
  }
}

/**
 * Harr's workspace primary root is the nearest ancestor with a .git entry,
 * otherwise the directory itself (common/mcp/manager.py:workspace_root).
 */
export function resolvePrimaryRoot(raw, deps = {}) {
  const fs = deps.fs || fsDefault;
  const path = deps.path || pathDefault;
  const canonical = canonicalPath(raw, deps);
  if (!canonical) return "";
  let current = canonical;
  for (;;) {
    try {
      if (fs.existsSync(path.join(current, ".git"))) return current;
    } catch {
      // Ignore transient filesystem errors and continue upward.
    }
    const parent = path.dirname(current);
    if (parent === current) return canonical;
    current = parent;
  }
}

export function digestForPrimary(canonicalPrimary, deps = {}) {
  const cryptoImpl = deps.crypto || crypto;
  return cryptoImpl.createHash("sha256").update(canonicalPrimary, "utf8").digest("hex").slice(0, GLOBAL_HASH_LENGTH);
}

export function resolveWorkspaceIdentity(projectDir, deps = {}) {
  const env = deps.env || process.env;
  const configHome = xdgConfigHome(env, deps.home);
  const stateHome = xdgStateHome(env, deps.home);
  const project = resolvePrimaryRoot(projectDir, deps);
  if (!project) throw new Error("project directory is required");
  const digest = digestForPrimary(project, deps);
  const storeDir = pathDefault.join(configHome, "harr", "workspaces");
  const stateDir = pathDefault.join(stateHome, "harr", "opencode-refs");
  return {
    project,
    digest,
    configHome,
    stateHome,
    storeDir,
    storePath: pathDefault.join(storeDir, `${digest}.json`),
    sidecarDir: stateDir,
    sidecarPath: pathDefault.join(stateDir, `${digest}.json`),
    logPath: pathDefault.join(stateDir, "opencode-workspace-plugin.log"),
  };
}

export function isPathInsideOrEqual(child, parent) {
  const path = pathDefault;
  const rel = path.relative(parent, child);
  return rel === "" || (!rel.startsWith("..") && !path.isAbsolute(rel));
}
