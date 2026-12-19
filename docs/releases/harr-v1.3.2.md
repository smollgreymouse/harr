# Harr 1.3.2

- The mimir skill ships to all agents: the memory curator that writes
  reusable recipes (procedure ≤1 КБ, diagnostics ≤2 КБ) after verified
  successes, generalizes multi-source cause hunts, and owns memory hygiene.
  Metrics are manual-run only (EXACT COMMANDS reference), so the system adds
  no always-on context cost beyond the skill listing line.
- The compact memory-workflow rule replaces the long block in the policy
  template (recipes over research: one recall before a repeatable operation,
  one remember after a verified success); hug/mun slimmed accordingly.
- Bundled LeanCTX is pinned to `harr-v3.11.0-unified.13` (lean-ctx
  [PR #27](https://github.com/smollgreymouse/lean-ctx/pull/27)): every
  metered call now carries `agent_id`/`session_id` attribution, and
  ctx_call-dispatched capabilities record real token estimates — unlocking
  the memory-vs-research token metrics (mimir `references/metrics.md`).
  The ZCode file-memory rule (index ≤4 КБ, trigger-first descriptions) rides
  in the mimir ZCode variant.
