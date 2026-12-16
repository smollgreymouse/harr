import crypto from "node:crypto";
import pathDefault from "node:path";

const FORBIDDEN_ALIAS = /[\/\\`,\s]/;

export function isValidAlias(name) {
  return typeof name === "string" && name.length > 0 && !FORBIDDEN_ALIAS.test(name);
}

export function sanitizeAliasSegment(value) {
  const cleaned = String(value || "")
    .replace(/[\/\\`,\s]+/g, "-")
    .replace(/-+/g, "-")
    .replace(/^-+|-+$/g, "");
  return cleaned || "root";
}

export function deriveAlias(canonicalPathValue, hashLength = 6, deps = {}) {
  const path = deps.path || pathDefault;
  const cryptoImpl = deps.crypto || crypto;
  const base = sanitizeAliasSegment(path.basename(String(canonicalPathValue || "")));
  const hash = cryptoImpl.createHash("sha256").update(String(canonicalPathValue), "utf8").digest("hex").slice(0, hashLength);
  return `harr-ws:${base}-${hash}`;
}

export const DEFAULT_ALIAS_HASH_LENGTHS = Object.freeze([6, 8, 10, 12, 16]);

export function aliasCandidates(canonicalPathValue, hashLengths = DEFAULT_ALIAS_HASH_LENGTHS, deps = {}) {
  return hashLengths.map((length) => deriveAlias(canonicalPathValue, length, deps));
}
