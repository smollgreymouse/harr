export const HARR_WORKSPACE_RPC_ID = "harr-workspace";

const emptyObjectSchema = {
  type: "object",
  properties: {},
  additionalProperties: false,
};

export const rootStateSchema = {
  enum: ["configured", "missing", "covered-by-user"],
};

export const workspaceSnapshotSchema = {
  type: "object",
  properties: {
    location: { type: "string" },
    storeId: { type: "string" },
    workspaceId: { type: "string" },
    revision: { type: "integer", minimum: 1 },
    primary: { type: "string" },
    roots: {
      type: "array",
      items: {
        type: "object",
        properties: {
          canonicalPath: { type: "string" },
          alias: { type: "string" },
          description: { type: "string" },
          state: rootStateSchema,
        },
        required: ["canonicalPath", "description", "state"],
        additionalProperties: false,
      },
    },
    status: { enum: ["active", "no-store", "error"] },
    error: { type: "string" },
  },
  required: ["location", "roots", "status"],
  additionalProperties: false,
};

export const logEventSchema = {
  type: "object",
  properties: {
    ts: { type: "string" },
    level: { enum: ["debug", "info", "warn", "error"] },
    code: { type: "string" },
    message: { type: "string" },
    location: { type: "string" },
  },
  required: ["ts", "level", "code", "message", "location"],
  additionalProperties: false,
};

export const diagnosticsOutputSchema = {
  type: "object",
  properties: {
    events: { type: "array", items: logEventSchema },
  },
  required: ["events"],
  additionalProperties: false,
};

export const referenceActionSchema = {
  type: "object",
  properties: {
    alias: { type: "string" },
    path: { type: "string" },
  },
  required: ["alias", "path"],
  additionalProperties: false,
};

export const workspaceChangedSchema = {
  type: "object",
  properties: {
    location: { type: "string" },
    storeId: { type: "string" },
    revision: { type: "integer", minimum: 0 },
    added: { type: "array", items: referenceActionSchema },
    removed: { type: "array", items: referenceActionSchema },
    error: { type: "string" },
  },
  required: ["location", "added", "removed"],
  additionalProperties: false,
};

export const bridgeDirSchema = {
  type: "object",
  properties: {
    canonical: { type: "string" },
    origin: { enum: ["primary", "reference", "selection", "worktree"] },
  },
  required: ["canonical", "origin"],
  additionalProperties: false,
};

export const bridgePendingSchema = {
  type: "object",
  properties: {
    canonical: { type: "string" },
    origin: { enum: ["primary", "reference", "selection", "worktree"] },
    reason: { type: "string" },
    ts: { type: ["string", "null"] },
  },
  required: ["canonical", "origin", "reason", "ts"],
  additionalProperties: false,
};

export const workspaceRefreshResultSchema = {
  type: "object",
  properties: {
    ok: { type: "boolean" },
    mode: { enum: ["observe", "write", "disabled"] },
    status: { enum: ["active", "unavailable", "closed", "unsupported"] },
    reason: { type: "string" },
    changed: { type: "boolean" },
    snapshot: {
      type: "object",
      properties: {
        status: { type: "string" },
        error: { type: "string" },
        primary: { type: "string" },
        hash: { type: "string" },
        dirCount: { type: "integer", minimum: 0 },
        dirs: { type: "array", items: bridgeDirSchema },
        projectIDs: { type: "array", items: { type: "string" } },
        collectedAt: { type: ["string", "null"] },
      },
      required: ["status", "primary", "hash", "dirCount", "dirs", "projectIDs", "collectedAt"],
      additionalProperties: false,
    },
    pending: { type: "array", items: bridgePendingSchema },
    storeRevision: { type: ["integer", "null"], minimum: 1 },
    error: { type: "string" },
  },
  required: ["ok", "mode", "status", "reason", "changed", "snapshot", "pending"],
  additionalProperties: false,
};

export const HARR_WORKSPACE_RPC_METHODS = Object.freeze({
  "workspace.getSnapshot": {
    input: emptyObjectSchema,
    output: workspaceSnapshotSchema,
  },
  "workspace.getDiagnostics": {
    input: emptyObjectSchema,
    output: diagnosticsOutputSchema,
  },
  "workspace.refresh": {
    input: emptyObjectSchema,
    output: workspaceRefreshResultSchema,
  },
});

export const HARR_WORKSPACE_RPC_EVENTS = Object.freeze({
  "workspace.changed": {
    schema: workspaceChangedSchema,
  },
});

export function validateWorkspaceSnapshot(snapshot) {
  if (!snapshot || typeof snapshot !== "object" || Array.isArray(snapshot)) return false;
  if (typeof snapshot.location !== "string") return false;
  if (!["active", "no-store", "error"].includes(snapshot.status)) return false;
  if (!Array.isArray(snapshot.roots)) return false;
  for (const root of snapshot.roots) {
    if (!root || typeof root !== "object") return false;
    if (typeof root.canonicalPath !== "string" || !root.canonicalPath) return false;
    if (typeof root.description !== "string") return false;
    if (!["configured", "missing", "covered-by-user"].includes(root.state)) return false;
    if (root.alias !== undefined && typeof root.alias !== "string") return false;
  }
  if (snapshot.revision !== undefined && !(Number.isInteger(snapshot.revision) && snapshot.revision >= 1)) return false;
  if (snapshot.error !== undefined && typeof snapshot.error !== "string") return false;
  return true;
}
