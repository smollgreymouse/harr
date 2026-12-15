Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$script:HarrVersionFile = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\..\VERSION'))
$script:HarrVersion = if (Test-Path -LiteralPath $HarrVersionFile) { (Get-Content -Raw -LiteralPath $HarrVersionFile).Trim() } else { 'unknown' }
$script:LeanVersion = '3.11.0'
$script:LeanBuild = '3.11.0-harr-unified.10'
$script:LeanReleaseTag = 'harr-v3.11.0-unified.10'
$script:LeanRepo = 'smollgreymouse/lean-ctx'
$script:UserHome = if ($env:HARR_HOME) { $env:HARR_HOME } elseif ($env:USERPROFILE) { $env:USERPROFILE } else { [Environment]::GetFolderPath('UserProfile') }
$script:LocalRoot = if ($env:HARR_LOCALAPPDATA) { $env:HARR_LOCALAPPDATA } elseif ($env:LOCALAPPDATA) { $env:LOCALAPPDATA } else { Join-Path $UserHome 'AppData\Local' }
$script:ConfigHome = if ($env:XDG_CONFIG_HOME) { $env:XDG_CONFIG_HOME } else { Join-Path $UserHome '.config' }
$script:CodexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $UserHome '.codex' }
$script:OpenCodeHome = Join-Path $ConfigHome 'opencode'
$script:HarrRoot = Join-Path $LocalRoot 'Harr'
$script:BinDir = Join-Path $HarrRoot 'bin'
$script:LibExecDir = Join-Path $HarrRoot 'libexec'
$script:CommonDir = Join-Path $LibExecDir 'common'
$script:WindowsDir = Join-Path $LibExecDir 'windows'
$script:Manager = Join-Path $CommonDir 'mcp\manager.py'
$script:Selector = Join-Path $CommonDir 'mcp\selector.py'
$script:Assets = Join-Path $CommonDir 'mcp\assets.py'
$script:AsaConfig = Join-Path $CommonDir 'agents\asa_config.py'
$script:HarnessConfig = Join-Path $CommonDir 'agents\harness_config.py'
$script:McpCatalog = Join-Path $CommonDir 'mcp\registry.json'
$script:NpmPrefix = Join-Path $HarrRoot 'share\npm'
$script:NpmBin = Join-Path $NpmPrefix 'node_modules\.bin'
$script:VendorDir = Join-Path $LibExecDir 'vendor'
$script:HarrConfig = Join-Path $ConfigHome 'harr'
$script:McpConfig = Join-Path $HarrConfig 'mcp'
$script:McpSelection = Join-Path $HarrConfig 'mcp-selection.json'
$script:McpEffective = Join-Path $HarrConfig 'mcp-registry.json'
$script:SecretsDir = Join-Path $HarrConfig 'secrets'
$script:LeanConfigDir = Join-Path $ConfigHome 'lean-ctx'
$script:LeanConfig = Join-Path $LeanConfigDir 'config.toml'
$script:StateRoot = Join-Path $LocalRoot 'HarrState'
$script:PreHarr = Join-Path $StateRoot 'pre-harr'
$script:StateHelper = Join-Path $StateRoot 'harr-state.ps1'
$script:CleanMarker = Join-Path $StateRoot 'pre-harr\complete'
$script:LeanCommand = Join-Path $BinDir 'lean-ctx.cmd'
$script:McpRunner = Join-Path $BinDir 'harr-mcp-run.cmd'
$script:LogDir = Join-Path $HarrRoot 'logs'

function Write-Utf8([string]$Path, [string]$Value) {
    $parent = Split-Path -Parent $Path
    if ($parent) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
    [IO.File]::WriteAllText($Path, $Value, (New-Object Text.UTF8Encoding($false)))
}

function Require-CleanOwnership {
    if (-not (Test-Path -LiteralPath $CleanMarker)) { throw 'Harr has not taken clean ownership; run install.ps1 -Clean first' }
}

function Resolve-Python {
    $python = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($python) { return [string[]]@($python.Source) }
    $python = Get-Command python -ErrorAction SilentlyContinue
    if ($python) { return [string[]]@($python.Source) }
    $py = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($py) { return [string[]]@($py.Source, '-3') }
    throw 'Python 3 is required for Harr'
}

function Invoke-Python([string[]]$CommandArgs, [switch]$AllowFailure) {
    [string[]]$cmd = @(Resolve-Python)
    $exe = $cmd[0]
    [string[]]$prefix = @()
    if ($cmd.Count -gt 1) { $prefix = @($cmd[1..($cmd.Count - 1)]) }
    & $exe @prefix @CommandArgs
    $code = $LASTEXITCODE
    if ($code -ne 0 -and -not $AllowFailure) { throw "Python command failed ($code)" }
    return $code
}

function Python-Lines([string[]]$CommandArgs) {
    [string[]]$cmd = @(Resolve-Python)
    $exe = $cmd[0]
    [string[]]$prefix = @()
    if ($cmd.Count -gt 1) { $prefix = @($cmd[1..($cmd.Count - 1)]) }
    [string[]]$lines = @(& $exe @prefix @CommandArgs)
    if ($LASTEXITCODE -ne 0) { throw "Python command failed: $($CommandArgs -join ' ')" }
    return $lines
}

function Ensure-McpEffective {
    if ((Test-Path -LiteralPath $McpSelection) -and (Test-Path -LiteralPath $McpEffective)) { return }
    New-Item -ItemType Directory -Force -Path $HarrConfig | Out-Null
    [void](Invoke-Python @($Selector, '--catalog', $McpCatalog, '--selection', $McpSelection, '--effective', $McpEffective, '--default', 'all'))
}

function Manager-Lines([string[]]$CommandArgs) {
    Ensure-McpEffective
    [string[]]$managerArgs = @($Manager, '--registry', $McpEffective) + $CommandArgs
    return [string[]]@(Python-Lines $managerArgs)
}

function Invoke-Manager([string[]]$CommandArgs) {
    Ensure-McpEffective
    [string[]]$managerArgs = @($Manager, '--registry', $McpEffective) + $CommandArgs
    [void](Invoke-Python $managerArgs)
}

function Catalog-Manager-Lines([string[]]$CommandArgs) {
    [string[]]$managerArgs = @($Manager, '--registry', $McpCatalog) + $CommandArgs
    return [string[]]@(Python-Lines $managerArgs)
}

function Active-McpNames { return [string[]]@(Manager-Lines @('names')) }
function Catalog-McpServers {
    if (-not (Test-Path -LiteralPath $McpCatalog)) { return [object[]]@() }
    return [object[]]@((Get-Content -Raw -LiteralPath $McpCatalog | ConvertFrom-Json).servers)
}

function Read-Adapter([string]$Name) {
    $path = Join-Path $CommonDir ("hosts\$Name.env")
    $map = @{}
    foreach ($line in Get-Content -LiteralPath $path) {
        $trimmed = $line.Trim()
        if (-not $trimmed -or $trimmed.StartsWith('#')) { continue }
        $pair = $trimmed.Split('=', 2)
        if ($pair.Count -ne 2) { continue }
        $value = $pair[1].Trim()
        if (($value.StartsWith("'") -and $value.EndsWith("'")) -or ($value.StartsWith('"') -and $value.EndsWith('"'))) { $value = $value.Substring(1, $value.Length - 2) }
        $map[$pair[0]] = $value
    }
    return $map
}

function Render-Policy([string]$Agent) {
    $text = Get-Content -Raw -LiteralPath (Join-Path $CommonDir 'policy\tool-routing.template.md')
    $adapter = Read-Adapter $Agent
    foreach ($name in @('CTX_READ','CTX_SHELL','CTX_SEARCH','CTX_GLOB','CTX_TOOLS','CTX_CALL','HOST_ORCHESTRATION_POLICY','HOST_NATIVE_POLICY')) {
        if (-not $adapter.ContainsKey($name)) { throw "Incomplete Harr host adapter: $Agent ($name missing)" }
        $value = [string]$adapter[$name]
        if ($name -eq 'HOST_ORCHESTRATION_POLICY' -and -not (Test-OrchestrationEnabled)) { $value = '' }
        $text = $text.Replace("{{$name}}", $value)
    }
    Ensure-McpEffective
    $input = [IO.Path]::GetTempFileName()
    $output = [IO.Path]::GetTempFileName()
    try {
        Write-Utf8 $input $text
        [void](Invoke-Python @($Assets, 'filter-text', '--catalog', $McpCatalog, '--registry', $McpEffective, '--host', $Agent, '--input', $input, '--output', $output))
        return Get-Content -Raw -LiteralPath $output
    } finally { Remove-Item $input,$output -Force -ErrorAction SilentlyContinue }
}

function Agent-PolicyPath([string]$Agent) {
    if ($Agent -eq 'codex') { return Join-Path $CodexHome 'AGENTS.md' }
    if ($Agent -eq 'opencode') { return Join-Path $OpenCodeHome 'AGENTS.md' }
    throw "Unknown agent: $Agent"
}
function Agent-SkillRoot([string]$Agent) {
    if ($Agent -eq 'codex') { return Join-Path $CodexHome 'skills' }
    if ($Agent -eq 'opencode') { return Join-Path $OpenCodeHome 'skills' }
    throw "Unknown agent: $Agent"
}
function Copy-TreeFresh([string]$Source, [string]$Target) {
    if (Test-Path -LiteralPath $Target) { Remove-Item -LiteralPath $Target -Recurse -Force }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Target) | Out-Null
    Copy-Item -LiteralPath $Source -Destination $Target -Recurse -Force
}
function Install-HarrSkill([string]$Target) {
    Ensure-McpEffective
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Target) | Out-Null
    [void](Invoke-Python @($Assets, 'filter-skill', '--catalog', $McpCatalog, '--registry', $McpEffective, '--source', (Join-Path $CommonDir 'skills\harr'), '--output', $Target))
}
function Remove-HarrManagedSkill([string]$Target) {
    $skillFile = Join-Path $Target 'SKILL.md'
    if ((Test-Path -LiteralPath $skillFile) -and (Select-String -LiteralPath $skillFile -SimpleMatch '<!-- harr-managed-skill-v1 -->' -Quiet)) {
        Remove-Item -LiteralPath $Target -Recurse -Force
    }
}
function Invoke-AsaConfig([string[]]$CommandArgs, [switch]$AllowFailure) {
    $env:HARR_CONFIG_DIR = $HarrConfig
    $env:CODEX_HOME = $CodexHome
    $env:XDG_CONFIG_HOME = $ConfigHome
    return Invoke-Python -CommandArgs (@($AsaConfig) + @($CommandArgs)) -AllowFailure:$AllowFailure
}
function Invoke-HarnessConfig([string[]]$CommandArgs, [switch]$AllowFailure) {
    $env:HARR_CONFIG_DIR = $HarrConfig
    return Invoke-Python -CommandArgs (@($HarnessConfig) + @($CommandArgs)) -AllowFailure:$AllowFailure
}
function Test-AgentHarnessEnabled {
    $code = Invoke-HarnessConfig @('enabled') -AllowFailure
    return ($code -eq 0)
}
function Test-OrchestrationEnabled {
    $code = Invoke-AsaConfig @('enabled') -AllowFailure
    return ($code -eq 0)
}
function Sync-AsaRole {
    [void](Invoke-AsaConfig @('sync','--force'))
}
function Restore-AgentSnapshotItem([string]$Name) {
    $dir = Join-Path (Join-Path $PreHarr 'items') $Name
    $targetFile = Join-Path $dir 'target.txt'
    $existedFile = Join-Path $dir 'existed.txt'
    if (-not (Test-Path -LiteralPath $targetFile) -or -not (Test-Path -LiteralPath $existedFile)) { return }
    $target = (Get-Content -Raw -LiteralPath $targetFile).TrimEnd([char]13, [char]10)
    $existed = (Get-Content -Raw -LiteralPath $existedFile).Trim()
    if (Test-Path -LiteralPath $target) { Remove-Item -LiteralPath $target -Recurse -Force }
    if ($existed -eq '1') {
        $parent = Split-Path -Parent $target
        if ($parent) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
        Copy-Item -LiteralPath (Join-Path $dir 'payload') -Destination $target -Recurse -Force
    }
}
function Restore-AgentHarness([string]$Agent) {
    [string[]]$items = if ($Agent -eq 'codex') {
        @('codex-agents','codex-skill-harr','codex-skill-leanctx','codex-skill-ein','codex-skill-hug','codex-skill-mun','codex-skill-handoff')
    } elseif ($Agent -eq 'opencode') {
        @('opencode-agents','opencode-skill-harr','opencode-skill-leanctx','opencode-skill-ein','opencode-skill-hug','opencode-skill-mun','opencode-skill-handoff')
    } else { throw "Unknown agent: $Agent" }
    foreach ($name in $items) { Restore-AgentSnapshotItem $name }
}

function Apply-Agents([string]$Requested = 'all') {
    Require-CleanOwnership
    [string[]]$agents = if ($Requested -eq 'all') { @('codex','opencode') } elseif ($Requested -in @('codex','opencode')) { @($Requested) } else { throw 'usage: harr agents apply [all|codex|opencode]' }
    if (-not (Test-AgentHarnessEnabled)) {
        foreach ($agent in $agents) {
            $skillRoot = Agent-SkillRoot $agent
            if (Test-OrchestrationEnabled) {
                Copy-TreeFresh (Join-Path $CommonDir 'skills\asa') (Join-Path $skillRoot 'asa')
            } else {
                Remove-HarrManagedSkill (Join-Path $skillRoot 'asa')
            }
            Sync-AsaRole
        }
        return
    }
    [bool]$einherjarEnabled = $false
    if (Test-Path -LiteralPath $McpEffective) {
        $registry = Get-Content -Raw -LiteralPath $McpEffective | ConvertFrom-Json
        $named = @($registry.servers | Where-Object { $_.PSObject.Properties['ein_instance'] -and $_.ein_instance })
        if ($named.Count -gt 0) { $einherjarEnabled = $true }
    }
    foreach ($agent in $agents) {
        $policy = Agent-PolicyPath $agent
        $skillRoot = Agent-SkillRoot $agent
        Write-Utf8 $policy (Render-Policy $agent)
        Copy-TreeFresh (Join-Path $CommonDir 'skills\lean-ctx') (Join-Path $skillRoot 'lean-ctx')
        Copy-TreeFresh (Join-Path $CommonDir 'skills\hug') (Join-Path $skillRoot 'hug')
        Copy-TreeFresh (Join-Path $CommonDir 'skills\mun') (Join-Path $skillRoot 'mun')
        Copy-TreeFresh (Join-Path $CommonDir 'skills\handoff') (Join-Path $skillRoot 'handoff')
        Install-HarrSkill (Join-Path $skillRoot 'harr')
        Remove-HarrManagedSkill (Join-Path $skillRoot 'gigacode-executor')
        Remove-HarrManagedSkill (Join-Path $skillRoot 'einherjar-worker')
        if (Test-OrchestrationEnabled) {
            Copy-TreeFresh (Join-Path $CommonDir 'skills\asa') (Join-Path $skillRoot 'asa')
        } else {
            Remove-HarrManagedSkill (Join-Path $skillRoot 'asa')
        }
        Sync-AsaRole
        $einSkill = Join-Path $skillRoot 'ein'
        if ($einherjarEnabled) {
            Copy-TreeFresh (Join-Path $CommonDir 'skills\ein') $einSkill
        } else {
            Remove-HarrManagedSkill $einSkill
        }
        Write-Host "Applied Harr-owned global policy for ${agent}: $policy"
    }
}

function Policy-State([string]$Agent) {
    $target = Agent-PolicyPath $Agent
    if (-not (Test-Path $target)) { return 'missing' }
    $expected = Render-Policy $Agent
    $actual = Get-Content -Raw -LiteralPath $target
    if ($actual -eq $expected) { return 'managed' }
    if ($actual.Contains('<!-- harr-tool-policy:start -->')) { return 'modified' }
    return 'external'
}

function Apply-Hosts {
    $env:HARR_LEANCTX_COMMAND = $LeanCommand
    [void](Invoke-Python -CommandArgs @((Join-Path $CommonDir 'hosts\opencode-config.py'), 'apply'))
    [void](Invoke-Python -CommandArgs @((Join-Path $CommonDir 'hosts\codex-config.py'), 'apply'))
}
function Hosts-Status {
    $env:HARR_LEANCTX_COMMAND = $LeanCommand
    [void](Invoke-Python -CommandArgs @((Join-Path $CommonDir 'hosts\opencode-config.py'), 'status') -AllowFailure)
    [void](Invoke-Python -CommandArgs @((Join-Path $CommonDir 'hosts\codex-config.py'), 'status') -AllowFailure)
}
