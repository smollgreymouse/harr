---
name: hug
description: Use automatically when repeating a project operation, applying an established project convention or decision, or saving a verified project procedure for reuse.
---
<!-- harr-managed-skill-v1 -->

# hug — project knowledge (`ctx_knowledge`)

Harr owns injection and policy; LeanCTX is the managed memory backend. Memory
capabilities are deliberately not advertised in the direct surface and live
behind `ctx_call`. Invoke the known non-editing `ctx_knowledge` capability
through the host's advertised `ctx_call` route (the tool may be host-prefixed or
reached through the host's Code Mode execute catalog):

- OpenCode: `lean-ctx_ctx_call({name: "ctx_knowledge", arguments: {...}})`
- ZCode: `mcp__lean-ctx__ctx_call({name: "ctx_knowledge", arguments: {...}})`
- Codex: `ctx_call({name: "ctx_knowledge", arguments: {...}})`

Do not run upstream `lean-ctx setup`, `onboard`, or `update`; do not use LeanCTX
to edit files or discover edit/patch tools.

## Scope (load lazily)

Use for durable **project-scoped** procedures, facts, decisions, conventions,
blockers, patterns, and gotchas. Use `ctx_memory` for cross-project knowledge,
`ctx_session` for current progress, and `ctx_summary` for past task digests.

## Core workflow

1. Use the procedure already in context or applicable policy when it answers
   how to proceed. If the task calls for a previously used approach or depends
   on prior project work, recall the missing detail automatically with
   `action="recall"`, `query="<operation and system>"`, and `mode="auto"`. Omit
   `category` for a targeted text lookup. Supplying it selects a category
   listing and skips the query. Reuse an answer already recalled for the task.
2. If the result supplies an ordered procedure with matching scope and a
   success check, confirm the facts and prerequisites that affect this run,
   then proceed through the authorized route. Check validity, revisions, and
   conflicts when they affect applicability. For a partial or stale result,
   look up the missing facts. If recall is unavailable or yields nothing useful,
   follow normal investigation. Start with CodeGraph if the remaining question
   concerns cross-file structure.
3. Use `action="remember"` for verified knowledge likely to be reused. Use a
   stable `category` and an operation-specific `key`. In `value` or `content`,
   state when the procedure applies, required inputs, ordered steps, the
   success check, and known exceptions. Name the relevant skill if it holds
   the maintained procedure. Include the reason for durable decisions. Update
   the existing entry or use `judge` when it is superseded.

Keep secrets, credentials, and raw logs out of memory. Verify current claims
from their source and apply the current authorization and Workspace rules.

## Progressive disclosure

Read only the reference needed for the current action:

- `references/knowledge.md` — detailed actions (`relate`, `judge`, `feedback`,
  `gotcha`, `consolidate`, `restore`, `timeline`, `rooms`, `health`,
  `embeddings_*`), lifecycle/archive rules, and export/import formats.
- Do not load it for a plain recall/remember; do not preload other memory skills.
