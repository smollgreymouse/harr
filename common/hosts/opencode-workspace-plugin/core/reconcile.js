import { aliasCandidates, isValidAlias } from "./aliases.js";
import { canonicalPath as defaultCanonicalPath } from "./identity.js";
import { OWNER_REF_DESCRIPTION, SIDECAR_SCHEMA_VERSION } from "./ownership.js";

function normalizeMergedEntry(entry, deps) {
  if (Array.isArray(entry)) {
    const [name, source] = entry;
    const rawPath = source?.path || source?.source?.path || "";
    return {
      name: String(name || ""),
      path: rawPath,
      canonicalPath: rawPath ? deps.canonicalPath(rawPath, deps) : "",
    };
  }
  if (entry && typeof entry === "object") {
    const rawPath = entry.path || entry.source?.path || "";
    return {
      name: String(entry.name || ""),
      path: rawPath,
      canonicalPath: rawPath ? deps.canonicalPath(rawPath, deps) : "",
    };
  }
  return null;
}

function sameEntry(a, b) {
  return a && b && a.alias === b.alias && a.path === b.path;
}

/**
 * Pure reconciliation of Harr Workspace roots against current OpenCode
 * References and the ownership journal.
 *
 * mergedRefs is the merged ctx.reference.list() view (config references and
 * previously registered transform references); editor.list() inside a
 * transform is intentionally not used because it cannot see config references.
 */
export function reconcileWorkspaceRefs({
  location,
  identity,
  store,
  snapshot,
  mergedRefs,
  journal,
  canonicalPath = defaultCanonicalPath,
  now = () => new Date(),
  aliasHashLengths,
}) {
  const deps = { canonicalPath };
  const normalizePath = (value) => canonicalPath(value, deps);
  const merged = (Array.isArray(mergedRefs) ? mergedRefs : [])
    .map((entry) => normalizeMergedEntry(entry, deps))
    .filter((entry) => entry && entry.name && entry.canonicalPath != null);

  const journalEntries = (journal?.managed || []).map((entry) => ({
    alias: entry.alias ?? null,
    canonicalPath: normalizePath(entry.canonicalPath),
    state: entry.state === "covered-by-user" ? "covered-by-user" : "managed",
    description: typeof entry.description === "string" ? entry.description : OWNER_REF_DESCRIPTION,
  })).filter((entry) => entry.canonicalPath);

  const journalManagedAliases = new Set(
    journalEntries.filter((entry) => entry.state === "managed" && entry.alias).map((entry) => entry.alias),
  );
  const journalByPath = new Map();
  for (const entry of journalEntries) {
    if (!journalByPath.has(entry.canonicalPath)) journalByPath.set(entry.canonicalPath, entry);
  }

  const isOurMergedEntry = (entry) => {
    const owned = journalEntries.find((j) => j.state === "managed" && j.alias === entry.name);
    return Boolean(owned && owned.canonicalPath === entry.canonicalPath);
  };

  const foreignEntries = merged.filter((entry) => !isOurMergedEntry(entry));
  const foreignByPath = new Map();
  for (const entry of foreignEntries) {
    if (!foreignByPath.has(entry.canonicalPath)) foreignByPath.set(entry.canonicalPath, []);
    foreignByPath.get(entry.canonicalPath).push(entry);
  }

  const desiredPaths = [];
  const seenDesired = new Set();
  const primary = snapshot?.primary ? normalizePath(snapshot.primary) : null;
  for (const raw of snapshot?.additional || []) {
    const canonical = normalizePath(raw);
    if (!canonical || canonical === primary || seenDesired.has(canonical)) continue;
    seenDesired.add(canonical);
    desiredPaths.push(canonical);
  }

  const warnings = [];
  const removed = [];
  const added = [];
  const unchanged = [];
  const nextManaged = [];
  const desired = [];

  for (const entry of journalEntries) {
    const stillConfigured = desiredPaths.includes(entry.canonicalPath);
    if (entry.state === "covered-by-user") {
      if (!stillConfigured) continue;
      const foreign = foreignByPath.get(entry.canonicalPath) || [];
      if (foreign.length > 0) {
        nextManaged.push({ alias: null, canonicalPath: entry.canonicalPath, state: "covered-by-user", description: OWNER_REF_DESCRIPTION });
        continue;
      }
      // The user reference that covered this root disappeared; fall through to
      // register a Harr-managed entry again.
      continue;
    }
    if (!stillConfigured) {
      const mergedOwn = merged.find((item) => item.name === entry.alias && item.canonicalPath === entry.canonicalPath);
      if (mergedOwn && journalManagedAliases.has(entry.alias)) {
        removed.push({ alias: entry.alias, path: entry.canonicalPath });
      }
      continue;
    }
    // Managed entry with a path still configured: keep it in the candidate set
    // unless a static/config reference now shadows its alias with another path.
    const shadowed = foreignEntries.find((item) => item.name === entry.alias && item.canonicalPath !== entry.canonicalPath);
    if (shadowed) {
      warnings.push({
        code: "alias-conflict",
        path: entry.canonicalPath,
        message: `Reference alias ${entry.alias} is occupied by another reference; deriving a new alias`,
      });
      continue;
    }
  }

  const occupiedNames = new Set(foreignEntries.map((entry) => entry.name));
  // Include stale owned aliases that are no longer kept so new paths do not
  // accidentally choose an alias that still exists in the pre-reload view.
  for (const entry of journalEntries) {
    if (entry.alias && !foreignEntries.some((foreign) => foreign.name === entry.alias)) {
      occupiedNames.add(entry.alias);
    }
  }

  for (const path of desiredPaths) {
    const foreign = foreignByPath.get(path) || [];
    if (foreign.length > 0) {
      warnings.push({
        code: "covered-by-user-reference",
        path,
        message: `Root is already covered by a user Reference (${foreign.map((item) => item.name).join(", ")})`,
      });
      nextManaged.push({ alias: null, canonicalPath: path, state: "covered-by-user", description: OWNER_REF_DESCRIPTION });
      continue;
    }

    const previous = journalByPath.get(path);
    let alias = null;
    let isRename = false;
    if (previous?.state === "managed" && isValidAlias(previous.alias)) {
      const aliasTakenByOtherPath = foreignEntries.some(
        (item) => item.name === previous.alias && item.canonicalPath !== path,
      );
      if (!aliasTakenByOtherPath) {
        alias = previous.alias;
      } else {
        isRename = true;
      }
    }

    if (!alias) {
      const candidates = aliasCandidates(path, aliasHashLengths);
      for (const candidate of candidates) {
        if (!occupiedNames.has(candidate)) {
          alias = candidate;
          break;
        }
      }
      if (!alias) {
        let counter = aliasCandidates(path, [16])[0];
        let index = 1;
        while (occupiedNames.has(`${counter}-${index}`)) index += 1;
        alias = `${counter}-${index}`;
      }
    }
    occupiedNames.add(alias);
    const source = { alias, path, description: OWNER_REF_DESCRIPTION };
    desired.push(source);
    nextManaged.push({ alias, canonicalPath: path, state: "managed", description: OWNER_REF_DESCRIPTION });
    const mergedOwn = merged.find((item) => item.name === alias && item.canonicalPath === path);
    if (mergedOwn && !isRename && (previous || mergedOwn)) {
      if (previous?.state === "managed" && previous.alias === alias) {
        unchanged.push({ alias, path });
      } else {
        added.push({ alias, path });
      }
    } else {
      added.push({ alias, path });
    }
  }

  const managedKey = (entry) => `${entry.canonicalPath}\0${entry.state}\0${entry.alias || ""}`;
  const managed = nextManaged
    .sort((a, b) => (a.canonicalPath < b.canonicalPath ? -1 : a.canonicalPath > b.canonicalPath ? 1 : 0))
    .filter((entry, index, all) => index === 0 || managedKey(entry) !== managedKey(all[index - 1]));

  const nextJournal = {
    schemaVersion: SIDECAR_SCHEMA_VERSION,
    digest: identity?.digest || journal?.digest || "",
    workspaceId: store?.id || null,
    revision: store?.revision || 0,
    managed,
    appliedAt: now().toISOString(),
  };

  return {
    actions: { added, removed, unchanged, warnings },
    journal: nextJournal,
    desired,
    snapshot: { ...(snapshot || {}), location: location || snapshot?.location || "" },
  };
}
