[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Arguments
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$ModuleDir = Join-Path $PSScriptRoot 'windows\files\harr-cli'
. (Join-Path $ModuleDir 'common.ps1')
. (Join-Path $ModuleDir 'mcp.ps1')
. (Join-Path $ModuleDir 'runtime.ps1')
. (Join-Path $ModuleDir 'git.ps1')
. (Join-Path $ModuleDir 'kube.ps1')

function Show-Help {
    @'
Harr Windows CLI

  harr status
  harr doctor [NAME] [--local|--json|--verbose|--strict] [--repair [--dry-run]]
  harr install [all|leanctx|mcp]
  harr agents apply [all|codex|opencode]
  harr agents status
  harr agents harness status|enable|disable
  harr agents orchestration status|enable|disable
  harr agents asa status
  harr agents asa configure [--model MODEL] [--effort EFFORT] [--opencode-model PROVIDER/MODEL[#VARIANT]]
  harr agents asa models
  harr agents asa model [--provider PROVIDER] [--effort EFFORT] MODEL_QUERY
  harr agents asa apply
  harr hosts apply|status
  harr leanctx apply|status
  harr secret set NAME
  harr secret status
  harr secret unset NAME
  harr gitlab fetch [git-fetch-options] [remote] [refspec...]
  harr gitlab publish [remote]
  harr gitlab push [git-push-options] [remote] [refspec...]
  harr kube configure [--source PATHLIST] [--kubectl PATH] [--allow-exec] [--no-check]
  harr kube sync [--allow-exec] [--no-check]
  harr kube status [--no-check]
  harr kubectl <kubectl args...>
  harr ein configure|list|add|show|edit|enable|disable|remove|test|apply
  harr mcp list
  harr mcp available
  harr mcp configure [none|all|name1,name2]
  harr mcp add NAME[,NAME...]|all
  harr mcp remove NAME[,NAME...]|all
  harr mcp start|stop|restart NAME|all
  harr mcp status
  harr mcp logs NAME
  harr uninstall
'@ | Write-Host
}

[string[]]$argv = @($Arguments)
$command = if ($argv.Count -gt 0) { $argv[0] } else { 'help' }
[string[]]$rest = @()
if ($argv.Count -gt 1) { $rest = @($argv[1..($argv.Count - 1)]) }

switch ($command) {
    'install' { Install-Components ($(if ($rest.Count) { $rest[0] } else { 'all' })) }
    'registry' {
        if ($rest.Count -and $rest[0] -eq 'apply') { Registry-Apply }
        else { throw 'usage: harr registry apply' }
    }
    'agents' {
        $sub = if ($rest.Count) { $rest[0] } else { 'status' }
        if ($sub -eq 'apply') { Apply-Agents ($(if ($rest.Count -gt 1) { $rest[1] } else { 'all' })) }
        elseif ($sub -eq 'status') { Python-Lines @($HarnessConfig, 'status') | Write-Output; foreach ($agent in @('codex','opencode')) { Write-Host "$agent policy: $(Policy-State $agent)" }; Python-Lines @($AsaConfig, 'status') | Write-Output }
        elseif ($sub -eq 'harness') {
            $harnessSub = if ($rest.Count -gt 1) { $rest[1] } else { 'status' }
            if ($rest.Count -gt 2) { throw 'usage: harr agents harness status|enable|disable' }
            if ($harnessSub -eq 'status') { Python-Lines @($HarnessConfig, 'status') | Write-Output }
            elseif ($harnessSub -eq 'enable') {
                Require-CleanOwnership
                if (Test-AgentHarnessEnabled) { Python-Lines @($HarnessConfig, 'status') | Write-Output }
                else {
                    [void](Invoke-HarnessConfig @('enable'))
                    Apply-Hosts
                    Apply-Agents 'all'
                    Apply-LeanCtx
                }
            }
            elseif ($harnessSub -eq 'disable') {
                Require-CleanOwnership
                if (-not (Test-AgentHarnessEnabled)) { Python-Lines @($HarnessConfig, 'status') | Write-Output }
                else {
                    [void](Invoke-HarnessConfig @('disable'))
                    Apply-Hosts
                    Restore-AgentHarness 'codex'
                    Restore-AgentHarness 'opencode'
                    Apply-Agents 'codex'
                    Apply-LeanCtx
                }
            } else { throw 'usage: harr agents harness status|enable|disable' }
        }
        elseif ($sub -eq 'orchestration') {
            $orchSub = if ($rest.Count -gt 1) { $rest[1] } else { 'status' }
            if ($rest.Count -gt 2) { throw 'usage: harr agents orchestration status|enable|disable' }
            if ($orchSub -eq 'status') { Python-Lines @($AsaConfig, 'status') | Write-Output }
            elseif ($orchSub -in @('enable','disable')) {
                Require-CleanOwnership
                [void](Invoke-AsaConfig @($orchSub))
                Apply-Agents 'all'
                Apply-LeanCtx
            } else { throw 'usage: harr agents orchestration status|enable|disable' }
        }
        elseif ($sub -eq 'asa') {
            $asaSub = if ($rest.Count -gt 1) { $rest[1] } else { 'status' }
            [string[]]$asaArgs = @($asaSub)
            if ($rest.Count -gt 2) { $asaArgs += @($rest[2..($rest.Count - 1)]) }
            if ($asaSub -in @('configure','model')) { Require-CleanOwnership; $asaArgs += '--force' }
            elseif ($asaSub -eq 'apply') { Require-CleanOwnership; $asaArgs = @('sync','--force') }
            if ($asaSub -in @('status','models','model')) { Python-Lines (@($AsaConfig) + $asaArgs) | Write-Output }
            else { [void](Invoke-AsaConfig $asaArgs) }
        }
        else { throw 'usage: harr agents apply [all|codex|opencode] | harr agents status | harr agents harness status|enable|disable | harr agents orchestration status|enable|disable | harr agents asa {status|configure|model|models|apply}' }
    }
    'hosts' {
        $sub = if ($rest.Count) { $rest[0] } else { 'status' }
        if ($sub -eq 'apply') { Apply-Hosts }
        elseif ($sub -eq 'status') { Hosts-Status }
        else { throw 'usage: harr hosts apply|status' }
    }
    'leanctx' {
        $sub = if ($rest.Count) { $rest[0] } else { 'status' }
        if ($sub -eq 'apply') { Apply-LeanCtx }
        elseif ($sub -eq 'status') {
            Write-Host ($(if (Test-Path $LeanConfig) { "leanctx-config present $LeanConfig" } else { "leanctx-config missing $LeanConfig" }))
            Secret-Command status
        } else { throw 'usage: harr leanctx apply|status' }
    }
    'secret' {
        $sub = if ($rest.Count) { $rest[0] } else { 'status' }
        $name = if ($rest.Count -gt 1) { $rest[1] } else { '' }
        Secret-Command $sub $name
    }
    'gitlab' { GitLab-Command $rest }
    'kube' { Kube-Command $rest }
    'kubectl' { Kubectl-Command $rest }
    'ein' {
        $sub = if ($rest.Count) { $rest[0] } else { 'list' }
        if ($sub -eq 'apply') {
            if ($rest.Count -ne 1) { throw 'usage: harr ein apply' }
            Apply-LeanCtx
            Apply-Agents 'all'
            [void](Invoke-Python -CommandArgs @((Join-Path $CommonDir 'hosts\codex-config.py'), 'apply-ein-panels'))
        }
        else {
            [string[]]$einArgs = @((Join-Path $CommonDir 'mcp\ein_instances.py')) + @($rest)
            [void](Invoke-Python -CommandArgs $einArgs)
        }
    }
    'mcp' {
        $sub = if ($rest.Count) { $rest[0] } else { 'status' }
        if ($sub -eq 'list') { foreach ($name in @(All-Mcp-Names)) { Write-Host $name } }
        elseif ($sub -eq 'available') { Mcp-Available }
        elseif ($sub -eq 'configure') { Mcp-Configure ($(if ($rest.Count -gt 1) { $rest[1] } else { '' })) }
        elseif ($sub -in @('add','remove')) {
            if ($rest.Count -ne 2) { throw "usage: harr mcp $sub NAME[,NAME...]|all" }
            Mcp-Mutate $sub $rest[1]
        }
        elseif ($sub -in @('start','stop','restart')) {
            $target = if ($rest.Count -gt 1) { $rest[1] } else { throw 'MCP target required' }
            Mcp-Action $sub $target
        }
        elseif ($sub -eq 'status') { Mcp-Status }
        elseif ($sub -eq 'logs') {
            $name = if ($rest.Count -gt 1) { $rest[1] } else { throw 'MCP name required' }
            Mcp-Logs $name
        }
        else { throw 'usage: harr mcp list|available|configure|add|remove|start|stop|restart|status|logs' }
    }
    'doctor' {
        $env:HARR_PLATFORM = 'windows'
        $env:HARR_VERSION = $HarrVersion
        $env:HARR_LEANCTX_VERSION = $LeanVersion
        $env:HARR_LEANCTX_BUILD = $LeanBuild
        $env:HARR_LIBEXEC_DIR = $LibExecDir
        $env:HARR_COMMON_DIR = $CommonDir
        $env:HARR_COMMAND = Join-Path $BinDir 'harr.cmd'
        [string[]]$doctorArgs = @((Join-Path $CommonDir 'doctor.py')) + @($rest)
        $code = Invoke-Python -CommandArgs $doctorArgs -AllowFailure
        exit $code
    }
    'status' {
        Write-Host '== MCP selection =='; Mcp-Available; Write-Host ''
        Components-Status
        Hosts-Status
        [void](Invoke-HarnessConfig @('status'))
        foreach ($agent in @('codex','opencode')) { Write-Host "$agent policy: $(Policy-State $agent)" }
        Secret-Command status
        Mcp-Status
    }
    'uninstall' { Uninstall-Harr }
    'version' { Write-Host "Harr $HarrVersion" }
    '--version' { Write-Host "Harr $HarrVersion" }
    '-V' { Write-Host "Harr $HarrVersion" }
    'help' { Show-Help }
    '--help' { Show-Help }
    '-h' { Show-Help }
    default { throw "Unknown Harr command: $command" }
}
