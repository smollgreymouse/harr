---
name: mimir
description: Use when investigating how projects or services connect (links, event paths, causes and fixes), after a verified success to write the memory recipe, or when the user asks for memory metrics; owns memory hygiene - promote, merge, prune across all layers.
---
<!-- harr-managed-skill-v1 -->

# mimir — memory curator and cross-project investigator

Mimir keeps the source full that agents drink from: recipes that remove
research. Run the stages you need; every stage ends with a written artifact,
so interruption is safe. Recall/remember syntax: skill `hug`; layer map:
skill `mun`.

## Triggers

- Load for: a task crossing a project/service boundary; a failure with an
  unknown cause; a task just closed successfully (write the recipe); planned
  memory hygiene; user asks for memory metrics or session analysis
  (`references/metrics.md`); user asks for tool-search analysis, tool keys
  or `ctx_tools` find quality (`references/tool-search.md`).
- Do NOT load for a full audit of every neighboring project. The link map
  grows one boundary at a time, only when a task actually crosses it.
- Skip entirely when the stage 0 recall returns a complete recipe — that is
  the economy this skill exists for.

## Fast path — recipe after a verified success

1. Fill the recipe template below; ≤ 1 КБ total.
2. `ctx_knowledge` `remember` (category/key per template; route cross-project
   records to `ctx_memory` per the `mun` layer table).
3. Dry-run: `recall` with the canonical query (`verb object system`) — the
   recipe must return first and complete; then `feedback` up, or down + fix.
4. If the task came from a `.handoff/` file, update or close its Next step.
5. Feedback on the used recipe — up if it worked without further research,
   down + edit otherwise. Mandatory: it is the recall-success signal.

## Recipe template (ctx_knowledge, room: procedure) — ≤ 1 КБ

category: procedure
key: <verb>-<object>-<system>        # e.g. rebind-rootless-leanctx-zcode
Applies: <condition when to take this recipe, not a task title>
Inputs:  <what must be ready/known before step 1>
Steps:   <numbered exact commands; step 1 is the most diagnostic>
Success: <one yes/no check, runnable as a command>
Except:  <when NOT to apply / what breaks>

Record a recipe only after executing it exactly as written, without reading
code. Query rule: queries use "verb object system" so they lexically match
keys.

## Stages

- Stage 0 — Scope (≤10 lines): symptom/behavior + involved systems + what
  counts as an answer. Recall first; a complete recipe ends the job.
- Stage 1 — Links map: inventory roots (`workspace_get`, neighbors under
  `~/Projects`; add-only `workspace_sync` when a root is missing). Per
  boundary, in order: CodeGraph explore → search configs (`ctx_shell` `rg`) for
  hosts/URLs/ports/k8s namespaces → git remotes (`harr git`) → CI triggers
  (`gitlab::*`) →
  runtime (`harr kubectl` svc/ingress; kibana/grafana cross-references).
  Artifact: a `links` fact (≤300 Б, key `link-<from>-<to>`) — playbook in
  `references/links-map.md`.
- Stage 2 — Event paths: from entry points, trace propagation to the observed
  effect; confirm ordering with logs (kibana, narrow index+window),
  dashboards (grafana), k8s events. Artifact: an `events` fact or gotcha
  (≤500 Б, key `path-<trigger-slug>`) — playbook in
  `references/event-paths.md`.
- Stage 3 — Cause/fix recipes: for each confirmed cause→fix chain write the
  ordered first checks (most diagnostic first), the exception ladder (what is
  NOT the cause and how to rule it out in one step), fix steps + success
  check. Validate by executing the recipe as written. Artifact: recipe ≤1 КБ.
  Multi-source cause hunts (links/events were used) generalize into a
  diagnostics recipe (`why-<symptom>-<system>`, room `diagnostics`, ≤2 КБ):
  the checks that actually worked, in informativeness order, discarded paths
  in Except; record after the first confirmed interpretation pass — template
  and example in `references/recipe-qa.md`.
- Stage 4 — Fill and prune: route by the `mun` layer table; dry-run recall
  test; hygiene via `health`/`lifecycle_report` — archive never-retrieved
  noise, push status records to git/history instead of memory.

## Limits (invariants)

- Recipe ≤1 КБ; diagnostics ≤2 КБ; fact ≤500 Б; link ≤300 Б; every record
  self-sufficient (steps and success check in the text — never "source:
  README").
- Record only after verification; project scope → `ctx_knowledge`,
  cross-project → `ctx_memory`; secrets and credentials nowhere.
- Removal only via archive/consolidate/restore — never hand-edit live stores.

## ZCode file memory (~/.zcode/cli/memories/<project>/memory/MEMORY.md)

There is no retrieval engine here: the session starts with the whole
generated index in context (one line per file: name + description), and a
"query result" is one file body read in full. Every file costs exactly one
index line, so the rules govern the index, not the store:

- Index budget ≤ 4 КБ total. Description ≤ 150 chars, trigger-first: "when to
  open this file", never "what happened". Store size follows from curation —
  do not chase an entry count.
- An entry describes a machine/user constraint or a durable recipe, never a
  task status, release log (dates, SHAs, PR numbers live in git), or an
  explanation. Status lines are pruned for precision (they misdirect file
  selection), not for size.
- One fact per file (body ≤ ~2 КБ) — that body is the entire query output.
- Auto-capture may append entries; prune at session close: merge statuses
  into at most one "recent work" line, delete the rest.
- A verified reusable procedure → promote to `ctx_knowledge` (stage 4), then
  delete the file entry.
- Session start: read the index once; open entry files only when the task
  needs them.
