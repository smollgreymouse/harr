import fsDefault from "node:fs";

function pathIsDirectory(candidate, fs) {
  try {
    return fs.statSync(candidate).isDirectory();
  } catch {
    return false;
  }
}

export function buildWorkspaceSnapshot({ location, identity, storeResult, journal, fs = fsDefault }) {
  if (!storeResult || storeResult.ok !== true) {
    if (storeResult?.missing) {
      return {
        location,
        storeId: identity?.digest,
        roots: [],
        status: "no-store",
      };
    }
    return {
      location,
      storeId: identity?.digest,
      roots: [],
      status: "error",
      error: storeResult?.error?.message || "Cannot read Harr Workspace",
    };
  }
  const store = storeResult.store;
  const managedByPath = new Map();
  for (const entry of journal?.managed || []) {
    managedByPath.set(entry.canonicalPath, entry);
  }
  const roots = store.additional.map((canonicalPathValue) => {
    const entry = managedByPath.get(canonicalPathValue);
    const state = entry?.state === "covered-by-user"
      ? "covered-by-user"
      : pathIsDirectory(canonicalPathValue, fs)
        ? "configured"
        : "missing";
    const root = {
      canonicalPath: canonicalPathValue,
      description: entry?.description || "Harr Workspace root",
      state,
    };
    if (entry?.state === "managed" && entry.alias) root.alias = entry.alias;
    return root;
  });
  return {
    location,
    storeId: identity?.digest,
    workspaceId: store.id,
    revision: store.revision,
    primary: store.primary,
    roots,
    status: "active",
  };
}

export function mergedReferencesForAllowlist(mergedResult) {
  const data = Array.isArray(mergedResult?.data) ? mergedResult.data : Array.isArray(mergedResult) ? mergedResult : [];
  return data;
}
