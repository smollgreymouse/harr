#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export HARR_TEST_ROOT="$ROOT"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

export HOME="${TMP}/home"
export XDG_CONFIG_HOME="${HOME}/.config"
export CODEX_HOME="${HOME}/.codex"
export HARR_CODEX_DISABLE_CLI=1
# Take over an ISOLATED home by default: an explicit HARR_ZCODE_HOME still opts
# into a real one, but a bare local run must never rewrite the user's ~/.zcode.
HARR_ZCODE_HOME="${HARR_ZCODE_HOME:-${TMP}/zcode-home}"
mkdir -p "${HARR_ZCODE_HOME}"
export HARR_ZCODE_HOME
mkdir -p "${TMP}/bin"
printf '#!/usr/bin/env bash\nexit 0\n' >"${TMP}/bin/systemctl"
chmod 0755 "${TMP}/bin/systemctl"
export PATH="${TMP}/bin:${PATH}"
mkdir -p "$CODEX_HOME" "$XDG_CONFIG_HOME/opencode/commands" "$XDG_CONFIG_HOME/opencode/skills/external"
mkdir -p "$HARR_ZCODE_HOME/cli" "$HARR_ZCODE_HOME/skills/external" "$HARR_ZCODE_HOME/agents"
cat >"${HARR_ZCODE_HOME}/AGENTS.md" <<'EOF'
OLD ZCODE POLICY
EOF
cat >"${HARR_ZCODE_HOME}/cli/config.json" <<'EOF'
{
  "plugins": {"external-plugin": true},
  "mcp": {
    "servers": {
      "lean-ctx": {"type": "stdio", "command": "lean-ctx", "args": ["mcp"]},
      "external-mcp": {"type": "stdio", "command": "external", "args": []}
    }
  }
}
EOF

cat >"${CODEX_HOME}/AGENTS.md" <<'EOF'
OLD CODEX POLICY
EOF
cat >"${CODEX_HOME}/config.toml" <<'EOF'
model = "keep-model"

[mcp_servers.external-mcp]
url = "https://example.invalid/codex-mcp"
enabled = true

[mcp_servers.lean-ctx]
command = "old-lean-ctx"
enabled = false
EOF
cat >>"${CODEX_HOME}/config.toml" <<EOF

[mcp_servers.harr-gigacode-app]
command = "/old/python"
args = ["${HOME}/.local/libexec/harr/common/mcp/gigacode_app/server.py"]
enabled = true

[mcp_servers.harr-gigacode-app.env]
LEGACY_FIXTURE = "retired"

[mcp_servers.harr-gigacode-app.tools.show_gigacode_live]
approval_mode = "auto"
EOF
cat >"${XDG_CONFIG_HOME}/opencode/AGENTS.md" <<'EOF'
OLD OPENCODE POLICY
EOF
cat >"${XDG_CONFIG_HOME}/opencode/opencode.jsonc" <<'EOF'
{
  "$schema": "https://opencode.ai/config.json",
  "plugin": ["external-plugin", "opencode-mcp-triage"],
  "provider": {"external-provider": {"api": "keep"}},
  "tools": {"bash": false, "read": false, "external_tool": true},
  "permission": {"task": "allow", "bash": "deny", "external_perm": "allow"},
  "default_agent": "flow",
  "subagent_depth": 2,
  "agent": {
    "flow": {"description": "old workflow"},
    "wf-design": {"description": "old workflow"},
    "custom-agent": {"description": "keep"}
  },
  "mcp": {
    "codegraph": {"type": "local", "command": ["codegraph", "serve", "--mcp"], "enabled": true},
    "gitlab": {"type": "remote", "url": "http://127.0.0.1:9999/mcp"},
    "lean-ctx": {"type": "local", "command": ["old-lean-ctx"], "enabled": true},
    "external-mcp": {"type": "remote", "url": "https://example.invalid/mcp"}
  }
}
EOF
printf 'old quick command\n' >"${XDG_CONFIG_HOME}/opencode/commands/quick.md"
printf 'external command\n' >"${XDG_CONFIG_HOME}/opencode/commands/custom.md"
printf '# external skill\n' >"${XDG_CONFIG_HOME}/opencode/skills/external/SKILL.md"
mkdir -p "${XDG_CONFIG_HOME}/lean-ctx"
printf 'OLD LEANCTX CONFIG\n' >"${XDG_CONFIG_HOME}/lean-ctx/config.toml"

cp "${CODEX_HOME}/AGENTS.md" "${TMP}/codex-agents.before"
cp "${CODEX_HOME}/config.toml" "${TMP}/codex-config.before"
cp "${XDG_CONFIG_HOME}/opencode/AGENTS.md" "${TMP}/opencode-agents.before"
cp "${XDG_CONFIG_HOME}/opencode/opencode.jsonc" "${TMP}/opencode-config.before"
cp "${XDG_CONFIG_HOME}/lean-ctx/config.toml" "${TMP}/leanctx.before"
cp "${XDG_CONFIG_HOME}/opencode/commands/quick.md" "${TMP}/quick.before"
cp "${HARR_ZCODE_HOME}/AGENTS.md" "${TMP}/zcode-agents.before"
cp "${HARR_ZCODE_HOME}/cli/config.json" "${TMP}/zcode-config.before"

bash "${ROOT}/linux/files/state/harr-state" snapshot

"${ROOT}/linux/harr" agents apply all
"${ROOT}/linux/harr" hosts apply

"${ROOT}/linux/harr" agents harness status >"${TMP}/harness.default"
grep -q 'Agent harness: enabled' "${TMP}/harness.default"

# Orchestration is opt-in: default/off installs neither Asa artifacts nor routing.
"${ROOT}/linux/harr" agents orchestration status >"${TMP}/orchestration.default"
grep -q 'Orchestration: disabled' "${TMP}/orchestration.default"
grep -q 'Asa model: gpt-6.2-sol' "${TMP}/orchestration.default"
grep -q 'Asa effort: xhigh' "${TMP}/orchestration.default"
[[ ! -e "${CODEX_HOME}/skills/asa" ]]
[[ ! -e "${XDG_CONFIG_HOME}/opencode/skills/asa" ]]
[[ ! -e "${XDG_CONFIG_HOME}/opencode/agents/asa-architect.md" ]]
[[ ! -e "${CODEX_HOME}/agents/asa-architect.toml" ]]
! grep -Fq "${CODEX_HOME}/skills/asa" "${XDG_CONFIG_HOME}/lean-ctx/config.toml"
! grep -Fq '$asa' "${CODEX_HOME}/AGENTS.md"
! grep -q 'Spawn native workers only for genuinely independent parallel scopes' "${CODEX_HOME}/AGENTS.md"
[[ ! -e "${HARR_ZCODE_HOME}/skills/asa" ]]
[[ ! -e "${HARR_ZCODE_HOME}/workflows/asa.dwf.ts" ]]
! grep -Fq '$asa' "${HARR_ZCODE_HOME}/AGENTS.md"
! grep -q 'ZCode orchestration economy' "${HARR_ZCODE_HOME}/AGENTS.md"

# Configure while disabled must not activate anything.
"${ROOT}/linux/harr" agents asa configure --model gpt-6-luna --effort high
[[ ! -e "${CODEX_HOME}/skills/asa" ]]
[[ ! -e "${CODEX_HOME}/agents/asa-architect.toml" ]]

# Asa ZCode model discovery and quick-switch are wired through the CLI.
"${ROOT}/linux/harr" agents asa models >"${TMP}/asa.models"
grep -q 'Asa ZCode model: account:zai-start-plan/GLM-5.3-Flash' "${TMP}/asa.models"
"${ROOT}/linux/harr" agents asa model account:zai-start-plan/GLM-5.3-Flash >"${TMP}/asa.model"
grep -q 'Asa ZCode model unchanged: account:zai-start-plan/GLM-5.3-Flash' "${TMP}/asa.model"

# Explicit enable installs the orchestration surface for every host.
"${ROOT}/linux/harr" agents orchestration enable
[[ -f "${CODEX_HOME}/skills/asa/SKILL.md" ]]
[[ -f "${XDG_CONFIG_HOME}/opencode/skills/asa/SKILL.md" ]]
[[ -f "${XDG_CONFIG_HOME}/opencode/agents/asa-architect.md" ]]
[[ -f "${CODEX_HOME}/agents/asa-architect.toml" ]]
grep -Fq "${CODEX_HOME}/skills/asa" "${XDG_CONFIG_HOME}/lean-ctx/config.toml"
grep -q 'keep sequential implementation in the root regardless of task size' "${CODEX_HOME}/AGENTS.md"
grep -q 'Spawn native workers only for genuinely independent parallel scopes' "${CODEX_HOME}/AGENTS.md"
grep -Fq 'For an unresolved material architecture decision' "${CODEX_HOME}/AGENTS.md"
grep -Fq '$asa' "${CODEX_HOME}/AGENTS.md"
grep -q 'root is the sole agent router' "${CODEX_HOME}/AGENTS.md"
grep -q 'Workers never spawn/fork agents or invoke Asa themselves' "${CODEX_HOME}/AGENTS.md"
grep -q 'must not reread or re-analyze the delegated scope' "${CODEX_HOME}/AGENTS.md"
grep -q 'back to the SAME worker' "${CODEX_HOME}/AGENTS.md"
grep -Fq 'OpenCode orchestration economy' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
grep -Fq '$asa' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
grep -Fq 'spawn ONCE per root conversation' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
grep -Fq 'mode: subagent' "${XDG_CONFIG_HOME}/opencode/agents/asa-architect.md"
grep -Fq 'model: "openai/gpt-6.2-sol"' "${XDG_CONFIG_HOME}/opencode/agents/asa-architect.md"
python3 - <<'PY_ASA'
import os, tomllib
from pathlib import Path
role = Path(os.environ['CODEX_HOME']) / 'agents/asa-architect.toml'
parsed = tomllib.loads(role.read_text())
assert parsed['model'] == 'gpt-6-luna'
assert parsed['model_reasoning_effort'] == 'high'
assert parsed['skills']['include_instructions'] is False
PY_ASA
[[ -f "${HARR_ZCODE_HOME}/skills/asa/SKILL.md" ]]
grep -Fq 'of type `asa-architect`' "${HARR_ZCODE_HOME}/skills/asa/SKILL.md"
grep -Fq 'SendMessage' "${HARR_ZCODE_HOME}/skills/asa/SKILL.md"
grep -Fq 'Architect tool discipline' "${HARR_ZCODE_HOME}/skills/asa/SKILL.md"
grep -Fq 'mode=architecture-decision' "${HARR_ZCODE_HOME}/skills/asa/SKILL.md"
grep -Fq 'send `/workflow`' "${HARR_ZCODE_HOME}/skills/asa/SKILL.md"
[[ -f "${HARR_ZCODE_HOME}/workflows/asa.dwf.ts" ]]
grep -Fq 'compact verified evidence packet' "${HARR_ZCODE_HOME}/workflows/asa.dwf.ts"
grep -Fq 'Forbidden: session reading of any kind' "${HARR_ZCODE_HOME}/workflows/asa.dwf.ts"
grep -Fq 'dedicated architect context' "${HARR_ZCODE_HOME}/workflows/asa.dwf.ts"
! grep -Fq 'ReadSession' "${HARR_ZCODE_HOME}/workflows/asa.dwf.ts"
grep -q 'ZCode orchestration economy: keep sequential implementation in the root chat' "${HARR_ZCODE_HOME}/AGENTS.md"
grep -q 'Subagents never spawn/fork agents or invoke Asa themselves' "${HARR_ZCODE_HOME}/AGENTS.md"
grep -Fq '$asa' "${HARR_ZCODE_HOME}/AGENTS.md"

# The agent-harness switch must not alter the LeanCTX MCP surface or downstream gateway.
python3 - <<'PY_LEANCTX_SURFACE' >"${TMP}/leanctx-surface.before"
import json, os, tomllib
from pathlib import Path
lean = tomllib.loads((Path(os.environ['XDG_CONFIG_HOME']) / 'lean-ctx/config.toml').read_text())
assert 'ctx_tools' in lean['tools_enabled']
assert 'ctx_read' in lean['tools_enabled']  # Codex retains the common MCP surface
assert 'ctx_call' in lean['tools_enabled']
for tool in ['ctx_knowledge', 'ctx_memory', 'ctx_session', 'ctx_summary', 'ctx_package']:
    assert tool not in lean['tools_enabled'], tool
assert lean['profiles']['harr-zcode']['tools_enabled'] == ['ctx_shell', 'ctx_tools', 'ctx_call']
assert lean['profiles']['harr-opencode']['tools_enabled'] == ['ctx_shell', 'ctx_tools', 'ctx_call']
print(json.dumps({'tools_enabled': lean['tools_enabled'], 'gateway': lean['gateway']}, sort_keys=True))
PY_LEANCTX_SURFACE

# Top-level harness disable is orthogonal to orchestration: it removes Harr-owned
# routing policy/general skills/direct frontdoors, while Asa remains live on its own flag.
"${ROOT}/linux/harr" agents harness disable
"${ROOT}/linux/harr" agents harness status >"${TMP}/harness.disabled"
grep -q 'Agent harness: disabled' "${TMP}/harness.disabled"
"${ROOT}/linux/harr" agents orchestration status >"${TMP}/orchestration.still-enabled"
grep -q 'Orchestration: enabled' "${TMP}/orchestration.still-enabled"
grep -q 'OLD CODEX POLICY' "${CODEX_HOME}/AGENTS.md"
grep -q 'OLD OPENCODE POLICY' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
grep -q 'OLD ZCODE POLICY' "${HARR_ZCODE_HOME}/AGENTS.md"
[[ ! -e "${CODEX_HOME}/skills/harr" ]]
[[ ! -e "${HARR_ZCODE_HOME}/skills/harr" ]]
[[ ! -e "${HARR_ZCODE_HOME}/skills/lean-ctx" ]]
[[ ! -e "${HARR_ZCODE_HOME}/skills/harr-workspace" ]]
[[ -f "${HARR_ZCODE_HOME}/skills/asa/SKILL.md" ]]
[[ ! -e "${CODEX_HOME}/skills/lean-ctx" ]]
[[ ! -e "${CODEX_HOME}/skills/harr-workspace" ]]
[[ -f "${CODEX_HOME}/skills/asa/SKILL.md" ]]
[[ ! -e "${CODEX_HOME}/skills/ein" ]]
[[ -f "${CODEX_HOME}/agents/asa-architect.toml" ]]
[[ -f "${HARR_ZCODE_HOME}/workflows/asa.dwf.ts" ]]
[[ ! -e "${XDG_CONFIG_HOME}/opencode/skills/harr" ]]
[[ ! -e "${XDG_CONFIG_HOME}/opencode/skills/lean-ctx" ]]
[[ ! -e "${XDG_CONFIG_HOME}/opencode/skills/harr-workspace" ]]
[[ ! -e "${XDG_CONFIG_HOME}/opencode/skills/ein" ]]
[[ -f "${XDG_CONFIG_HOME}/opencode/skills/asa/SKILL.md" ]]
[[ -f "${XDG_CONFIG_HOME}/opencode/agents/asa-architect.md" ]]
python3 - <<'PY_HARNESS_ASA_PATH'
import os, tomllib
from pathlib import Path
lean = tomllib.loads((Path(os.environ['XDG_CONFIG_HOME']) / 'lean-ctx/config.toml').read_text())
assert lean['allow_paths'] == [
    str(Path(os.environ['CODEX_HOME']) / 'skills/asa'),
    str(Path(os.environ['XDG_CONFIG_HOME']) / 'opencode/skills/asa'),
    str(Path(os.environ['HARR_ZCODE_HOME']) / 'skills/asa'),
]
PY_HARNESS_ASA_PATH
! grep -Fq '[mcp_servers.harr-workspace]' "${CODEX_HOME}/config.toml"
! grep -Fq '[mcp_servers.harr-workspace-app]' "${CODEX_HOME}/config.toml"
! grep -Fq '"harr-workspace"' "${XDG_CONFIG_HOME}/opencode/opencode.jsonc"
grep -Fq '[mcp_servers.lean-ctx]' "${CODEX_HOME}/config.toml"
grep -Fq '"lean-ctx"' "${XDG_CONFIG_HOME}/opencode/opencode.jsonc"
python3 - <<'PY_LEANCTX_SURFACE' >"${TMP}/leanctx-surface.after"
import json, os, tomllib
from pathlib import Path
lean = tomllib.loads((Path(os.environ['XDG_CONFIG_HOME']) / 'lean-ctx/config.toml').read_text())
assert 'ctx_tools' in lean['tools_enabled']
assert 'ctx_read' in lean['tools_enabled']  # Codex retains the common MCP surface
assert 'ctx_call' in lean['tools_enabled']
for tool in ['ctx_knowledge', 'ctx_memory', 'ctx_session', 'ctx_summary', 'ctx_package']:
    assert tool not in lean['tools_enabled'], tool
assert lean['profiles']['harr-zcode']['tools_enabled'] == ['ctx_shell', 'ctx_tools', 'ctx_call']
assert lean['profiles']['harr-opencode']['tools_enabled'] == ['ctx_shell', 'ctx_tools', 'ctx_call']
print(json.dumps({'tools_enabled': lean['tools_enabled'], 'gateway': lean['gateway']}, sort_keys=True))
PY_LEANCTX_SURFACE
cmp "${TMP}/leanctx-surface.before" "${TMP}/leanctx-surface.after"

# Asa itself remains fully operable while the Harr harness is off.
"${ROOT}/linux/harr" agents orchestration disable
[[ ! -e "${CODEX_HOME}/skills/asa" ]]
[[ ! -e "${XDG_CONFIG_HOME}/opencode/skills/asa" ]]
[[ ! -e "${XDG_CONFIG_HOME}/opencode/agents/asa-architect.md" ]]
[[ ! -e "${CODEX_HOME}/agents/asa-architect.toml" ]]
[[ ! -e "${HARR_ZCODE_HOME}/skills/asa" ]]
[[ ! -e "${HARR_ZCODE_HOME}/workflows/asa.dwf.ts" ]]
grep -q 'OLD CODEX POLICY' "${CODEX_HOME}/AGENTS.md"
"${ROOT}/linux/harr" agents orchestration enable
[[ -f "${CODEX_HOME}/skills/asa/SKILL.md" ]]
[[ -f "${XDG_CONFIG_HOME}/opencode/skills/asa/SKILL.md" ]]
[[ -f "${XDG_CONFIG_HOME}/opencode/agents/asa-architect.md" ]]
[[ -f "${CODEX_HOME}/agents/asa-architect.toml" ]]
grep -q 'OLD CODEX POLICY' "${CODEX_HOME}/AGENTS.md"
grep -Fq "${CODEX_HOME}/skills/asa" "${XDG_CONFIG_HOME}/lean-ctx/config.toml"

# Once disabled, Harr no longer owns the agent surface: later apply/setup paths
# must not restore the old snapshot again or overwrite user changes.
printf 'DISABLED USER CODEX POLICY\n' >"${CODEX_HOME}/AGENTS.md"
printf 'DISABLED USER OPENCODE POLICY\n' >"${XDG_CONFIG_HOME}/opencode/AGENTS.md"
mkdir -p "${CODEX_HOME}/skills/harr"
printf '%s\n' '# user-owned skill while Harr harness is disabled' >"${CODEX_HOME}/skills/harr/SKILL.md"
"${ROOT}/linux/harr" agents apply all
"${ROOT}/linux/harr" hosts apply
"${ROOT}/linux/harr" leanctx apply
grep -q 'DISABLED USER CODEX POLICY' "${CODEX_HOME}/AGENTS.md"
grep -q 'DISABLED USER OPENCODE POLICY' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
grep -q 'user-owned skill while Harr harness is disabled' "${CODEX_HOME}/skills/harr/SKILL.md"
! grep -Fq '[mcp_servers.harr-workspace]' "${CODEX_HOME}/config.toml"

# A Harr refresh must also respect the persisted MCP-only mode.
"${ROOT}/linux/install.sh" --harr-only
grep -q 'DISABLED USER CODEX POLICY' "${CODEX_HOME}/AGENTS.md"
grep -q 'DISABLED USER OPENCODE POLICY' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
grep -q 'user-owned skill while Harr harness is disabled' "${CODEX_HOME}/skills/harr/SKILL.md"
! grep -Fq '[mcp_servers.harr-workspace]' "${CODEX_HOME}/config.toml"

# Re-enable restores the harness and reactivates Asa because orchestration remained enabled.
"${ROOT}/linux/harr" agents harness enable
"${ROOT}/linux/harr" agents orchestration status >"${TMP}/orchestration.after-harness-enable"
grep -q 'Orchestration: enabled' "${TMP}/orchestration.after-harness-enable"
! grep -q 'OLD CODEX POLICY' "${CODEX_HOME}/AGENTS.md"
[[ -f "${CODEX_HOME}/skills/harr/SKILL.md" ]]
[[ -f "${CODEX_HOME}/skills/lean-ctx/SKILL.md" ]]
[[ -f "${CODEX_HOME}/skills/harr-workspace/SKILL.md" ]]
[[ -f "${CODEX_HOME}/skills/asa/SKILL.md" ]]
[[ -f "${CODEX_HOME}/agents/asa-architect.toml" ]]
grep -Fq '[mcp_servers.harr-workspace]' "${CODEX_HOME}/config.toml"
grep -Fq '[mcp_servers.harr-workspace-app]' "${CODEX_HOME}/config.toml"
grep -Fq "${CODEX_HOME}/skills/asa" "${XDG_CONFIG_HOME}/lean-ctx/config.toml"

# Host-specific skill variants must not make other hosts look modified.
"${ROOT}/linux/harr" agents status >"${TMP}/agents.after-harness-enable"
awk '$1 == "codex" { found=1; if ($5 != "managed" || $7 != "managed") exit 1 } END { if (!found) exit 1 }' "${TMP}/agents.after-harness-enable"
awk '$1 == "opencode" { found=1; if ($7 != "managed") exit 1 } END { if (!found) exit 1 }' "${TMP}/agents.after-harness-enable"

# Explicit disable removes only the new orchestration feature and persists.
"${ROOT}/linux/harr" agents orchestration disable
[[ ! -e "${CODEX_HOME}/skills/asa" ]]
[[ ! -e "${XDG_CONFIG_HOME}/opencode/skills/asa" ]]
[[ ! -e "${XDG_CONFIG_HOME}/opencode/agents/asa-architect.md" ]]
[[ ! -e "${CODEX_HOME}/agents/asa-architect.toml" ]]
[[ ! -e "${HARR_ZCODE_HOME}/skills/asa" ]]
[[ ! -e "${HARR_ZCODE_HOME}/workflows/asa.dwf.ts" ]]
! grep -Fq '$asa' "${CODEX_HOME}/AGENTS.md"
! grep -q 'Spawn native workers only for genuinely independent parallel scopes' "${CODEX_HOME}/AGENTS.md"
"${ROOT}/linux/harr" agents apply all
[[ ! -e "${CODEX_HOME}/skills/asa" ]]
[[ ! -e "${CODEX_HOME}/agents/asa-architect.toml" ]]

! grep -q 'OLD CODEX POLICY' "${CODEX_HOME}/AGENTS.md"
! grep -q 'OLD OPENCODE POLICY' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
grep -q 'codegraph::codegraph_explore' "${CODEX_HOME}/AGENTS.md"
grep -q 'For literal/content lookup.*prefer `ctx_search`' "${CODEX_HOME}/AGENTS.md"
grep -q 'Do not use shell tools merely to emulate search/read' "${CODEX_HOME}/AGENTS.md"
grep -q 'Native shell is not a search/read fallback' "${CODEX_HOME}/AGENTS.md"
# Codex memory must bypass repository-only LeanCTX routing without widening PathJail.
grep -Fq 'Codex memory exception (only for $CODEX_HOME/memories/ or ~/.codex/memories/)' "${CODEX_HOME}/AGENTS.md"
grep -Fq 'A memory quick pass is not repository investigation: do not use CodeGraph-first' "${CODEX_HOME}/AGENTS.md"
grep -Fq 'memory_summary.md is already supplied there and must not be reopened' "${CODEX_HOME}/AGENTS.md"
grep -Fq 'host-native exec_command for a bounded literal or keyword search with rg -n -m 20' "${CODEX_HOME}/AGENTS.md"
grep -Fq 'read only the identified line range with sed -n START,ENDp' "${CODEX_HOME}/AGENTS.md"
grep -Fq 'Never use python -c, python3 -c, Path.read_text' "${CODEX_HOME}/AGENTS.md"
grep -Fq 'This exception applies to Codex memory only' "${CODEX_HOME}/AGENTS.md"
! grep -Fq 'Codex memory exception' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
grep -q 'Keep investigation output bounded' "${CODEX_HOME}/AGENTS.md"
grep -q '`ctx_tools`' "${CODEX_HOME}/AGENTS.md"
grep -q '`lean-ctx_ctx_tools`' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
grep -q 'OpenCode native-first routing' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
! grep -Fq 'Never call lean-ctx_ctx_read' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
grep -Fq 'ctx_call for archived shell recovery' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
grep -Fq 'known non-editing memory capabilities' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
grep -q "Investigation reads/searches/globs use native host tools" "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
grep -q 'Shell work goes through lean-ctx_ctx_shell' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
# Host-specific advertised tools and policy must agree: no nonexistent tool bans.
python3 - <<'PY_MCP_HOSTS'
import json, os, tomllib
from pathlib import Path
home = Path(os.environ['HOME'])
zcode = json.loads((Path(os.environ['HARR_ZCODE_HOME']) / 'cli/config.json').read_text())
opencode = json.loads((Path(os.environ['XDG_CONFIG_HOME']) / 'opencode/opencode.jsonc').read_text())
zentry = zcode['mcp']['servers']['lean-ctx']
oentry = opencode['mcp']['lean-ctx']
assert zentry['args'][-2] == 'zcode'
assert oentry['command'][-2] == 'opencode'
assert zentry['args'][-1] == oentry['command'][-1] == str(home / '.local/bin/lean-ctx')
cfg = tomllib.loads((Path(os.environ['XDG_CONFIG_HOME']) / 'lean-ctx/config.toml').read_text())
assert cfg['profiles']['harr-zcode']['tools_enabled'] == ['ctx_shell','ctx_tools','ctx_call']
assert cfg['profiles']['harr-opencode']['tools_enabled'] == ['ctx_shell','ctx_tools','ctx_call']
for p in [Path(os.environ['HARR_ZCODE_HOME']) / 'AGENTS.md', Path(os.environ['XDG_CONFIG_HOME']) / 'opencode/AGENTS.md']:
    text = p.read_text()
    assert 'ctx_call for archived shell recovery' in text
    assert 'Never call' not in '\n'.join(line for line in text.splitlines() if 'ctx_read' in line or 'ctx_search' in line or 'ctx_glob' in line)
PY_MCP_HOSTS
! grep -q 'Investigation uses MCP; editing uses the native host editor' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
! grep -q 'Keep the 4096-token LeanCTX budget' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
grep -q 'harr-workspace::workspace_sync' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
! grep -Fq '$asa' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
grep -q 'Git repository local state/history/branches/configuration/commits' "${CODEX_HOME}/AGENTS.md"
grep -q 'harr git ...' "${CODEX_HOME}/AGENTS.md"
grep -q 'harr git -C /absolute/repository/path' "${CODEX_HOME}/AGENTS.md"
grep -q 'never bare network `git`' "${CODEX_HOME}/AGENTS.md"
grep -q 'host-git-service ready (ssh-agent: available)' "${CODEX_HOME}/AGENTS.md"
grep -q 'Responsibility boundary' "${CODEX_HOME}/AGENTS.md"
grep -q 'gitlab::get_merge_request' "${CODEX_HOME}/AGENTS.md"
! grep -q 'harr gitlab publish' "${CODEX_HOME}/AGENTS.md"
grep -q 'through `ctx_shell`' "${CODEX_HOME}/AGENTS.md"
grep -q 'Do not open the dashboard in a browser as the first action' "${CODEX_HOME}/AGENTS.md"
! grep -q 'git-mcp' "${CODEX_HOME}/AGENTS.md"

python3 - <<'PY'
import json, os, sys, tomllib
from pathlib import Path

home = Path(os.environ['HOME'])
lean = home / '.local' / 'bin' / 'lean-ctx'
workspace_server = Path.cwd() / 'common/mcp/workspace_control/server.py'
workspace_app_server = Path.cwd() / 'common/mcp/workspace_app/server.py'
trusted = ('ctx_read', 'ctx_search', 'ctx_glob', 'ctx_shell', 'ctx_tools')

codex_path = Path(os.environ['CODEX_HOME']) / 'config.toml'
codex = tomllib.loads(codex_path.read_text())
assert codex['model'] == 'keep-model'
assert codex['mcp_servers']['external-mcp'] == {
    'url': 'https://example.invalid/codex-mcp',
    'enabled': True,
}
leanctx = codex['mcp_servers']['lean-ctx']
assert leanctx['command'] == str(lean)
assert leanctx['enabled'] is True
assert leanctx['default_tools_approval_mode'] == 'auto'
assert leanctx['tool_timeout_sec'] == 1900
assert set(leanctx['tools']) == set(trusted)
for name in trusted:
    assert leanctx['tools'][name] == {'approval_mode': 'approve'}
assert 'ctx_call' not in leanctx['tools']
workspace = codex['mcp_servers']['harr-workspace']
assert workspace['command'] == sys.executable
assert workspace['args'] == [str(workspace_server)]
assert workspace['enabled'] is True
assert workspace['default_tools_approval_mode'] == 'auto'
assert workspace['startup_timeout_sec'] == 30
assert workspace['tool_timeout_sec'] == 60
assert workspace['tools'] == {
    'workspace_get': {'approval_mode': 'auto'},
    'workspace_sync': {'approval_mode': 'auto'},
}
workspace_app = codex['mcp_servers']['harr-workspace-app']
assert workspace_app['command'] == sys.executable
assert workspace_app['args'] == [str(workspace_app_server)]
assert workspace_app['enabled'] is True
assert workspace_app['default_tools_approval_mode'] == 'auto'
assert workspace_app['startup_timeout_sec'] == 60
assert workspace_app['tool_timeout_sec'] == 120
assert workspace_app['tools'] == {'show_harr_workspace': {'approval_mode': 'auto'}}

p = Path(os.environ['XDG_CONFIG_HOME']) / 'opencode' / 'opencode.jsonc'
cfg = json.loads(p.read_text())
assert cfg['provider']['external-provider']['api'] == 'keep'
assert 'external-plugin' in cfg['plugin']
assert 'opencode-mcp-triage' not in cfg['plugin']
assert 'flow' not in cfg.get('agent', {})
assert 'wf-design' not in cfg.get('agent', {})
assert cfg['agent']['custom-agent']['description'] == 'keep'
assert 'codegraph' not in cfg['mcp']
assert 'gitlab' not in cfg['mcp']
assert cfg['mcp']['external-mcp']['url'] == 'https://example.invalid/mcp'
assert cfg['mcp']['lean-ctx']['type'] == 'local'
assert cfg['mcp']['lean-ctx']['command'][0] == sys.executable
assert Path(cfg['mcp']['lean-ctx']['command'][1]).name == 'leanctx-mcp-host.py'
assert cfg['mcp']['lean-ctx']['command'][2:] == ['opencode', str(lean)]
assert cfg['mcp']['lean-ctx']['enabled'] is True and cfg['mcp']['lean-ctx']['timeout'] == 1900000
assert cfg['mcp']['harr-workspace'] == {
    'type': 'local', 'command': [sys.executable, str(workspace_server)], 'enabled': True, 'timeout': 60000,
}
assert cfg['tools']['external_tool'] is True
assert 'bash' not in cfg['tools'] and 'read' not in cfg['tools']
assert cfg['permission']['external_perm'] == 'allow'
assert 'task' not in cfg['permission'] and 'bash' not in cfg['permission']
assert 'default_agent' not in cfg
assert 'subagent_depth' not in cfg

zc = Path(os.environ['HARR_ZCODE_HOME'])
zcfg = json.loads((zc / 'cli/config.json').read_text())
assert zcfg['plugins'] == {'external-plugin': True}
assert zcfg['mcp']['servers']['external-mcp'] == {'type': 'stdio', 'command': 'external', 'args': []}
assert zcfg['mcp']['servers']['lean-ctx']['type'] == 'stdio'
assert zcfg['mcp']['servers']['lean-ctx']['command'] == sys.executable
assert Path(zcfg['mcp']['servers']['lean-ctx']['args'][0]).name == 'leanctx-mcp-host.py'
assert zcfg['mcp']['servers']['lean-ctx']['args'][1:] == ['zcode', str(lean)]
assert 'harr-workspace' not in zcfg['mcp']['servers']
PY

# ZCode policy: native Read/editor with ctx_shell search, minimal MCP surface, no direct workspace MCP.
grep -Fq 'Investigation reads use native Read and edits use the native editor.' "${HARR_ZCODE_HOME}/AGENTS.md"
grep -Fq "ZCode's embedded-search runtime withholds native Grep/Glob tools" "${HARR_ZCODE_HOME}/AGENTS.md"
! grep -q 'native Read/Grep/Glob' "${HARR_ZCODE_HOME}/AGENTS.md"
grep -Fq 'Use native Bash only for the Harr Workspace authority commands' "${HARR_ZCODE_HOME}/AGENTS.md"
grep -Fq 'Run all other shell and CLI commands through mcp__lean-ctx__ctx_shell.' "${HARR_ZCODE_HOME}/AGENTS.md"
grep -Fq 'If ctx_shell rejects a command, use a sanctioned form instead and stay on ctx_shell' "${HARR_ZCODE_HOME}/AGENTS.md"
grep -Fq 'report the blocker and use native Bash only under explicit user authorization for that work' "${HARR_ZCODE_HOME}/AGENTS.md"
grep -q 'FIRST investigation call MUST be `mcp__lean-ctx__ctx_tools`' "${HARR_ZCODE_HOME}/AGENTS.md"
grep -Fq 'harr workspace sync <new checkout absolute path>' "${HARR_ZCODE_HOME}/AGENTS.md"
grep -Fq 'ZCode has no direct `harr-workspace` MCP' "${HARR_ZCODE_HOME}/AGENTS.md"
grep -Fq 'ZCode native-first routing' "${HARR_ZCODE_HOME}/AGENTS.md"
grep -Fq 'and the long-running background job below; nothing else, including scripts, sed/grep/ls or git.' "${HARR_ZCODE_HOME}/AGENTS.md"
grep -Fq 'the harness re-invokes the chat exactly once when it exits' "${HARR_ZCODE_HOME}/AGENTS.md"
grep -Fq 'never arm bare sleep/wake timers' "${HARR_ZCODE_HOME}/AGENTS.md"
grep -Fq 'arm at most one pending background wake per wait' "${HARR_ZCODE_HOME}/AGENTS.md"
grep -Fq 'never arm bare sleep/wake timers' "${CODEX_HOME}/AGENTS.md"
grep -Fq 'arm at most one pending background wake per wait' "${CODEX_HOME}/AGENTS.md"
grep -Fq 'never arm bare sleep/wake timers' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
grep -Fq 'arm at most one pending background wake per wait' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
grep -Fq 'An interpreter with heredoc stdin is blocked permanently' "${HARR_ZCODE_HOME}/AGENTS.md"
grep -Fq 'save the script to a file and run it by absolute path through' "${HARR_ZCODE_HOME}/AGENTS.md"
grep -Fq 'An interpreter with heredoc stdin is blocked permanently' "${CODEX_HOME}/AGENTS.md"
grep -Fq 'save the script to a file and run it by absolute path through' "${CODEX_HOME}/AGENTS.md"
! grep -Fq 'Never call mcp__lean-ctx__ctx_read' "${HARR_ZCODE_HOME}/AGENTS.md"
! grep -q 'Investigation uses MCP; editing uses the native host editor' "${HARR_ZCODE_HOME}/AGENTS.md"
! grep -q 'Keep the 4096-token LeanCTX budget' "${HARR_ZCODE_HOME}/AGENTS.md"
grep -q 'Investigation uses MCP; editing uses the native host editor' "${CODEX_HOME}/AGENTS.md"
# ZCode bash guard (PreToolUse ^Bash$): allow-list = one plain `harr workspace ...` + long-job run_in_background (sleep wake timers denied); fail-open otherwise.
ZGUARD="${HARR_ZCODE_HOME}/harr/bash-guard.py"
ZGUARD_CFG="${HARR_ZCODE_HOME}/cli/config.json"
test -f "${ZGUARD}"
ZGUARD_HOOK="$(python3 -I -c 'import json, sys
c = json.load(open(sys.argv[1]))
e = [x for x in c["hooks"]["events"]["PreToolUse"] if x.get("matcher") == "^Bash$"]
assert len(e) == 1 and c["hooks"]["enabled"] is True
print(e[0]["hooks"][0]["command"])' "${ZGUARD_CFG}")"
zguard_rc() {  # $1 = tool_input JSON, $2 = hook command override (default: as rendered); prints the exit code
  local rc=0
  printf '{"tool_name":"Bash","tool_input":%s}' "$1" | sh -c "${2:-${ZGUARD_HOOK}}" >/dev/null 2>&1 || rc=$?
  echo "${rc}"
}
# deny: heredoc script, bare git, chained harr workspace
[ "$(zguard_rc '{"command":"python3 - <<EOF\nprint(1)\nEOF"}')" = 2 ]
[ "$(zguard_rc '{"command":"git pull -q"}')" = 2 ]
[ "$(zguard_rc '{"command":"harr workspace show && git pull"}')" = 2 ]
# allow: plain harr workspace, long background job; deny: bare background sleep/wake timer
[ "$(zguard_rc '{"command":"harr workspace show"}')" = 0 ]
[ "$(zguard_rc '{"command":"harr workspace sync /work/tree-a"}')" = 0 ]
[ "$(zguard_rc '{"command":"make test > /tmp/job.log 2>&1; echo rc=$? >> /tmp/job.log","run_in_background":true}')" = 0 ]
[ "$(zguard_rc '{"command":"while pgrep -f job >/dev/null; do sleep 30; done","run_in_background":true}')" = 0 ]
[ "$(zguard_rc '{"command":"sleep 300; echo done","run_in_background":true}')" = 2 ]
[ "$(zguard_rc '{"command":"sleep 20; grep -n fail /tmp/x.log","run_in_background":true}')" = 2 ]
# fail-open inside the script: unparsable or empty stdin, foreign tool
printf '%s' 'not json' | sh -c "${ZGUARD_HOOK}" >/dev/null 2>&1
printf '' | sh -c "${ZGUARD_HOOK}" >/dev/null 2>&1
printf '%s' '{"tool_name":"Read","tool_input":{"command":"git pull"}}' | sh -c "${ZGUARD_HOOK}" >/dev/null 2>&1
# fail-open at process level: the wrapper maps ONLY 77 to 2 (python3 exits 2 on a missing file)
printf 'raise RuntimeError("broken guard")\n' > "${HARR_ZCODE_HOME}/harr/broken-guard.py"
printf 'this is not python (((\n' > "${HARR_ZCODE_HOME}/harr/syntax-guard.py"
for BROKEN in broken-guard.py syntax-guard.py missing-guard.py; do
  [ "$(zguard_rc '{"command":"git pull -q"}' "$(printf '%s' "${ZGUARD_HOOK}" | sed "s#${ZGUARD}#${HARR_ZCODE_HOME}/harr/${BROKEN}#")")" = 0 ]
done
# merge semantics + idempotency, exercised directly against the helper:
# a foreign key and a foreign hook survive, our ^Bash$ entry stays exactly one.
python3 -I - "${ROOT}/common/hosts/zcode-config.py" <<'PYEOF'
import json, os, sys, tempfile, importlib.util
home = tempfile.mkdtemp(prefix='zguard-merge-')
os.makedirs(os.path.join(home, 'cli'), exist_ok=True)
cfg = os.path.join(home, 'cli', 'config.json')
base = {"sample": "keep", "mcp": {"servers": {"lean-ctx": {"type": "stdio", "command": "lean-ctx", "args": ["mcp"]}}},
        "hooks": {"enabled": False, "events": {"PreToolUse": [{"matcher": "Other", "hooks": [{"type": "command", "command": "sample-keep"}]}]}}}
open(cfg, 'w').write(json.dumps(base))
spec = importlib.util.spec_from_file_location('zc', sys.argv[1])
zc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(zc)
os.environ['HARR_ZCODE_HOME'] = home
zc.ZCODE_HOME = __import__('pathlib').Path(home)
zc.CONFIG = zc.ZCODE_HOME / 'cli' / 'config.json'
zc.install_bash_guard(zc.ZCODE_HOME)
got = json.load(open(cfg))
assert got["sample"] == "keep"
assert got["hooks"]["enabled"] is True
assert got["hooks"]["events"]["PreToolUse"][-1]["matcher"] == "^Bash$"
assert [x for x in got["hooks"]["events"]["PreToolUse"] if x.get("matcher") == "Other"][0]["hooks"][0]["command"] == "sample-keep"
assert len([x for x in got["hooks"]["events"]["PreToolUse"] if x.get("matcher") == "^Bash$"]) == 1
# second foreign entry + idempotent re-apply
got["hooks"]["events"]["PreToolUse"].append({"matcher": "Other", "hooks": [{"type": "command", "command": "sample-keep"}]})
open(cfg, 'w').write(json.dumps(got))
zc.install_bash_guard(zc.ZCODE_HOME)
again = json.load(open(cfg))
assert len([x for x in again["hooks"]["events"]["PreToolUse"] if x.get("matcher") == "Other"]) == 2
zc.install_bash_guard(zc.ZCODE_HOME)
before = open(cfg).read()
zc.install_bash_guard(zc.ZCODE_HOME)
assert open(cfg).read() == before
assert os.path.exists(os.path.join(home, 'cli', 'config.json.harr-bak'))
# uninstall removes only ours
zc.remove_bash_guard(again, zc.ZCODE_HOME)
assert len([x for x in again["hooks"]["events"]["PreToolUse"] if x.get("matcher") == "Other"]) == 2
print('guard-merge: OK')
PYEOF
# ZCode skills: harr/harr-workspace use their zcode variants; variant files never leak.
[[ -f "${HARR_ZCODE_HOME}/skills/harr/SKILL.md" ]]
[[ -f "${HARR_ZCODE_HOME}/skills/lean-ctx/SKILL.md" ]]
[[ -f "${HARR_ZCODE_HOME}/skills/harr-workspace/SKILL.md" ]]
grep -Fq 'Harr Workspace session sync (ZCode)' "${HARR_ZCODE_HOME}/skills/harr-workspace/SKILL.md"
grep -Fq 'this ZCode session' "${HARR_ZCODE_HOME}/skills/harr-workspace/SKILL.md"
grep -q 'harr workspace sync' "${HARR_ZCODE_HOME}/skills/harr-workspace/SKILL.md"
[[ ! -e "${HARR_ZCODE_HOME}/skills/harr/SKILL.zcode.md" ]]
[[ ! -e "${CODEX_HOME}/skills/harr/SKILL.zcode.md" ]]
[[ ! -e "${XDG_CONFIG_HOME}/opencode/skills/harr/SKILL.zcode.md" ]]
[[ ! -e "${HARR_ZCODE_HOME}/skills/harr-workspace/SKILL.zcode.md" ]]
[[ ! -e "${CODEX_HOME}/skills/asa/SKILL.zcode.md" ]]
grep -Fq 'harr agents apply [all|codex|opencode]' "${CODEX_HOME}/skills/harr/SKILL.md"
grep -Fq 'harr agents apply [all|codex|opencode|zcode]' "${HARR_ZCODE_HOME}/skills/harr/SKILL.md"
grep -Fq 'harr agents apply [all|codex|opencode]' "${XDG_CONFIG_HOME}/opencode/skills/harr/SKILL.md"

# The official Codex writer can replace the MCP table. Harr must restore the
# server default and every trusted standard LeanCTX tool override.
cat >"${TMP}/bin/codex" <<'EOF'
#!/usr/bin/env bash
sed -i '/^default_tools_approval_mode = /d' "${CODEX_HOME}/config.toml"
sed -i '/^tool_timeout_sec = /d' "${CODEX_HOME}/config.toml"
for tool in ctx_read ctx_search ctx_glob ctx_shell ctx_tools; do
  sed -i "/^\[mcp_servers\.lean-ctx\.tools\.${tool}\]$/,+1d" "${CODEX_HOME}/config.toml"
done
EOF
chmod 0755 "${TMP}/bin/codex"
HARR_CODEX_DISABLE_CLI=0 HARR_CODEX_CLI="${TMP}/bin/codex" \
  python3 "${ROOT}/common/hosts/codex-config.py" apply
grep -q '^default_tools_approval_mode = "auto"$' "${CODEX_HOME}/config.toml"
grep -q '^tool_timeout_sec = 1900$' "${CODEX_HOME}/config.toml"
for tool in ctx_read ctx_search ctx_glob ctx_shell ctx_tools; do
  grep -q "^\[mcp_servers\.lean-ctx\.tools\.${tool}\]$" "${CODEX_HOME}/config.toml"
done
[[ "$(grep -c '^approval_mode = "approve"$' "${CODEX_HOME}/config.toml")" -eq 5 ]]
! grep -q '^\[mcp_servers\.lean-ctx\.tools\.ctx_call\]$' "${CODEX_HOME}/config.toml"
grep -q '^\[mcp_servers\.harr-workspace\]$' "${CODEX_HOME}/config.toml"
grep -q '^\[mcp_servers\.harr-workspace\.tools\.workspace_get\]$' "${CODEX_HOME}/config.toml"
grep -q '^\[mcp_servers\.harr-workspace\.tools\.workspace_sync\]$' "${CODEX_HOME}/config.toml"
grep -Fq 'Immediately after a successful `git worktree add`' "${CODEX_HOME}/AGENTS.md"
grep -Fq 'harr-workspace::workspace_sync' "${CODEX_HOME}/AGENTS.md"
grep -Fq 'Newly created Git worktrees' "${CODEX_HOME}/skills/harr-workspace/SKILL.md"
grep -q '^\[mcp_servers\.harr-workspace-app\]$' "${CODEX_HOME}/config.toml"
grep -q '^\[mcp_servers\.harr-workspace-app\.tools\.show_harr_workspace\]$' "${CODEX_HOME}/config.toml"

[[ ! -e "${XDG_CONFIG_HOME}/opencode/commands/quick.md" ]]
[[ -f "${XDG_CONFIG_HOME}/opencode/commands/custom.md" ]]
[[ -f "${XDG_CONFIG_HOME}/opencode/skills/external/SKILL.md" ]]
[[ -f "${XDG_CONFIG_HOME}/opencode/skills/harr/SKILL.md" ]]
[[ -f "${XDG_CONFIG_HOME}/opencode/skills/harr-workspace/SKILL.md" ]]
[[ -f "${CODEX_HOME}/skills/harr-workspace/SKILL.md" ]]
grep -q 'harr workspace sync' "${XDG_CONFIG_HOME}/opencode/skills/harr-workspace/SKILL.md"
grep -q 'harr workspace sync' "${CODEX_HOME}/skills/harr-workspace/SKILL.md"
[[ -f "${XDG_CONFIG_HOME}/opencode/skills/harr/references/kibana.md" ]]
[[ -f "${XDG_CONFIG_HOME}/opencode/skills/lean-ctx/SKILL.md" ]]
[[ ! -e "${XDG_CONFIG_HOME}/opencode/skills/gigacode-executor" ]]
[[ ! -e "${CODEX_HOME}/skills/gigacode-executor" ]]
[[ ! -e "${XDG_CONFIG_HOME}/opencode/skills/einherjar-worker" ]]
[[ ! -e "${CODEX_HOME}/skills/einherjar-worker" ]]
[[ ! -e "${XDG_CONFIG_HOME}/opencode/skills/ein" ]]
[[ ! -e "${CODEX_HOME}/skills/ein" ]]
[[ ! -e "${XDG_CONFIG_HOME}/opencode/skills/asa" ]]
[[ ! -e "${CODEX_HOME}/skills/asa" ]]
[[ ! -e "${CODEX_HOME}/agents/asa-architect.toml" ]]
grep -q 'HARR_LEANCTX_BUILD="3.11.0-harr-unified.16"' "${ROOT}/linux/files/harr-cli/components.sh"
grep -q 'HARR_LEANCTX_REPO="smollgreymouse/lean-ctx"' "${ROOT}/linux/files/harr-cli/components.sh"
grep -q 'references/git.md' "${XDG_CONFIG_HOME}/opencode/skills/harr/SKILL.md"
[[ -f "${XDG_CONFIG_HOME}/opencode/skills/harr/references/git.md" ]]
grep -q 'harr git -C /absolute/repository/path' "${XDG_CONFIG_HOME}/opencode/skills/harr/references/git.md"
grep -q 'references/leanctx-graph.md' "${XDG_CONFIG_HOME}/opencode/skills/harr/SKILL.md"
[[ -f "${XDG_CONFIG_HOME}/opencode/skills/harr/references/leanctx-graph.md" ]]
grep -q 'ctx_callgraph' "${XDG_CONFIG_HOME}/opencode/skills/harr/references/leanctx-graph.md"
grep -q 'CodeGraph remains FIRST' "${XDG_CONFIG_HOME}/opencode/skills/harr/references/leanctx-graph.md"
grep -q 'references/leanctx-url-read.md' "${XDG_CONFIG_HOME}/opencode/skills/harr/SKILL.md"
[[ -f "${XDG_CONFIG_HOME}/opencode/skills/harr/references/leanctx-url-read.md" ]]
grep -q 'ctx_url_read' "${XDG_CONFIG_HOME}/opencode/skills/harr/references/leanctx-url-read.md"
grep -q 'Read-only LeanCTX graph fallbacks' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
grep -q 'Public URL/PDF/RSS/YouTube fallback' "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
grep -q 'do not attempt bare network Git first' "${XDG_CONFIG_HOME}/opencode/skills/lean-ctx/SKILL.md"

"${ROOT}/linux/harr" agents status
"${ROOT}/linux/harr" hosts status

# Create mock retired service units to verify cleanup.
mkdir -p "${XDG_CONFIG_HOME}/systemd/user"
for retired in harr-mcp@gitlab.service harr-mcp@grafana.service; do
  cat >"${XDG_CONFIG_HOME}/systemd/user/${retired}" <<'UNIT'
[Unit]
Description=retired
[Service]
ExecStart=/bin/true
[Install]
WantedBy=default.target
UNIT
done

"${ROOT}/linux/install.sh" --harr-only
[[ -f "${HOME}/.local/libexec/harr/install-manifest.json" ]]
python3 - <<'PY_MANIFEST'
import json, os
from pathlib import Path
manifest = json.loads((Path(os.environ["HOME"]) / ".local/libexec/harr/install-manifest.json").read_text())
assert manifest["schema"] == 1
assert manifest["install_type"] == "source"
assert manifest["harr_version"] != "unknown"
assert manifest["managed_files"]["leanctx_wrapper_source"]["sha256"]
PY_MANIFEST
grep -q '^call_timeout_secs = 1800$' "${XDG_CONFIG_HOME}/lean-ctx/config.toml"
python3 - <<'PY'
import os, tomllib
from pathlib import Path
config = Path(os.environ['XDG_CONFIG_HOME'])
codex = Path(os.environ['CODEX_HOME'])
lean = tomllib.loads((config / 'lean-ctx/config.toml').read_text())
assert lean['allow_paths'] == [
    str(codex / 'skills/harr'),
    str(codex / 'skills/harr-workspace'),
    str(codex / 'skills/lean-ctx'),
    str(codex / 'skills/ein'),
    str(config / 'opencode/skills/harr'),
    str(config / 'opencode/skills/harr-workspace'),
    str(config / 'opencode/skills/lean-ctx'),
    str(config / 'opencode/skills/ein'),
    str(Path(os.environ['HARR_ZCODE_HOME']) / 'skills/harr'),
    str(Path(os.environ['HARR_ZCODE_HOME']) / 'skills/harr-workspace'),
    str(Path(os.environ['HARR_ZCODE_HOME']) / 'skills/lean-ctx'),
    str(Path(os.environ['HARR_ZCODE_HOME']) / 'skills/ein'),
]
PY
[[ -x "${HOME}/.local/libexec/harr/common/git_host/git_host.py" ]]
[[ -f "${XDG_CONFIG_HOME}/systemd/user/harr-git-host.service" ]]
[[ -s "${XDG_CONFIG_HOME}/harr/secrets/git-host-capability" ]]
[[ "$(stat -c '%a' "${XDG_CONFIG_HOME}/harr/secrets/git-host-capability")" == 600 ]]
# Retired units must be removed.
for retired in harr-mcp@gitlab.service harr-mcp@grafana.service; do
  if [[ -f "${XDG_CONFIG_HOME}/systemd/user/${retired}" ]]; then
    printf 'FAIL: retired unit left behind: %s\n' "${retired}" >&2
    exit 1
  fi
done
grep -q 'through `ctx_shell`' "${CODEX_HOME}/AGENTS.md"
grep -q 'Do not open the dashboard in a browser as the first action' "${CODEX_HOME}/AGENTS.md"
! grep -q 'git-mcp' "${CODEX_HOME}/AGENTS.md"
grep -q '^default_tools_approval_mode = "auto"$' "${CODEX_HOME}/config.toml"
grep -q '^tool_timeout_sec = 1900$' "${CODEX_HOME}/config.toml"
for tool in ctx_read ctx_search ctx_glob ctx_shell ctx_tools; do
  grep -q "^\[mcp_servers\.lean-ctx\.tools\.${tool}\]$" "${CODEX_HOME}/config.toml"
done
[[ "$(grep -c '^approval_mode = "approve"$' "${CODEX_HOME}/config.toml")" -eq 5 ]]
! grep -q '^\[mcp_servers\.lean-ctx\.tools\.ctx_call\]$' "${CODEX_HOME}/config.toml"

# A fresh setup exposes no execution instance and installs no legacy app.
RUNTIME_COMMON="${HOME}/.local/libexec/harr/common"
[[ ! -e "${RUNTIME_COMMON}/mcp/gigacode_app" ]]
cmp -s "${ROOT}/harr.png" "${RUNTIME_COMMON}/mcp/assets/harr.png"
! grep -q '^\[mcp_servers\.harr-gigacode-app\]$' "${CODEX_HOME}/config.toml"
! grep -q '^\[mcp_servers\.harr-ein-ui\]$' "${CODEX_HOME}/config.toml"
python3 - <<'PY'
import json, os
from pathlib import Path
config = Path(os.environ['XDG_CONFIG_HOME']) / 'harr'
catalog = json.loads((Path(os.environ['HARR_TEST_ROOT']) / 'common/mcp/registry.json').read_text())
assert not {'gigacode', 'einherjar'} & {item['name'] for item in catalog['servers']}
saved = config / 'einherjar/instances.json'
assert not saved.exists() or json.loads(saved.read_text())['instances'] == []
PY

# Two explicitly named instances may use the same backend and get separate public names.
"${ROOT}/linux/harr" ein add --id giga-review --adapter gigacode
"${ROOT}/linux/harr" ein add --id giga-builder --adapter gigacode
"${ROOT}/linux/harr" ein apply
python3 - <<'PY'
import json, os, tomllib
from pathlib import Path
config = Path(os.environ['XDG_CONFIG_HOME']) / 'harr'
instances = json.loads((config / 'einherjar/instances.json').read_text())['instances']
assert [(item['id'], item['adapter']) for item in instances] == [
    ('giga-review', 'gigacode'), ('giga-builder', 'gigacode')]
effective = json.loads((config / 'mcp-registry.json').read_text())['servers']
by_name = {item['name']: item for item in effective}
assert by_name['giga-review']['ein_instance'] == 'giga-review'
assert by_name['giga-builder']['ein_instance'] == 'giga-builder'
assert not {'gigacode', 'einherjar'} & set(by_name)
lean = tomllib.loads((Path(os.environ['XDG_CONFIG_HOME']) / 'lean-ctx/config.toml').read_text())
gateway_names = {server['name'] for server in lean['gateway']['servers']}
assert {'giga-review', 'giga-builder'} <= gateway_names
assert 'gigacode' not in gateway_names and 'einherjar' not in gateway_names
codex = tomllib.loads((Path(os.environ['CODEX_HOME']) / 'config.toml').read_text())
assert set(codex['mcp_servers']) >= {'harr-ein-ui', 'giga-review', 'giga-builder'}
assert 'harr-gigacode-app' not in codex['mcp_servers']
assert not (Path(os.environ['CODEX_HOME']) / 'skills/gigacode-executor').exists()
assert (Path(os.environ['CODEX_HOME']) / 'skills/ein/SKILL.md').is_file()
assert (Path(os.environ['XDG_CONFIG_HOME']) / 'opencode/skills/ein/SKILL.md').is_file()
assert (Path(os.environ['HARR_ZCODE_HOME']) / 'skills/ein/SKILL.md').is_file()
assert not (Path(os.environ['CODEX_HOME']) / 'skills/einherjar-worker').exists()
assert not (Path(os.environ['HARR_ZCODE_HOME']) / 'skills/einherjar-worker').exists()
PY

# MCP-only harness mode keeps named Ein behind LeanCTX but removes every direct/skill surface.
"${ROOT}/linux/harr" agents harness disable
"${ROOT}/linux/harr" ein apply
python3 - <<'PY'
import os, tomllib
from pathlib import Path
lean = tomllib.loads((Path(os.environ['XDG_CONFIG_HOME']) / 'lean-ctx/config.toml').read_text())
gateway_names = {server['name'] for server in lean['gateway']['servers']}
assert {'giga-review', 'giga-builder'} <= gateway_names
codex = tomllib.loads((Path(os.environ['CODEX_HOME']) / 'config.toml').read_text())
assert not {'harr-ein-ui', 'giga-review', 'giga-builder', 'harr-workspace', 'harr-workspace-app'} & set(codex['mcp_servers'])
assert not (Path(os.environ['CODEX_HOME']) / 'skills/ein').exists()
assert not (Path(os.environ['XDG_CONFIG_HOME']) / 'opencode/skills/ein').exists()
assert not (Path(os.environ['HARR_ZCODE_HOME']) / 'skills/ein').exists()
assert not (Path(os.environ['HARR_ZCODE_HOME']) / 'skills/asa').exists()
PY
"${ROOT}/linux/harr" agents harness enable
python3 - <<'PY'
import os, tomllib
from pathlib import Path
codex = tomllib.loads((Path(os.environ['CODEX_HOME']) / 'config.toml').read_text())
assert {'harr-ein-ui', 'giga-review', 'giga-builder', 'harr-workspace', 'harr-workspace-app'} <= set(codex['mcp_servers'])
assert (Path(os.environ['CODEX_HOME']) / 'skills/ein/SKILL.md').is_file()
assert (Path(os.environ['HARR_ZCODE_HOME']) / 'skills/ein/SKILL.md').is_file()
PY

# A subsequent Harr refresh must preserve configured instance IDs.
"${ROOT}/linux/install.sh" --harr-only
python3 - <<'PY'
import json, os
from pathlib import Path
config_root = Path(os.environ['XDG_CONFIG_HOME']) / 'harr'
config = config_root / 'einherjar/instances.json'
assert [item['id'] for item in json.loads(config.read_text())['instances']] == ['giga-review', 'giga-builder']
asa = json.loads((config_root / 'asa.json').read_text())
assert asa == {
    'enabled': False,
    'model': 'gpt-6-luna',
    'effort': 'high',
    'zcode_model': 'account:zai-start-plan/GLM-5.3-Flash',
    'opencode_model': 'openai/gpt-6.2-sol',
}
PY

mkdir -p "${HOME}/.local/libexec/harr/state"
install -m 0755 "${ROOT}/linux/files/state/harr-state" "${HOME}/.local/libexec/harr/state/harr-state"

"${ROOT}/linux/harr" uninstall

cmp -s "${TMP}/codex-agents.before" "${CODEX_HOME}/AGENTS.md"
cmp -s "${TMP}/codex-config.before" "${CODEX_HOME}/config.toml"
cmp -s "${TMP}/opencode-agents.before" "${XDG_CONFIG_HOME}/opencode/AGENTS.md"
cmp -s "${TMP}/opencode-config.before" "${XDG_CONFIG_HOME}/opencode/opencode.jsonc"
cmp -s "${TMP}/leanctx.before" "${XDG_CONFIG_HOME}/lean-ctx/config.toml"
cmp -s "${TMP}/zcode-agents.before" "${HARR_ZCODE_HOME}/AGENTS.md"
cmp -s "${TMP}/zcode-config.before" "${HARR_ZCODE_HOME}/cli/config.json"
cmp -s "${TMP}/quick.before" "${XDG_CONFIG_HOME}/opencode/commands/quick.md"
[[ -f "${XDG_CONFIG_HOME}/opencode/commands/custom.md" ]]
[[ -f "${XDG_CONFIG_HOME}/opencode/skills/external/SKILL.md" ]]
[[ ! -e "${CODEX_HOME}/skills/asa" ]]
[[ ! -e "${CODEX_HOME}/skills/ein" ]]
[[ ! -e "${CODEX_HOME}/agents/asa-architect.toml" ]]
[[ ! -e "${XDG_CONFIG_HOME}/opencode/skills/ein" ]]
[[ ! -e "${HARR_ZCODE_HOME}/skills/ein" ]]
[[ ! -e "${HARR_ZCODE_HOME}/skills/asa" ]]
[[ ! -e "${HARR_ZCODE_HOME}/workflows/asa.dwf.ts" ]]
[[ ! -e "${HOME}/.local/share/harr-state" ]]
find "${HOME}/.local/share/harr-uninstall-backups" -mindepth 1 -maxdepth 1 -type d | grep -q .

printf 'clean harness takeover/rollback: PASS\n'
