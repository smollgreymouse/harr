---
name: hug
description: Use automatically when repeating a project operation, applying an established project convention or decision, or saving a verified project procedure for reuse.
---
<!-- harr-managed-skill-v1 -->

# hug — project knowledge (`ctx_knowledge`)

Invoke the `ctx_knowledge` capability through the host's advertised `ctx_call`
route (`name="ctx_knowledge"`, host-prefixed where the host requires it). Do
not run upstream `lean-ctx setup`, `onboard`, or `update`; do not use LeanCTX
to edit files or discover edit/patch tools.

## Scope (load lazily)

Durable **project-scoped** procedures, facts, decisions, conventions,
blockers, patterns, and gotchas. Cross-project → `ctx_memory` (skill `mun`),
current progress → `ctx_session`, past-task digests → `ctx_summary`.

## Core workflow

1. The AGENTS memory rule or an in-context procedure answers first. Otherwise
   recall: `action="recall"`, `query="<operation and system>"`, `mode="auto"`.
   Omit `category` for a targeted text lookup; supplying it lists a category
   and skips the query. Reuse a lookup already made for the task.
2. Recipe matches scope → confirm the prerequisites that affect this run,
   fill only the gaps, proceed. Partial/stale → look up the missing facts.
   Empty/miss → normal investigation (cross-file starts with CodeGraph).
3. After a verified success: `action="remember"`, stable `category` and an
   operation-specific `key` (`verb-object-system`); content states applies-to,
   inputs, exact steps, success check, exceptions. Update the same entry or
   use `judge` when superseded. Recipe template, size/quality gates, and
   hygiene: load `mimir`.

Keep secrets, credentials, and raw logs out of memory. Verify current claims
from their source and apply the current authorization and Workspace rules.

## Progressive disclosure

Read only the reference needed for the current action:

- `references/knowledge.md` — detailed actions (`relate`, `judge`, `feedback`,
  `gotcha`, `consolidate`, `restore`, `timeline`, `rooms`, `health`,
  `embeddings_*`), lifecycle/archive rules, and export/import formats.
- Do not load it for a plain recall/remember; do not preload other memory skills.
