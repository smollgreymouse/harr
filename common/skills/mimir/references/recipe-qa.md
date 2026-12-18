# mimir reference — recipe quality gates and hygiene (stages 3–4)

Load only when writing, validating, or pruning memory records.

## Quality gates for a recipe (all must hold before `remember`)

1. Executed as written: every step was run verbatim in this or the source
   task, without reading code to interpret it.
2. Self-sufficient: steps and success check are complete in the text; no
   "source: README", no "see ticket".
3. Ordered by diagnosis: step 1 answers "is it even this?" — the most
   diagnostic, cheapest check; later steps ordered by descending probability.
4. Exception ladder present: at least the top "looks like it but isn't" trap
   and the one-step way to rule it out.
5. Success check is runnable and binary (exit code, exact output, version
   string — not "works").
6. ≤1 КБ. Anything over: split into a recipe + a `links`/`events` fact.

## Dry-run recall test (mandatory after every `remember`)

- Query with the words a future agent would type: `verb object system`
  (e.g. `rebind rootless leanctx zcode`).
- Pass = the recipe returns first and complete. Fail = fix the key or the
  first two lines (BM25/lexical weight the beginning), re-test, then
  `feedback` up.

## Rewriting prose procedures (one-time migration)

- Take the existing record's source (it names it, e.g. a README section or a
  workflow file), not the prose itself; re-derive steps from the source.
- Preserve the original key; `remember` with the same category/key updates
  in place; verify with a category listing that no duplicate appeared, and
  `judge supersedes` if it did.

## Hygiene rituals (stage 4, periodic)

- `ctx_knowledge health`: keep avg quality ≥0.7; archive facts never
  retrieved after 30 days unless they are constraints.
- Rooms balance: `procedure` and `gotcha` are the value rooms; `code_health`
  noise (auto-generated complexity notes) is prunable wholesale when its
  share exceeds a third of the store.
- Status records (release logs, "merged/pruned/cleaned" notes) do not belong
  in memory — they live in git history, tags, and release notes. Merge the
  recent ones into one line at most.
- `consolidate` for decay/compaction; `restore` is the only recovery path.
  Never hand-edit live stores.

## Limits

Recipe ≤1 КБ | fact ≤500 Б | link ≤300 Б | gotcha ≤300 Б | pattern (ctx_memory)
≤1 КБ with the BM25 keywords in the first two lines.
