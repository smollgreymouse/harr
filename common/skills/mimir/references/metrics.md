# mimir reference — memory-economy metrics

Load only when the user asks: "metrics", session analysis, or a reported success/problem. Stage 4 never loads this reference.
Goal: prove memory replaces research. Numbers live in ctx_knowledge (room
`metrics`, fallback `observation`; keys `mem-econ-m1..m4`), updated in place —
history via rev/timeline. Never in always-on context; never in handoffs.

## Sources (read-only, bounded)

- metering: `~/.local/share/lean-ctx/metering.jsonl` — per-call
  `{timestamp, tool_name, input_tokens, output_tokens, savings_tokens}`.
  **Inner tool names are recorded** (`ctx_knowledge`, `ctx_memory`, …) and
  **since lean-ctx unified.13 they carry real tokens plus `agent_id` and
  `session_id` attribution**; pre-13 lines log zero tokens for ctx_call-
  dispatched memory capabilities (call counts only). Unbounded file: never
  scan whole — grep the window's date prefix first.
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
| M1 | recall reach + win | sessions grouped by `agent_id` (metering since unified.13; agent_type via cost_attribution join). win = first metered call of the session is a memory call AND investigation calls = 0. Direct signal: `feedback` up on the used fact | reach ≥ 80%; win ≥ 40% |
| M2 | economy | mem_tokens vs inv_tokens per window (metering; mem = ctx_knowledge+ctx_memory+ctx_session+ctx_summary+ctx_package+ctx_semantic_search, inv = ctx_tools+ctx_read+ctx_search+ctx_glob; ctx_shell = execution, excluded). Ratio mem/(mem+inv). Pre-unified.13 installs: inv tokens only + mem call counts | inv trend down; mem share up |
| M3 | store health | never-retrieved/active ≤20%, stale = 0, avg quality ≥0.8, procedures confidence ≥80%, code_health noise = 0 (health) | gates |
| M4 | file index | MEMORY.md bytes ≤4096, entries ≤~25 (trigger-first descriptions); misses since last ritual: self-reported rare/none | gates |

Known blind spot: native host reads (ZCode Read/Grep) are invisible to
LeanCTX — M2 tracks the LeanCTX-traffic share only; treat as trend.

## Ritual (on user request only — no scheduled counting)

Triggered ONLY when the user asks for metrics or session analysis ("metrics",
"проанализируй сессию") or reports a success/problem and calls mimir on it.
Stage 4 does not count metrics. Run the EXACT COMMANDS below, compare to the
gates, update facts m2/m3/m4 in place (m1 stays dormant). If the request is a
session analysis, prefer stages 0–3 artifacts (recipes/links/gotchas) over
numbers — metrics serve the analysis, not the reverse.
Feedback (fast-path step 5) is the only always-on quality signal; nothing else
runs automatically. Targets are start values; recalibrate from accumulated
manual runs.
Storage: remember, room metrics (fallback observation), fact ≤300 Б:
{window, value, prev, asof, notes}. Never in handoffs.

## EXACT COMMANDS (the only sanctioned way to count)

Determinism matters even more for manual runs: one canonical command per
source, run verbatim — no ad-hoc parsing (two parsing bugs already happened:
timestamp offset, zero tokens). Each command carries an expected-output
sample; if the real output deviates, fix this block, do not improvise.

Set the window once: `SINCE=<ISO datetime, 7 days ago>` / `PREFIX=<ISO date,
7 days ago>` — never mix date conventions.

M3 — ctx_call → ctx_knowledge, action="health".
  sample: never-retrieved 1, stale 0, avg quality 0.73, rooms {...}

M4 — printf '%s bytes, %s entries\n' "$(wc -c < <INDEX>)" \
       "$(grep -c '^- \[' <INDEX>)"        # <INDEX> = the project MEMORY.md
  sample: "13585 bytes, 41 entries"

M2a — SINCE=<ISO datetime 7d ago>; jq --arg since "$SINCE" '.agents |
  to_entries | map(select(.value.last_seen >= $since)) | group_by(
  .value.agent_type) | map({(.[0].value.agent_type): {sessions: length,
  avg_tok: ((map(.value.total_input_tokens + .value.total_output_tokens) |
  add) / length), cost_usd: (map(.value.cost_usd) | add)}}) | add' \
  ~/.local/state/lean-ctx/cost_attribution.json
  sample: {"codex-mcp-client":{"sessions":3,"avg_tok":361259.7,
  "cost_usd":10.63}, "opencode":{"sessions":10,"avg_tok":415544.9,
  "cost_usd":40.51}, "zcode":{"sessions":11,"avg_tok":140875.7,
  "cost_usd":13.86}}

M2b — awk -F'"tool_name":"' '{if (NF<2) next; split($2,a,"\""); t=a[1];
  line=$0; i=0; o=0; if (match(line,/"input_tokens":[0-9]+/))
  i=substr(line,RSTART+15,RLENGTH-15)+0; if (match(line,/"output_tokens":
  [0-9]+/)) o=substr(line,RSTART+16,RLENGTH-16)+0; ts=substr($0,15,10);
  mem=(t=="ctx_knowledge"||t=="ctx_memory"||t=="ctx_session"||t=="ctx_summary"
  ||t=="ctx_package"||t=="ctx_semantic_search"); inv=(t=="ctx_tools"||
  t=="ctx_read"||t=="ctx_search"||t=="ctx_glob"); if(ts>=PREFIX){ if(mem)mc++;
  else if(inv){ic++; it+=i+o}}} END{print "mem_calls="mc" inv_calls="ic"
  " inv_tok="it}' ~/.local/share/lean-ctx/metering.jsonl
  sample: "mem_calls=39 inv_calls=998 inv_tok=1834401" (PREFIX=2026-12-18)

## lean-ctx notes

Attribution (`agent_id`/`session_id`) and real token accounting for
ctx_call-dispatched capabilities landed in unified.13 (lean-ctx PR #27; the
harr pin rides this release — pre-13 installs keep the v1 degraded metrics).
Remaining: metering.jsonl rotation (18+ MB, unbounded) — separate task.
