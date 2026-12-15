# Harr 1.0.7

Memory skills and OpenCode Asa support:

- Added the Harr memory skills: `hug` for project-scoped knowledge (`ctx_knowledge`), `mun` for shared cross-agent memory (`ctx_memory`) plus session/summary/package layers (`ctx_session`, `ctx_summary`, `ctx_package`), and `handoff` for the former file-handoff workflow. Skill guidance uses lazy, layered references to keep context cost low.
- Added the Harr memory workflow to generated agent policy: project recall/remember, shared cross-agent memory boundaries, session/summary checkpoints, lazy skill/reference loading, and memory-is-not-evidence/no-secrets rules. LeanCTX memory capabilities are configured in Harr profiles and invoked through the allowed `ctx_call` route because strict-workspace mode keeps memory tools hidden from direct advertisement.
- Added OpenCode Asa support: the OpenCode skill variant (`SKILL.opencode.md`) uses the native `subagent` tool and child `sessionID` continuation; Harr renders `~/.config/opencode/agents/asa-architect.md` as a `mode: subagent` profile with its own `opencode_model` (`harr agents asa configure --opencode-model PROVIDER/MODEL[#VARIANT]`) and fenced permissions; OpenCode orchestration policy is generated when orchestration is enabled.
- Asa artifacts for OpenCode are managed across Linux, macOS, and Windows state snapshots, allow-paths, installation, status, and cleanup. Windows also installs `hug`/`mun`/`handoff` with the other managed skills.
- Updated CLI help, host adapters, state snapshots, smoke-checkpoint coverage, docs, and Linux/macOS/Windows tests.
