---
name: hug
description: Harr project knowledge memory via LeanCTX ctx_knowledge — recall, remember, consolidate, relations, gotchas for project-scoped facts and decisions. Use when the user asks what the project knows, to remember or recall project facts/decisions, or at session start and after milestones.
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

Use for durable **project-scoped** facts, decisions, conventions, blockers,
patterns, gotchas: "what is true about this project". Do not use for global
cross-agent facts (`ctx_memory`), current session state (`ctx_session`), session
digests (`ctx_summary`), secrets, or raw logs.

## Core workflow

- **Start / recall**: when the task depends on prior project context, call
  `action="recall"`, `query="<task>"`, `mode="auto"|"hybrid"|"semantic"|"exact"`,
  or `action="status"`/`wakeup`. Cross-project `search` is audited and
  boundary/privacy-gated.
- **Verify**: recalled facts are leads, not proof. Confirm code/behavior in
  source, and check confidence, archived/`valid_until`, revisions, contradictions.
- **After verified milestones**: `action="remember"` with stable `category`,
  `key`, `value`/`content`, optional `confidence`. One fact per key; include the
  *why* for decisions. Prefer updating the same key or `judge` over duplicates.
- **Never**: store secrets, tokens, credentials, or large command/log dumps.

## Progressive disclosure

Read only the reference needed for the current action:

- `references/knowledge.md` — detailed actions (`relate`, `judge`, `feedback`,
  `gotcha`, `consolidate`, `restore`, `timeline`, `rooms`, `health`,
  `embeddings_*`), lifecycle/archive rules, and export/import formats.
- Do not load it for a plain recall/remember; do not preload other memory skills.
