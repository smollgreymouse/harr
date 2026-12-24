# Harr 1.4.2

- ZCode policy wording now matches the host runtime: ZCode's
  embedded-search branch withholds native Grep/Glob tools, so the
  generated ZCode `AGENTS.md` routes content search and path discovery
  through `ctx_shell` (`rg`/`grep`/`find`) while native Read and the
  native editor remain the file read/edit path. The ZCode Bash guard
  message, the mimir ZCode skill variant, README and the global policy
  example were updated to match; Codex and OpenCode renderings stay
  byte-identical.
- Bundled LeanCTX remains pinned to `harr-v3.11.0-unified.15`.
