# Harr 1.0.6

Asa quick model switch for ZCode:

- New `harr agents asa models` lists ZCode models discovered from local provider/model metadata, recent session rollouts, the active chat model, and recent Asa models; secret values are never read or printed.
- New `harr agents asa model [--provider PROVIDER] [--effort EFFORT] MODEL_QUERY` quick-switches the ZCode Asa model: resolves shorthand queries such as `"deepseek 4 pro"` in the current chat provider (or via `--provider` / an explicit `provider/model` id), rerenders `asa.json`, `~/.zcode/agents/asa-architect.md`, `asa.dwf.ts`, and `asa.subagent_model`, and remembers recent Asa models for switching back.
- Ambiguous model queries fail closed with candidate lists. Native `asa-architect` model caching requires a ZCode session restart; the workflow fallback pin updates immediately.
- CLI routing/help updated for Linux, macOS, and Windows; `$harr`/`$asa` skill docs updated (#105).

Deploy: install from the deb/tar.gz below, then restart the ZCode session to refresh the cached native `asa-architect` definition. Switch Asa to the current chat provider's model with `harr agents asa model "deepseek 4 pro"`.
