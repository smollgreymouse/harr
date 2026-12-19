# mimir reference — event paths (stage 2)

Load only while tracing how an event propagates between systems.

## Trace procedure

1. Anchor the observable: the exact symptom (log line, metric, user-visible
   behavior) and its first-seen timestamp.
2. Walk backwards against the links map: for each A→B link, identify what A
   emits that B consumes (payload, call, artifact, schedule).
3. Confirm ordering with evidence, in this preference order:
   - kibana `search_logs`: narrow index pattern + tight time window + one
     field set; correlate by request/trace/correlation id, never by guessing.
   - `harr kubectl get events` scoped to the namespace of the link target.
   - grafana `get_dashboard_summary` / targeted panel queries for rate/latency
     shape changes around the timestamp.
4. Name the propagation chain explicitly:
   `trigger → [component: effect] → symptom`, one hop per bracket.

## Record format (ctx_knowledge, room `events` ≤500 Б, or gotcha ≤300 Б)

key: path-<trigger-slug>
trigger → [A: effect] → [B: effect] → symptom | breaks first: <weakest link>
| confirm: <one query or command that reproduces the chain>

Use a `gotcha` instead when the chain is a trap (misleading symptom, silent
swallow, order dependence) rather than a regular flow:

key-style trigger ≤1 line; resolution ≤3 lines; severity low|medium|high.

## Rules

- Two hops that are inferred but unconfirmed stay out of the record; mark the
  chain ends you actually verified.
- Prefer one chain per record. A chain that branches into two symptoms is two
  records sharing a `link-*` reference.
- Time windows: never widen a log query to "find something"; if the window is
  wrong, fix the anchor first.
- When a chain reveals a missing link in the map, record that `links` fact in
  the same run (stage 1 artifact).
