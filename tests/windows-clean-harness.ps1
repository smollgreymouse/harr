Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Temp = Join-Path ([IO.Path]::GetTempPath()) ('harr-windows-test-' + [guid]::NewGuid().ToString('N'))
$HomeDir = Join-Path $Temp 'home'
$LocalDir = Join-Path $Temp 'localappdata'
$ConfigDir = Join-Path $HomeDir '.config'
$CodexDir = Join-Path $HomeDir '.codex'
$OpenCodeDir = Join-Path $ConfigDir 'opencode'

try {
    New-Item -ItemType Directory -Force -Path $CodexDir, (Join-Path $OpenCodeDir 'commands'), (Join-Path $OpenCodeDir 'skills\external'), (Join-Path $ConfigDir 'lean-ctx'), $LocalDir | Out-Null
    $env:HARR_HOME = $HomeDir
    $env:HARR_LOCALAPPDATA = $LocalDir
    $env:USERPROFILE = $HomeDir
    $env:HOME = $HomeDir
    $env:LOCALAPPDATA = $LocalDir
    $env:XDG_CONFIG_HOME = $ConfigDir
    $env:CODEX_HOME = $CodexDir
    $env:HARR_CODEX_DISABLE_CLI = '1'

    Set-Content -NoNewline -Encoding utf8 -Path (Join-Path $CodexDir 'AGENTS.md') -Value 'OLD CODEX POLICY'
    @'
model = "keep-model"

[mcp_servers.external-mcp]
url = "https://example.invalid/codex-mcp"
enabled = true

[mcp_servers.lean-ctx]
command = "old-lean-ctx"
enabled = false
'@ | Set-Content -Encoding utf8 -Path (Join-Path $CodexDir 'config.toml')
    Set-Content -NoNewline -Encoding utf8 -Path (Join-Path $OpenCodeDir 'AGENTS.md') -Value 'OLD OPENCODE POLICY'
    @'
{
  "$schema": "https://opencode.ai/config.json",
  "plugin": ["external-plugin", "opencode-mcp-triage"],
  "provider": {"external-provider": {"api": "keep"}},
  "tools": {"bash": false, "read": false, "external_tool": true},
  "permission": {"task": "allow", "bash": "deny", "external_perm": "allow"},
  "default_agent": "flow",
  "subagent_depth": 2,
  "agent": {"flow": {"description": "old"}, "custom-agent": {"description": "keep"}},
  "mcp": {
    "codegraph": {"type": "local", "command": ["codegraph", "serve", "--mcp"], "enabled": true},
    "gitlab": {"type": "remote", "url": "http://127.0.0.1:9999/mcp"},
    "lean-ctx": {"type": "local", "command": ["old-lean-ctx"], "enabled": true},
    "external-mcp": {"type": "remote", "url": "https://example.invalid/mcp"}
  }
}
'@ | Set-Content -Encoding utf8 -Path (Join-Path $OpenCodeDir 'opencode.jsonc')
    Set-Content -NoNewline -Encoding utf8 -Path (Join-Path $OpenCodeDir 'commands\quick.md') -Value 'old quick command'
    Set-Content -NoNewline -Encoding utf8 -Path (Join-Path $OpenCodeDir 'commands\custom.md') -Value 'external command'
    Set-Content -NoNewline -Encoding utf8 -Path (Join-Path $OpenCodeDir 'skills\external\SKILL.md') -Value '# external skill'
    Set-Content -NoNewline -Encoding utf8 -Path (Join-Path $ConfigDir 'lean-ctx\config.toml') -Value 'OLD LEANCTX CONFIG'

    $before = @{
        CodexAgents = Get-Content -Raw (Join-Path $CodexDir 'AGENTS.md')
        CodexConfig = Get-Content -Raw (Join-Path $CodexDir 'config.toml')
        OpenAgents = Get-Content -Raw (Join-Path $OpenCodeDir 'AGENTS.md')
        OpenConfig = Get-Content -Raw (Join-Path $OpenCodeDir 'opencode.jsonc')
        Quick = Get-Content -Raw (Join-Path $OpenCodeDir 'commands\quick.md')
        Lean = Get-Content -Raw (Join-Path $ConfigDir 'lean-ctx\config.toml')
    }

    & (Join-Path $Root 'install.ps1') -Clean -HarrOnly -NoPathUpdate -Mcp none

    $codexAgents = Get-Content -Raw (Join-Path $CodexDir 'AGENTS.md')
    $openAgents = Get-Content -Raw (Join-Path $OpenCodeDir 'AGENTS.md')
    if ($codexAgents -notmatch 'codegraph::codegraph_explore' -or $codexAgents -notmatch 'through `ctx_shell`') { throw 'Codex Harr policy was not applied' }
    if ($openAgents -notmatch 'lean-ctx_ctx_tools' -or $openAgents -notmatch 'OpenCode native-first routing') { throw 'OpenCode Harr policy was not applied' }
    if ($codexAgents -match 'harr-host:' -or $openAgents -match 'harr-host:') { throw 'Host condition markers leaked into rendered policy' }
    if ($openAgents -match 'Investigation uses MCP; editing uses the native host editor') { throw 'Codex-only routing leaked into OpenCode policy' }
    if ($codexAgents -match '\$asa' -or $codexAgents -match 'Spawn native workers only for genuinely independent parallel scopes') { throw 'Default-off orchestration leaked into Codex policy' }
    if ($openAgents -match '\$asa') { throw 'Codex-only Asa routing leaked into OpenCode policy' }
    if ($codexAgents -match 'GitLab MR/pipeline' -or $codexAgents -match 'Grafana dashboard work') { throw 'Disabled MCP routing leaked into Codex policy' }
    if ($openAgents -match 'GitLab MR/pipeline' -or $openAgents -match 'Grafana dashboard work') { throw 'Disabled MCP routing leaked into OpenCode policy' }
    if ($codexAgents -match 'git-mcp' -or $openAgents -match 'git-mcp') { throw 'Retired git-mcp policy leaked into Windows install' }

    $selectionPath = Join-Path $ConfigDir 'harr\mcp-selection.json'
    $effectivePath = Join-Path $ConfigDir 'harr\mcp-registry.json'
    $selection = Get-Content -Raw $selectionPath | ConvertFrom-Json
    $effective = Get-Content -Raw $effectivePath | ConvertFrom-Json
    if (@($selection.enabled).Count -ne 1 -or $selection.enabled[0] -ne 'codegraph') { throw 'Windows required-only selection is wrong' }
    if (@($effective.servers).Count -ne 1 -or $effective.servers[0].name -ne 'codegraph') { throw 'Windows effective registry is wrong' }
    if (@($effective.servers.name) -contains 'gigacode' -or @($effective.servers.name) -contains 'einherjar') { throw 'Retired standalone executor entered the clean registry' }

    $leanText = Get-Content -Raw (Join-Path $ConfigDir 'lean-ctx\config.toml')
    if ($leanText -notmatch 'name = "codegraph"') { throw 'CodeGraph missing from LeanCTX gateway' }
    if ($leanText -match 'name = "gitlab"' -or $leanText -match 'name = "grafana"' -or $leanText -match 'name = "kibana"') { throw 'Disabled MCP leaked into LeanCTX gateway' }

    $harrSkill = Join-Path $OpenCodeDir 'skills\harr'
    if (Test-Path (Join-Path $harrSkill 'references\gitlab.md')) { throw 'Disabled GitLab reference installed' }
    if (Test-Path (Join-Path $harrSkill 'references\grafana.md')) { throw 'Disabled Grafana reference installed' }
    if (Test-Path (Join-Path $harrSkill 'references\kibana.md')) { throw 'Disabled Kibana reference installed' }

    $leanCommand = Join-Path $LocalDir 'Harr\bin\lean-ctx.cmd'
    $runtimeSource = Get-Content -Raw (Join-Path $Root 'windows\files\harr-cli\common.ps1')
if (-not $runtimeSource.Contains("LeanBuild = '3.11.0-harr-unified.10'")) { throw 'Windows Harr LeanCTX build id mismatch' }
    if (-not $runtimeSource.Contains("LeanRepo = 'smollgreymouse/lean-ctx'")) { throw 'Windows Harr LeanCTX repo mismatch' }
    $open = Get-Content -Raw (Join-Path $OpenCodeDir 'opencode.jsonc') | ConvertFrom-Json
    if ($open.provider.'external-provider'.api -ne 'keep') { throw 'Unrelated OpenCode provider was not preserved' }
    if ($open.mcp.'external-mcp'.url -ne 'https://example.invalid/mcp') { throw 'Unrelated OpenCode MCP was not preserved' }
    $openLeanCommand = @($open.mcp.'lean-ctx'.command)
    if ($openLeanCommand.Count -ne 4 -or $openLeanCommand[2] -ne 'opencode' -or $openLeanCommand[3] -ne $leanCommand -or -not $openLeanCommand[1].EndsWith('leanctx-mcp-host.py')) {
        throw "Wrong OpenCode profiled LeanCTX command: $($openLeanCommand -join ' ')"
    }
    if ($openAgents -match 'Never call lean-ctx_ctx_read' -or $openAgents -notmatch 'ctx_call for archived shell recovery') { throw 'OpenCode policy does not match its MCP surface' }
    $parsedLean = Get-Content -Raw (Join-Path $ConfigDir 'lean-ctx\config.toml')
    if ($parsedLean -notmatch '\[profiles\.harr-opencode\]' -or $parsedLean -notmatch '\[profiles\.harr-zcode\]') { throw 'Host-specific LeanCTX profiles missing' }
    $mcpNames = @($open.mcp.PSObject.Properties.Name)
    if ($mcpNames -contains 'codegraph' -or $mcpNames -contains 'gitlab') { throw 'Direct Harr MCP routes were not removed from OpenCode' }
    if (Test-Path (Join-Path $OpenCodeDir 'commands\quick.md')) { throw 'Retired workflow command survived clean takeover' }
    if (-not (Test-Path (Join-Path $OpenCodeDir 'commands\custom.md'))) { throw 'Unrelated OpenCode command was removed' }
    if (-not (Test-Path (Join-Path $OpenCodeDir 'skills\harr\SKILL.md'))) { throw 'Harr skill missing' }
    if (-not (Test-Path (Join-Path $OpenCodeDir 'skills\lean-ctx\SKILL.md'))) { throw 'LeanCTX skill missing' }
    if (Test-Path (Join-Path $OpenCodeDir 'skills\gigacode-executor')) { throw 'Disabled GigaCode executor skill installed' }
    if (Test-Path (Join-Path $CodexDir 'skills\gigacode-executor')) { throw 'Disabled GigaCode executor skill installed for Codex' }
    if (Test-Path (Join-Path $OpenCodeDir 'skills\einherjar-worker')) { throw 'Legacy Einherjar worker skill installed' }
    if (Test-Path (Join-Path $CodexDir 'skills\einherjar-worker')) { throw 'Legacy Einherjar worker skill installed for Codex' }
    if (Test-Path (Join-Path $OpenCodeDir 'skills\ein')) { throw 'Disabled Ein skill installed' }
    if (Test-Path (Join-Path $CodexDir 'skills\ein')) { throw 'Disabled Ein skill installed for Codex' }
    if (Test-Path (Join-Path $OpenCodeDir 'skills\asa')) { throw 'Asa skill installed while orchestration is disabled' }
    if (Test-Path (Join-Path $OpenCodeDir 'agents\asa-architect.md')) { throw 'OpenCode Asa agent installed while orchestration is disabled' }
    if (Test-Path (Join-Path $CodexDir 'skills\asa')) { throw 'Default-off Codex Asa skill installed' }
    if (Test-Path (Join-Path $CodexDir 'agents\asa-architect.toml')) { throw 'Default-off Codex Asa architect role installed' }
    if ($codexAgents -match '\$gigacode-executor') { throw 'Disabled GigaCode routing leaked into Codex policy' }

    $codexText = Get-Content -Raw (Join-Path $CodexDir 'config.toml')
    $tomlLeanCommand = $leanCommand.Replace('\', '\\')
    if (-not $codexText.Contains('model = "keep-model"') -or -not $codexText.Contains($tomlLeanCommand)) { throw 'Codex config did not preserve existing settings and register LeanCTX' }
    if (-not $codexText.Contains('default_tools_approval_mode = "auto"')) { throw 'Codex LeanCTX tools were not auto-approved' }
    if (-not $codexText.Contains('tool_timeout_sec = 1900')) { throw 'Codex LeanCTX tool timeout is too short for GigaCode wait' }
    $openText = Get-Content -Raw (Join-Path $OpenCodeDir 'opencode.jsonc')
    if (-not $openText.Contains('"timeout": 1900000')) { throw 'OpenCode LeanCTX tool timeout is too short for GigaCode wait' }
    $leanText = Get-Content -Raw (Join-Path $ConfigDir 'lean-ctx\config.toml')
    if (-not $leanText.Contains('call_timeout_secs = 1800')) { throw 'LeanCTX downstream timeout is too short for GigaCode wait' }
    if (-not $leanText.Contains('allow_paths = [')) { throw 'LeanCTX global skill allow_paths missing' }
    $runtimeCommon = Join-Path $LocalDir 'Harr\libexec\common'
    if (-not (Test-Path (Join-Path $runtimeCommon 'mcp\registry.json'))) { throw 'Installed common MCP catalog missing' }
    if (Test-Path (Join-Path $runtimeCommon 'mcp\gigacode_app')) { throw 'Retired GigaCode App survived clean install' }
    $sourceIcon = Join-Path $Root 'harr.png'
    $installedIcon = Join-Path $runtimeCommon 'mcp\assets\harr.png'
    if ((Get-FileHash -Algorithm SHA256 $sourceIcon).Hash -ne (Get-FileHash -Algorithm SHA256 $installedIcon).Hash) { throw 'Installed Harr MCP icon differs from original asset' }
    if ($codexText -match '\[mcp_servers\.harr-gigacode-app\]') { throw 'Retired standalone GigaCode App registration survived clean install' }
    if ($codexText -match '\[mcp_servers\.harr-ein-ui\]') { throw 'Fresh install exposed Ein execution UI without named instances' }
    if (-not (Test-Path (Join-Path $LocalDir 'Harr\bin\harr-mcp-run.cmd'))) { throw 'Generic Windows MCP runner missing' }

    $installedHarr = Join-Path $LocalDir 'Harr\libexec\harr.ps1'

    $harnessStatus = (& $installedHarr agents harness status | Out-String)
    if ($harnessStatus -notmatch 'Agent harness: enabled') { throw 'Agent harness must default to enabled' }

    # Orchestration is explicitly opt-in and reversible.
    & $installedHarr agents orchestration enable
    $codexAgents = Get-Content -Raw (Join-Path $CodexDir 'AGENTS.md')
    if ($codexAgents -notmatch 'root is the sole agent router' -or $codexAgents -notmatch '\$asa') { throw 'Explicit orchestration enable did not apply Codex routing' }
    if (-not (Test-Path (Join-Path $CodexDir 'skills\asa\SKILL.md'))) { throw 'Explicit orchestration enable did not install Asa skill' }
    if (-not (Test-Path (Join-Path $OpenCodeDir 'skills\asa\SKILL.md'))) { throw 'Explicit orchestration enable did not install OpenCode Asa skill' }
    if (-not (Test-Path (Join-Path $OpenCodeDir 'agents\asa-architect.md'))) { throw 'Explicit orchestration enable did not install OpenCode Asa agent' }
    if (-not (Test-Path (Join-Path $CodexDir 'agents\asa-architect.toml'))) { throw 'Explicit orchestration enable did not install Asa role' }
    $leanText = Get-Content -Raw (Join-Path $ConfigDir 'lean-ctx\config.toml')
    $asaLeanPath = (Join-Path $CodexDir 'skills\asa').Replace('\', '\\')
    if (-not $leanText.Contains($asaLeanPath)) { throw 'Explicit orchestration enable did not add Asa LeanCTX allow-path' }

    & $installedHarr agents harness disable
    $harnessStatus = (& $installedHarr agents harness status | Out-String)
    if ($harnessStatus -notmatch 'Agent harness: disabled') { throw 'Agent harness disable did not persist' }
    $orchestrationStatus = (& $installedHarr agents orchestration status | Out-String)
    if ($orchestrationStatus -notmatch 'Orchestration: enabled') { throw 'Harness disable changed the orthogonal orchestration setting' }
    if ((Get-Content -Raw (Join-Path $CodexDir 'AGENTS.md')) -ne $before.CodexAgents) { throw 'Harness disable did not restore pre-Harr Codex policy' }
    if ((Get-Content -Raw (Join-Path $OpenCodeDir 'AGENTS.md')) -ne $before.OpenAgents) { throw 'Harness disable did not restore pre-Harr OpenCode policy' }
    foreach ($path in @(
        (Join-Path $CodexDir 'skills\harr'),
        (Join-Path $CodexDir 'skills\lean-ctx'),
        (Join-Path $CodexDir 'skills\ein'),
        (Join-Path $OpenCodeDir 'skills\harr'),
        (Join-Path $OpenCodeDir 'skills\lean-ctx'),
        (Join-Path $OpenCodeDir 'skills\ein')
    )) {
        if (Test-Path $path) { throw "Harness disable left general Harr agent artifact: $path" }
    }
    if (-not (Test-Path (Join-Path $CodexDir 'skills\asa\SKILL.md'))) { throw 'Harness disable incorrectly removed orthogonal Asa skill' }
    if (-not (Test-Path (Join-Path $OpenCodeDir 'skills\asa\SKILL.md'))) { throw 'Harness disable incorrectly removed OpenCode Asa skill' }
    if (-not (Test-Path (Join-Path $OpenCodeDir 'agents\asa-architect.md'))) { throw 'Harness disable incorrectly removed OpenCode Asa agent' }
    if (-not (Test-Path (Join-Path $CodexDir 'agents\asa-architect.toml'))) { throw 'Harness disable incorrectly removed orthogonal Asa role' }
    $leanText = Get-Content -Raw (Join-Path $ConfigDir 'lean-ctx\config.toml')
    if ($leanText -match 'skills[\\/](harr|lean-ctx|ein)') { throw 'Harness disable left general agent skill allow-paths in LeanCTX' }
    if (-not $leanText.Contains($asaLeanPath)) { throw 'Harness disable removed orthogonal Asa LeanCTX allow-path' }

    & $installedHarr agents orchestration disable
    if (Test-Path (Join-Path $CodexDir 'skills\asa')) { throw 'Orchestration disable while harness-off left Asa skill' }
    if (Test-Path (Join-Path $OpenCodeDir 'skills\asa')) { throw 'Orchestration disable while harness-off left OpenCode Asa skill' }
    if (Test-Path (Join-Path $OpenCodeDir 'agents\asa-architect.md')) { throw 'Orchestration disable while harness-off left OpenCode Asa agent' }
    if (Test-Path (Join-Path $CodexDir 'agents\asa-architect.toml')) { throw 'Orchestration disable while harness-off left Asa role' }
    if ((Get-Content -Raw (Join-Path $CodexDir 'AGENTS.md')) -ne $before.CodexAgents) { throw 'Orchestration toggle while harness-off changed restored Codex policy' }
    & $installedHarr agents orchestration enable
    if (-not (Test-Path (Join-Path $CodexDir 'skills\asa\SKILL.md'))) { throw 'Orchestration enable while harness-off did not restore Asa skill' }
    if (-not (Test-Path (Join-Path $OpenCodeDir 'skills\asa\SKILL.md'))) { throw 'Orchestration enable while harness-off did not restore OpenCode Asa skill' }
    if (-not (Test-Path (Join-Path $OpenCodeDir 'agents\asa-architect.md'))) { throw 'Orchestration enable while harness-off did not restore OpenCode Asa agent' }
    if (-not (Test-Path (Join-Path $CodexDir 'agents\asa-architect.toml'))) { throw 'Orchestration enable while harness-off did not restore Asa role' }
    if ((Get-Content -Raw (Join-Path $CodexDir 'AGENTS.md')) -ne $before.CodexAgents) { throw 'Orchestration enable while harness-off changed restored Codex policy' }

    & $installedHarr agents apply all
    if (Test-Path (Join-Path $CodexDir 'skills\harr')) { throw 'agents apply re-enabled a disabled harness' }
    if (-not (Test-Path (Join-Path $CodexDir 'skills\asa\SKILL.md'))) { throw 'agents apply while harness-off lost Asa skill' }

    & $installedHarr agents harness enable
    $orchestrationStatus = (& $installedHarr agents orchestration status | Out-String)
    if ($orchestrationStatus -notmatch 'Orchestration: enabled') { throw 'Harness enable lost the stored orchestration setting' }
    if (-not (Test-Path (Join-Path $CodexDir 'skills\harr\SKILL.md'))) { throw 'Harness enable did not restore Harr skill' }
    if (-not (Test-Path (Join-Path $CodexDir 'skills\lean-ctx\SKILL.md'))) { throw 'Harness enable did not restore LeanCTX skill' }
    if (-not (Test-Path (Join-Path $CodexDir 'skills\asa\SKILL.md'))) { throw 'Harness enable did not reactivate Asa skill' }
    if (-not (Test-Path (Join-Path $CodexDir 'agents\asa-architect.toml'))) { throw 'Harness enable did not reactivate Asa role' }
    $leanText = Get-Content -Raw (Join-Path $ConfigDir 'lean-ctx\config.toml')
    if (-not $leanText.Contains($asaLeanPath)) { throw 'Harness enable did not restore Asa LeanCTX allow-path' }

    & $installedHarr agents orchestration disable
    $codexAgents = Get-Content -Raw (Join-Path $CodexDir 'AGENTS.md')
    if ($codexAgents -match '\$asa') { throw 'Explicit orchestration disable left Asa routing' }
    if (Test-Path (Join-Path $CodexDir 'skills\asa')) { throw 'Explicit orchestration disable left Asa skill' }
    if (Test-Path (Join-Path $OpenCodeDir 'skills\asa')) { throw 'Explicit orchestration disable left OpenCode Asa skill' }
    if (Test-Path (Join-Path $OpenCodeDir 'agents\asa-architect.md')) { throw 'Explicit orchestration disable left OpenCode Asa agent' }
    if (Test-Path (Join-Path $CodexDir 'agents\asa-architect.toml')) { throw 'Explicit orchestration disable left Asa role' }
    $leanText = Get-Content -Raw (Join-Path $ConfigDir 'lean-ctx\config.toml')
    if ($leanText.Contains($asaLeanPath)) { throw 'Explicit orchestration disable left Asa LeanCTX allow-path' }

    & $installedHarr ein add --id giga-review --adapter gigacode
    & $installedHarr ein apply
    if (-not (Test-Path (Join-Path $CodexDir 'skills\ein\SKILL.md'))) { throw 'Codex Ein skill missing after named instance apply' }
    if (-not (Test-Path (Join-Path $OpenCodeDir 'skills\ein\SKILL.md'))) { throw 'OpenCode Ein skill missing after named instance apply' }
    if (Test-Path (Join-Path $CodexDir 'skills\einherjar-worker')) { throw 'Legacy Codex Einherjar skill survived named instance apply' }
    if (Test-Path (Join-Path $OpenCodeDir 'skills\einherjar-worker')) { throw 'Legacy OpenCode Einherjar skill survived named instance apply' }

    & (Join-Path $Root 'uninstall.ps1')

    if ((Get-Content -Raw (Join-Path $CodexDir 'AGENTS.md')) -ne $before.CodexAgents) { throw 'Codex AGENTS rollback mismatch' }
    if ((Get-Content -Raw (Join-Path $CodexDir 'config.toml')) -ne $before.CodexConfig) { throw 'Codex config rollback mismatch' }
    if ((Get-Content -Raw (Join-Path $OpenCodeDir 'AGENTS.md')) -ne $before.OpenAgents) { throw 'OpenCode AGENTS rollback mismatch' }
    if ((Get-Content -Raw (Join-Path $OpenCodeDir 'opencode.jsonc')) -ne $before.OpenConfig) { throw 'OpenCode config rollback mismatch' }
    if ((Get-Content -Raw (Join-Path $OpenCodeDir 'commands\quick.md')) -ne $before.Quick) { throw 'OpenCode command rollback mismatch' }
    if ((Get-Content -Raw (Join-Path $ConfigDir 'lean-ctx\config.toml')) -ne $before.Lean) { throw 'LeanCTX config rollback mismatch' }
    if (-not (Test-Path (Join-Path $OpenCodeDir 'commands\custom.md'))) { throw 'Unrelated command disappeared after rollback' }
    if (-not (Test-Path (Join-Path $OpenCodeDir 'skills\external\SKILL.md'))) { throw 'Unrelated skill disappeared after rollback' }
    if (Test-Path (Join-Path $CodexDir 'skills\asa')) { throw 'Codex Asa skill survived rollback' }
    if (Test-Path (Join-Path $OpenCodeDir 'skills\asa')) { throw 'OpenCode Asa skill survived rollback' }
    if (Test-Path (Join-Path $OpenCodeDir 'agents\asa-architect.md')) { throw 'OpenCode Asa agent survived rollback' }
    if (Test-Path (Join-Path $CodexDir 'skills\ein')) { throw 'Codex Ein skill survived rollback' }
    if (Test-Path (Join-Path $CodexDir 'agents\asa-architect.toml')) { throw 'Codex Asa role survived rollback' }
    if (Test-Path (Join-Path $OpenCodeDir 'skills\ein')) { throw 'OpenCode Ein skill survived rollback' }
    if ((Test-Path $selectionPath) -or (Test-Path $effectivePath)) { throw 'Harr MCP selection state survived rollback' }
    if (Test-Path (Join-Path $LocalDir 'Harr')) { throw 'Harr-created install root survived rollback' }
    if (Test-Path (Join-Path $LocalDir 'HarrState')) { throw 'Harr state root survived rollback' }

    Write-Host 'windows clean harness takeover/rollback: PASS'
}
finally {
    Remove-Item -LiteralPath $Temp -Recurse -Force -ErrorAction SilentlyContinue
}
