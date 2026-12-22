# mimir reference — tool-search ritual (ctx_tools find quality)

Load only when the user asks for tool-search analysis, tool keys or
`ctx_tools` find quality. Read-only by default; the only writes are key
files, suit cases and metrics facts, all after explicit user request.

## Sources (read-only)

- Trail: `~/.local/state/lean-ctx/tool-search.jsonl` (+ `.old`), one JSON
  line per find/call/refresh, UTC. `query` follows `trail_query`
  (full|tokens|none).
- Live ranker state: `ctx_tools {"action":"status"}` — effective settings,
  profile, catalog size, key validation (loaded/orphans/rejected, INACTIVE
  while legacy ranking is on), semantic state, trail file state.
- Miss classes + T1/T2/T3 + registry: `ctx_tools {"action":"stats"}` (window
  by `since`).

## Miss classes (stats)

| Class | Label was | Cure |
|---|---|---|
| unrecognized | in shown, agent re-searched | clearer description wording / better key |
| cut_off | in deep, below top_n | `top_n`, server-name weight, noise cut |
| not_found | absent from deep | keys / semantic layer / description edit |
| nothing | chain ended without a call | clean empty-answer handling |
| direct | call without a preceding find | normal (policy-named handles) |

## Ritual (on user request only)

1. `ctx_tools {"action":"stats","since":"<UTC ISO, window start>"}` — classes,
   T1–T3, registry.
2. Key candidates: up to three per miss chain, phrased as the agent wrote
   them (en + ru), for the finally-called handle.
3. Acceptance: `ctx_tools {"action":"check","cases":[...],"keys":{...},"compare":true}`
   — expected handle first on every case, and no case worse than legacy.
   Cases come from `common/gateway/tool-search-suite.toml` (the suit) plus
   the new registry pairs.
4. Write accepted keys to `~/.config/harr/tool-search-keys.toml`
   (`[[search_keys]]` / `handle` / `keys`, ≤ 8 keys, ≤ 6 tokens, never
   another tool's bare name; a user entry replaces the handle's list), add
   new cases to the suit, numbers to room `metrics` (`tools-m1..m3`,
   `tools-keys`, ≤ 500 Б each), clean orphans via status.
5. `harr leanctx apply`, then `ctx_tools {"action":"status"}` — keys loaded,
   ranker mode as expected. Keys apply without restarts (config-read per
   call); `reindex` is only needed after a model change (PR-C store).
6. Recipes for successful paths name the `server::tool` and the query that
   found it (fast-path step 5).
7. Commits and MRs — only on separate request.

## Flips (user-gated, plan §11)

- Lexics flip: managed config `legacy = true` → `false` after the first suit
  pass on the live catalog (bare names 100%, no case worse than legacy);
  staged per profile starting with harr-zcode.
- Semantic flip: `semantic = "off"` → `"on"` per profile after
  `semantic_weight`/`semantic_min_cos` calibration on the suit + registry.
- Every flip: record before/after T1–T3 as `tools-m1` facts.

## EXACT COMMANDS

Trail window (replace PREFIX with the UTC date prefix):
```
jq -r 'select(.event=="call") | .handle' ~/.local/state/lean-ctx/tool-search.jsonl | sort | uniq -c | sort -rn | head
```
Status and stats are single ctx_tools calls — run them verbatim:
```
ctx_tools {"action":"status"}
ctx_tools {"action":"stats","since":"<UTC ISO>"}
```
If real output deviates from this block, fix the block — do not improvise.
