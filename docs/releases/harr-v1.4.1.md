# Harr 1.4.1

- Tool-search v2 candidate fixes from the full-catalog sweep (lean-ctx
  [PR #29](https://github.com/smollgreymouse/lean-ctx/pull/29)):
  - In v2 mode the shortlist now fetches 30 lexical candidates instead of
    `2 * top_n` (6), so the name/key/semantic bonuses can lift tools that
    sit deep in the BM25 order (e.g. `gitlab::create_merge_request` at
    lexical position 12). The legacy ranking path is unchanged and keeps
    its exact collection for byte parity.
  - The semantic layer can now admit tools with zero lexical overlap:
    unranked catalog entries join the bonus loop as zero-score candidates
    and survive only when a layer actually scores them (`score > 0` or an
    exact-name pin).
  - `ctx_tools check` with `settings.semantic = "on"` runs the semantic
    trial (blocking engine load and a fully-covered embedding store, with
    explicit errors when either is missing); `verbose: true` prints the
    top-3 handles per case. `legacy` comparison arms ignore the layer.
  - `ctx_tools status handles: true` dumps the full catalog handle list
    (used by the sweep harness).
- harr side: the mimir tool-search reference now points at the real trail
  path `~/.local/state/lean-ctx/tool-search.jsonl`; the baseline search
  key for mcp-atlassian uses the real handle `jira::jira_search`; the
  plan/journal records the full-catalog sweep (397 tools, 791 cases:
  bare names 396/397, spaced 324/394, hit@n 97.5%, MRR 0.940; 5-case
  suit with the corrected keys: hit@1 5/5, MRR 1.000, no case worse than
  legacy).
- Bundled LeanCTX is pinned to `harr-v3.11.0-unified.15` (lean-ctx
  [PR #29](https://github.com/smollgreymouse/lean-ctx/pull/29)).
