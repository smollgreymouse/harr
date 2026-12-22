# Harr 1.4.0

- Tool-search quality layer for `ctx_tools find` (plan and implementation
  journal in `docs/LEANCTX_TOOL_SEARCH_PLAN.md`).
- `ctx_tools find` becomes tunable and measurable: a new `[gateway.search]`
  section adds curated search keys (`[[gateway.search_keys]]`, rendered by
  `harr leanctx apply` from the repository baseline
  `common/leanctx/tool-search-keys.toml` plus the user override file
  `~/.config/harr/tool-search-keys.toml`), additive name-part and
  key-phrase bonuses, an exact bare-name pin, and an optional noise cut.
  Defaults keep the previous ranking byte-identical (`legacy = true`); the
  new layers sit on top of the unchanged BM25 skeleton.
- Tool-search trail: every `find`/`call`/`refresh` is recorded to
  `~/.local/state/lean-ctx/tool-search.jsonl` (query text per
  `trail_query`, shown + deep candidate handles, per-call outcome) with
  per-call attribution; new `ctx_tools` actions `stats` (miss classes,
  T1–T3, registry), `status` (effective config, key validation, semantic
  state) and `check` (probe cases with trial keys, optional legacy A/B).
- Semantic layer: per-tool embeddings of name parts + description + keys
  in `gateway/tool_embeddings.json`; the first semantic `find` warms the
  engine in a detached thread; the bonus applies only on a fully covered
  catalog; `reindex` rebuilds manually. `semantic = "on"` is enabled per
  host profile after calibration.
- mimir gains the tool-search ritual (`references/tool-search.md` on all
  agents): on request it reads `stats`, proposes keys, accepts them only
  through `check`, and records the numbers in the `metrics` room.
  `AGENTS.md` is unchanged; tool selection rules come from the config and
  the suit, not from the policy text.
- Engine fixes: a failed embedding-engine load is retried after a 60 s
  cooldown instead of poisoning the process forever, and diagnostics name
  the real cause (load failure reason or the resolved ONNX Runtime path).
- Bundled LeanCTX is pinned to `harr-v3.11.0-unified.14` (lean-ctx
  [PR #28](https://github.com/smollgreymouse/lean-ctx/pull/28)).
