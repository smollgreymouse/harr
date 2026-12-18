# mimir reference — memory-economy metrics

Load only when computing metrics: stage 4 ritual, or the user asks "metrics".
Goal: prove memory replaces research. Numbers live in ctx_knowledge (room
`metrics`, fallback `observation`; keys `mem-econ-m1..m4`), updated in place —
history via rev/timeline. Never in always-on context; never in handoffs.

## Sources (read-only, bounded)

- metering: `~/.local/share/lean-ctx/metering.jsonl` — per-call
  `{timestamp, tool_name, input_tokens, output_tokens, savings_tokens}`.
  **Inner tool names are recorded** (`ctx_knowledge`, `ctx_memory`, …), but
  ctx_call-dispatched memory capabilities carry **zero tokens** — only their
  call counts are usable. Investigation tools carry real tokens. No session
  id. Unbounded file: never scan whole — grep the window's date prefix first.
- cost_attribution: `~/.local/state/lean-ctx/cost_attribution.json` (NOT the
  legacy `~/.local/share/lean-ctx/` copy) — per-session
  `{agent_type, tools_used histogram, totals, cost_usd, last_seen}`, cap 500.
  Memory calls are folded into `ctx_call` here — per-session recall share is
  not derivable today.
- ctx_knowledge `health` + per-fact fields (never-retrieved, stale, quality,
  confidence, confirmed×N, rooms).
- ZCode file memory: bytes + entry count of `MEMORY.md` (index only; no
  access counters exist).

## Metrics (v1 reality)

| M | What | Formula / source | Target |
|---|---|---|---|
| M1 | recall activity + win | BLOCKED for session share (needs metering session id). Proxy: `ctx_knowledge`+`ctx_memory` call counts per window (metering). Win signal: `feedback` up on the used fact | trend up; win deferred |
| M2 | economy | inv_tokens/window (ctx_tools+ctx_read+ctx_search+ctx_glob; ctx_shell = execution, excluded) + mem_calls/window. Token ratio mem/(mem+inv) deferred — memory side records 0 tokens | inv trend down; mem calls up |
| M3 | store health | never-retrieved/active ≤20%, stale = 0, avg quality ≥0.8, procedures confidence ≥80%, code_health noise = 0 (health) | gates |
| M4 | file index | MEMORY.md bytes ≤4096, entries ≤~25 (trigger-first descriptions); misses since last ritual: self-reported rare/none | gates |

Known blind spot: native host reads (ZCode Read/Grep) are invisible to
LeanCTX — M2 tracks the LeanCTX-traffic share only; treat as trend.

## Rituals

- LIGHT — every stage 4 after a fill session: M3 health, M4 index size,
  confirm feedback was given for every used recipe; update facts in place.
- FULL — every 7 days or on user request "metrics": LIGHT + metering window
  (grep date prefix, pipe to awk/jq — never the whole file) + cost_attribution
  read; update all four facts.
- Storage: `remember`, room `metrics` (fallback `observation`), fact ≤300 Б:
  `{window, value, prev, asof, notes}`. Recalibrate targets after two FULL
  rituals.

## lean-ctx backlog (separate release, not this skill's PR)

1. metering: session/agent id per line → unlocks M1 (session share, "first
   call was a memory call").
2. metering: token accounting for ctx_call-dispatched inner capabilities
   (today they log 0) → unlocks the M2 token ratio.
3. metering rotation (18+ MB, unbounded).
