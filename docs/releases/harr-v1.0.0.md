# Harr 1.0.0

First stable release.

- **harr-scheduler** (formerly codex-scheduler): multi-agent scheduling — per-agent task pages with model/reasoning catalogs, tray menu, and a ZCode agent driven through the public CLI only (`--prompt/--resume/--mode/--cwd/--json`; the internal app-server protocol stays out of contract).
- **Asa on ZCode**: `harr agents asa configure` renders the managed ZCode agent definition (`~/.zcode/agents/asa-architect.md`) together with the saved workflow — per-host `zcode_model`, effort→thoughtLevel mapping, fail-closed marker takeover; Codex-side Asa defaults to GPT-6.2 Sol.
- **Workspace**: owner commands dispatched on Linux; CodeGraph initialization guidance for new Workspace roots.
