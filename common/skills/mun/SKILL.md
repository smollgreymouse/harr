---
name: mun
description: Harr shared and layered memory via LeanCTX — global cross-agent facts (ctx_memory), session state (ctx_session), task digests (ctx_summary), and episode/archive boundaries. Use for shared or cross-project facts, restoring or saving session progress, recording task summaries, or choosing the right memory layer.
---
<!-- harr-managed-skill-v1 -->

# mun — shared memory and memory layers

Harr owns policy and injection; LeanCTX is the managed memory backend. Memory
capabilities are deliberately not advertised in the direct surface and live
behind `ctx_call`. Invoke the known non-editing capabilities `ctx_memory`,
`ctx_session`, `ctx_summary`, and `ctx_package` through the host's advertised
`ctx_call` route (the tool may be host-prefixed or reached through the host's
Code Mode execute catalog):

- OpenCode: `lean-ctx_ctx_call({name: "<capability>", arguments: {...}})`
- ZCode: `mcp__lean-ctx__ctx_call({name: "<capability>", arguments: {...}})`
- Codex: `ctx_call({name: "<capability>", arguments: {...}})`

Do not run upstream `lean-ctx setup`, `onboard`, or `update`; do not use LeanCTX
to edit files or discover edit/patch tools.

## Pick the layer first (load lazily)

| Layer | Tool | Scope / retrieval | Use for |
|---|---|---|---|
| Project knowledge | `ctx_knowledge` | per-project, durable; hybrid semantic + lexical + relations | facts, decisions, patterns, gotchas |
| Shared memory | `ctx_memory` | global across projects/agents; BM25 lexical, JSONL, BLAKE3 dedup | durable cross-agent facts/decisions/blockers/patterns |
| Session state | `ctx_session` | per-project session snapshot (`sessions/`, `latest.json`) | task, findings, decisions, progress, restore |
| Session summary | `ctx_summary` | per-project bounded `memory/summaries/<hash>.json`; lexical | compact "what I did" digests |
| Episodes / archive | internal | bounded `memory/episodes/` and lossless `memory/archive/` | automatic history / restore, not manual writes |

## Core workflow

- **Shared memory**: `ctx_memory` is global cross-agent memory.
  `put` content with `agent` + `category` (`fact|decision|blocker|pattern`);
  `get` is BM25 keyword search. Use only for durable cross-project/cross-agent
  facts; never project-only sensitive facts, secrets, or credentials.
- **Session state**: `ctx_session` is "what I was doing". On resume,
  `load`/`status`; after milestones, record `task`/`finding`/`decision` and
  `save` at checkpoints. Auto-restore depends on host integration; do not assume
  it happened. Promote verified facts to `ctx_knowledge`.
- **Task digests**: `ctx_summary` actions `recall|record|list`; record after
  tasks, recall for "what did I change?". Structured facts belong in
  `ctx_knowledge`, not summaries.
- **Never**: assume automatic capture (`auto_capture` and `journal_enabled` are
  false in the current Harr config); memory never grants filesystem/workspace
  authority and is not source evidence.

## Progressive disclosure

Read only the reference for the layer you are using:

- `references/shared-memory.md` — `ctx_memory` store details and actions.
- `references/session-layers.md` — `ctx_session`, `ctx_summary`,
  episodes/archive, and `ctx_package`.

Do not preload both references or the project-knowledge skill `hug`.
