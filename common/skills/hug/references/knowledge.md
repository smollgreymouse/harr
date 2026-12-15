# hug reference — `ctx_knowledge` actions, lifecycle, and formats

Load this reference only when project knowledge needs more than simple
recall/remember.

## Recall behavior

- Modes: `auto`, `hybrid`, `semantic`, `exact`. Semantic recall uses the
  per-project embeddings sidecar; if embeddings are unavailable or stale, use
  exact/lexical recall and reindex when appropriate.
- Inspect with `status`, `health`, `timeline`, `rooms`, `lifecycle_report`,
  `embeddings_status`.
- Cross-project `search` respects `boundary_policy` and fact privacy
  (`project_only` by default); do not assume foreign facts are visible.

## Update and conflict handling

- `judge`: compare a fact with a target using
  `supersedes|compatible|unrelated`; `supersedes` archives the previous fact.
- `feedback`: up/down adjusts fact quality/confidence signals.
- `relate` / `unrelate` / `relations` / `relations_diagram`: link facts.
- `gotcha`: record pitfalls with `trigger`, `resolution`, `severity`.
- Prefer supersede/feedback over `remove`; remove only on explicit request.

## Lifecycle / maintenance

- `consolidate` imports the latest session findings/decisions and runs memory
  lifecycle (decay, consolidation, archive, compaction). It is capacity-bounded
  and lossless: `restore` recovers archived facts/history/procedures/patterns.
- Do not hand-edit live LeanCTX stores.

## Formats

- Native JSON is the source of truth.
- OKF Markdown bundle is for git/hand-editing/sharing.
- simple/jsonl is flat interop; `ctxpkg` is signed curation.
- Editor rules are standing instructions, not a knowledge store.
