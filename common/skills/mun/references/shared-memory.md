# mun reference — shared cross-agent memory (`ctx_memory`)

- Store: `~/.local/share/lean-ctx/shared_context.jsonl`.
- Identity is `BLAKE3(content)`; identical content updates the existing entry.
- Categories: `fact`, `decision`, `blocker`, `pattern`; default confidence 0.8.
- Actions: `put`, `get`, `list`, `stats`, `prune`.
- `get` is BM25 lexical search, not vector/semantic search.
- Use for durable cross-project/cross-agent facts that other agents should see.
- Do not put project-only sensitive facts, secrets, or credentials here — this
  store is global. Structured project facts belong in `ctx_knowledge`.
- `put` with `agent` and `category`; `get` with a keyword `query`; run `prune`
  only as maintenance or on explicit request.
