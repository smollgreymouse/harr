# Harr 1.1.0

- Harr's agent policy selects applicable skills from the task. When a project procedure or decision is missing from the conversation, the agent queries project knowledge, checks the current prerequisites, and investigates any remaining gaps. The `hug` and `mun` skills describe which memory layer to use and what to save for future tasks.
- Harr keeps memory capabilities behind `ctx_call` and leaves them out of the direct MCP tool list. OpenCode and ZCode continue to use their compact host profiles. ([#110](https://github.com/smollgreymouse/harr/pull/110))
- CodeGraph remains the first step for cross-file investigation. If it cannot answer a targeted question, Harr allows LeanCTX fallbacks for call graphs, impact, dependencies, architecture, and repository maps through `ctx_call`. ([#109](https://github.com/smollgreymouse/harr/pull/109))
- `ctx_url_read` can read an exact public URL through `ctx_call` when the configured Harr web tools or the host's native web reader are unavailable or insufficient. It supports web pages, PDFs, RSS/Atom feeds, and YouTube transcripts. ([#111](https://github.com/smollgreymouse/harr/pull/111))
