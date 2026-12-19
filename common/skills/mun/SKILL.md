---
name: mun
description: Use automatically for a procedure shared across projects, resuming unfinished work, recalling a past task, or handling a requested portable handoff.
---
<!-- harr-managed-skill-v1 -->

# mun — shared memory and memory layers

Invoke the `ctx_memory`, `ctx_session`, `ctx_summary`, and `ctx_package`
capabilities through the host's advertised `ctx_call` route
(`name="<capability>"`, host-prefixed where the host requires it). Do not run
upstream `lean-ctx setup`, `onboard`, or `update`; do not use LeanCTX to edit
files or discover edit/patch tools.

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

Use the conversation context first; when a request depends on prior work
outside it, pick the layer that answers the question without waiting for a
skill or tool name:

- Shared method → `ctx_memory` `get` with a keyword query naming the action
  and system; verified cross-project procedures are recorded as `pattern` via
  `put` (`agent` + category `fact|decision|blocker|pattern`), with scope,
  steps, and success check. Recipe template and gates: `mimir`.
- Resume → `ctx_session` `load`/`status`; record `task`/`finding`/`decision`
  at milestones, `save` at meaningful checkpoints.
- Past task → `ctx_summary` `recall`; `record` compact digests; a reusable
  procedure it established goes to `ctx_knowledge` (skill `hug`).
- Explicit portable handoff → `ctx_package`. Harr disables `auto_capture` and
  `journal_enabled`.

Keep project-only sensitive facts, secrets, and credentials out of the global
store; verify current claims from their source.

## Progressive disclosure

Read only the reference for the layer you are using:

- `references/shared-memory.md` — `ctx_memory` store details and actions.
- `references/session-layers.md` — `ctx_session`, `ctx_summary`,
  episodes/archive, and `ctx_package`.

Do not preload both references or the project-knowledge skill `hug`.
