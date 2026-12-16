---
name: mun
description: Use automatically for a procedure shared across projects, resuming unfinished work, recalling a past task, or handling a requested portable handoff.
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
| Project knowledge | `ctx_knowledge` | per-project, durable; hybrid semantic + lexical + relations | how to repeat a project action, project facts and decisions |
| Shared memory | `ctx_memory` | global across projects/agents; BM25 lexical, JSONL, BLAKE3 dedup | reusable cross-project procedures, facts, decisions, blockers, and patterns |
| Session state | `ctx_session` | per-project session snapshot (`sessions/`, `latest.json`) | task, findings, decisions, progress, restore |
| Session summary | `ctx_summary` | per-project bounded `memory/summaries/<hash>.json`; lexical | compact "what I did" digests |
| Context package | `ctx_package` | portable context bundle | explicit transfer or handoff |
| Episodes / archive | internal | bounded `memory/episodes/` and lossless `memory/archive/` | historical context and restore |

## Core workflow

Use the available conversation context first. When a natural-language request
depends on prior work outside that context, select the layer that answers the
question without waiting for a skill or tool name. Consult another layer when
it can answer a specific remaining question.

- For a method shared across projects, start with `ctx_memory`, `action="get"`,
  and a keyword query naming the action and system. If it supplies the
  procedure, check the current prerequisites and proceed. Use `put` with
  `agent` and a category (`fact|decision|blocker|pattern`) for durable shared
  knowledge. Record a verified procedure as a `pattern` with its scope,
  steps, and success check. Keep project-only sensitive facts, secrets, and
  credentials out of the global store.
- To resume unfinished work, use `ctx_session` with `load` or `status`. Record
  `task`, `finding`, or `decision` at milestones and `save` at meaningful
  checkpoints. Confirm whether the host restored the session automatically.
- To recover what happened on a past task, query `ctx_summary` with
  `action="recall"`. Use `record` for compact digests that will help later
  sessions. When a past task established a reusable project procedure, record
  that procedure in `ctx_knowledge`.
- Use `ctx_package` for an explicit portable handoff. Harr disables
  `auto_capture` and `journal_enabled`. Verify current claims from their source
  and apply the current authorization and Workspace rules.

## Progressive disclosure

Read only the reference for the layer you are using:

- `references/shared-memory.md` — `ctx_memory` store details and actions.
- `references/session-layers.md` — `ctx_session`, `ctx_summary`,
  episodes/archive, and `ctx_package`.

Do not preload both references or the project-knowledge skill `hug`.
