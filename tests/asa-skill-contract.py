#!/usr/bin/env python3
"""Orchestration/Asa feature stays opt-in, reversible, and configurable."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "common/skills/asa/SKILL.md"
META = ROOT / "common/skills/asa/agents/openai.yaml"
HOST = ROOT / "common/hosts/codex.env"
HELPER = ROOT / "common/agents/asa_config.py"

skill = SKILL.read_text(encoding="utf-8")
assert "material architecture decision" in skill
assert "unresolved material architecture decision" in skill
assert "already fixed the decision" in skill
assert "merely because work is large" in skill
assert "one persistent architectural interlocutor" in skill
assert "automatic material-decision escalation" in skill
assert "explicit user dialogue/analysis" in skill
assert "Every Asa invocation, automatic or explicit, must be evidence-ready first." in skill
assert "normal Harr Workspace/tool-routing policy" in skill
assert "registered through the normal Harr Workspace flow" in skill
assert "must not invent, rank, compare, or choose architecture alternatives" in skill
assert "compact evidence handoff" in skill
assert "SAME Ein after Asa decides" in skill
assert "does not inherit Worker or Ein private history" in skill
assert "Root must not independently reread" in skill
assert "SAME Worker for narrowly missing facts" in skill
assert 'fork_turns: "all"' in skill
assert 'fork_turns: "none"' not in skill
assert "do not retransmit a second full root evidence packet" in skill
assert "do not assume she sees root turns that happened after the initial fork" in skill
assert "verified delta she has not already received" in skill
assert "new root-owned facts/material/constraints" in skill
assert 'task_name="asa"' in skill
assert 'agent_type="asa-architect"' in skill
assert 'followup_task(target="asa"' in skill
assert "requires Multi-Agent V2" in skill
assert "do not silently fall back to V1" in skill
assert "V1 cannot preserve both the full-history fork" in skill
assert "older contract under a different task name" in skill
assert "reuse that exact existing target" in skill
assert "normal cold-resume path for a persisted V2 child" in skill
assert "list_agents" in skill
assert "before spawning anything" in skill
assert "canonical target exists but cannot be resumed" in skill
assert "do not silently create a second Asa" in skill
assert "mode=architecture-decision" in skill
assert "mode=user-dialogue" in skill
assert "mode=explicit-analysis" in skill
assert "Wait for Asa's completion notification" in skill
assert "wait_agent" in skill
assert "never synthesize Asa's answer yourself" in skill
assert "exact question to resolve" in skill
assert "Include alternatives only when they were already supplied" in skill
assert "must not manufacture or evaluate alternatives before Asa" in skill
assert "chosen solution and rationale" in skill
assert "rejected alternatives" in skill
assert "invariants and risks" in skill
assert "unresolved questions" in skill
assert "existing implementation owner" in skill
assert "SAME owner" in skill
assert "Explicit invocation does not waive evidence preparation" in skill
assert "Evidence preparation may be a no-op" in skill
assert "root is a transparent router after evidence preparation" in skill
assert "Preserve the user's intent and relevant wording" in skill
assert "root must not answer for Asa" in skill
assert "Relay Asa's answer faithfully" in skill
assert "exact read/view operation" in skill
assert "must not broaden the task into repository discovery" in skill
assert "Discovery and evidence acquisition remain with the scope owner" in skill
assert "discovers a new material architecture decision" in skill
assert "exact escalation question for the user" in skill
assert "Root surfaces that question to the user" in skill
assert "Do not re-fork the parent history" in skill
assert "Prompt-cache reuse is opportunistic, not guaranteed." in skill
assert "gpt-6.2-sol" not in skill
assert "xhigh" not in skill.lower()

host = HOST.read_text(encoding="utf-8")
assert "normal Harr Workspace/tool-routing policy" in host
assert 'task_name="asa"' in host
assert 'agent_type="asa-architect"' in host
assert 'followup_task(target="asa")' in host
assert "one persistent architect child per root conversation" in host
assert "full inherited root history only at spawn time" in host
assert "verified new root-owned facts/material/constraints" in host
assert "compact handoff" in host
assert "Multi-Agent V2 tool surface" in host
assert "do not fall back to V1" in host
assert "pre-existing asa-architect" in host
assert "mode=architecture-decision" in host
assert "mode=user-dialogue" in host
assert "mode=explicit-analysis" in host
assert "Worker/Ein evidence" in host
assert "absence from list_agents is not proof" in host
assert "wait for the Asa completion notification" in host
assert "transparently routes the user request to the SAME Asa" in host
assert "faithfully relays the Asa answer instead of answering for Asa" in host
assert "does not perform the requested deep analysis first" in host
assert "without broadening into repository discovery" in host
assert "root asks the user before continuing the SAME Asa" in host
assert "explicit project path" not in host

opencode_host = (ROOT / "common/hosts/opencode.env").read_text(encoding="utf-8")
assert "OpenCode orchestration economy" in opencode_host
assert "persistent OpenCode subagent" in opencode_host
assert "sessionID" in opencode_host
assert "spawn ONCE per root conversation" in opencode_host
assert "mode=architecture-decision" in opencode_host
assert "mode=user-dialogue" in opencode_host
assert "mode=explicit-analysis" in opencode_host
assert "asa-architect" in opencode_host

meta = META.read_text(encoding="utf-8")
assert "allow_implicit_invocation: true" in meta

with tempfile.TemporaryDirectory(prefix="harr-asa-contract-") as raw:
    tmp = Path(raw)
    env = os.environ.copy()
    env["HARR_CONFIG_DIR"] = str(tmp / "config")
    env["CODEX_HOME"] = str(tmp / "codex")
    env["XDG_CONFIG_HOME"] = str(tmp / "config-home")

    def run(*args, check=True):
        return subprocess.run(
            [sys.executable, str(HELPER), *args],
            env=env, text=True, capture_output=True, check=check,
        )

    role = tmp / "codex/agents/asa-architect.toml"
    state_path = tmp / "config/asa.json"

    # Default is opt-out and sync must not install the role.
    status = run("status").stdout
    assert "Orchestration: disabled" in status
    assert run("enabled", check=False).returncode == 1
    run("sync")
    assert not role.exists()

    # Model/effort can be prepared while disabled without activating anything.
    run("configure", "--model", "gpt-6-luna", "--effort", "high")
    assert not role.exists()
    assert json.loads(state_path.read_text()) == {
        "enabled": False,
        "model": "gpt-6-luna",
        "effort": "high",
        "zcode_model": "account:zai-start-plan/GLM-5.3-Flash",
        "opencode_model": "openai/gpt-6.2-sol",
    }

    # Explicit enable + sync installs the configured role.
    run("enable")
    assert run("enabled", check=False).returncode == 0
    run("sync")
    parsed = tomllib.loads(role.read_text(encoding="utf-8"))
    assert role.read_text(encoding="utf-8").startswith("# harr-managed-agent-v1\n")
    assert parsed["name"] == "asa-architect"
    assert parsed["model"] == "gpt-6-luna"
    assert parsed["model_reasoning_effort"] == "high"
    assert parsed["skills"]["include_instructions"] is False
    assert "compact decision packets" not in parsed["description"]
    assert "persistent architect" in parsed["description"]
    assert "routed user dialogue" in parsed["description"]

    instructions = parsed["developer_instructions"]
    for needle in (
        "persistent architect-grade decision, bounded-analysis, and user-dialogue specialist",
        "Do not implement, edit, or spawn agents",
        "do not automatically receive later root turns",
        "authoritative deltas plus the current request",
        "Default architecture mode",
        "facts learned after your initial fork",
        "Worker or Ein compact evidence handoff",
        "Each routed request declares one mode",
        "mode=architecture-decision",
        "mode=user-dialogue",
        "mode=explicit-analysis",
        "Routed user-dialogue mode",
        "answer that user question directly",
        "Preserve continuity with your earlier decisions/analysis",
        "Explicit-analysis mode",
        "caller must still prepare the surrounding evidence and constraints",
        "must not perform the requested deep analysis first",
        "narrow exact Harr/LeanCTX read",
        "do not use shell, search, glob, or repository exploration",
        "Do not change Workspace authority",
        "caller owns discovery and evidence acquisition",
        "instead of inventing a design decision",
        "do not choose it; return the exact escalation question",
        "request the exact missing fact or material",
        "same persistent Asa context",
        "later routed user question",
    ):
        assert needle in instructions

    # Non-Harr role remains fail-closed unless an owning caller explicitly forces takeover.
    role.write_text('name = "external"\n', encoding="utf-8")
    failed = run("sync", check=False)
    assert failed.returncode != 0
    assert "refusing to overwrite non-Harr Asa role" in failed.stderr + failed.stdout
    run("sync", "--force")
    assert role.read_text(encoding="utf-8").startswith("# harr-managed-agent-v1\n")

    # The same sync installs the managed OpenCode subagent profile on its own model.
    opencode_agent = tmp / "config-home/opencode/agents/asa-architect.md"
    assert opencode_agent.exists()
    otext = opencode_agent.read_text(encoding="utf-8")
    assert otext.startswith("---\nname: asa-architect\n")
    assert "mode: subagent" in otext
    assert 'model: "openai/gpt-6.2-sol"' in otext
    assert "effect: deny" in otext and "action: read" in otext
    assert "<!-- harr-managed-agent-v1 -->" in otext
    assert "For OpenCode sessions" not in otext
    assert "for OpenCode sessions" in otext
    assert "persistent OpenCode subagent" not in otext
    assert "narrow exact Read" in otext
    run("configure", "--opencode-model", "new-provider/deepseek-v4-pro#high")
    assert json.loads(state_path.read_text())["opencode_model"] == "new-provider/deepseek-v4-pro#high"
    assert 'model: "new-provider/deepseek-v4-pro#high"' in opencode_agent.read_text(encoding="utf-8")
    invalid_opencode = run("configure", "--opencode-model", "missing-provider", check=False)
    assert invalid_opencode.returncode != 0
    assert "invalid Asa OpenCode model" in invalid_opencode.stderr + invalid_opencode.stdout

    # The same sync installs the managed ZCode Asa saved workflow.
    zcode_workflow = tmp / "zcode/workflows/asa.dwf.ts"
    env["HARR_ZCODE_HOME"] = str(tmp / "zcode")
    run("sync")
    assert zcode_workflow.exists()
    ztext = zcode_workflow.read_text(encoding="utf-8")
    assert ztext.startswith("/* zcode-workflow\n")
    # Loader-valid metadata: the name comes from the filename, the scope from the location.
    assert "name: asa" not in ztext
    assert "scope: global" not in ztext
    assert "whenToUse:" in ztext
    assert "root_session_id:" in ztext
    assert f'model("account:zai-start-plan/GLM-5.3-Flash")' in ztext
    assert "// harr-managed-agent-v1" in ztext
    assert "dedicated architect context" in ztext
    # The packet contract replaces the ReadSession protocol: workflow subagents
    # cannot read sessions in current ZCode hosts, so nothing may promise it.
    assert "ReadSession" not in ztext
    assert "continues the same context" in ztext
    assert "compact verified evidence packet" in ztext
    assert "Forbidden: session reading of any kind" in ztext
    assert "do not go get it yourself" in ztext
    assert "do not choose it; return the exact escalation question" in ztext
    # The persona model is declarative: the render must point at the fixed config
    # artifact, and the daemon shape must be present.
    assert "subagent_model" in ztext
    assert "pin the run once at CreateWorkflow" in ztext
    assert "asa.subagent_model" in ztext
    assert "hole<string>" in ztext
    assert "onDispatchFile" in ztext
    assert "FillWorkflowHole" in ztext
    # The same sync installs the managed ZCode agent definition.
    zcode_agent = tmp / "zcode/agents/asa-architect.md"
    assert zcode_agent.exists()
    atext = zcode_agent.read_text(encoding="utf-8")
    assert atext.startswith("---\nname: asa-architect\n")
    assert 'model: "account:zai-start-plan/GLM-5.3-Flash"' in atext
    # The high effort maps to the high ZCode thought level in the agent frontmatter.
    assert "thoughtLevel: high" in atext
    assert "tools: [Read]" in atext
    assert "<!-- harr-managed-agent-v1 -->" in atext
    assert "ReadSession" not in atext
    assert "continues the same context" in atext
    # The xhigh effort maps to the max ZCode thought level.
    run("configure", "--effort", "xhigh")
    run("sync")
    assert '"max"' in zcode_workflow.read_text(encoding="utf-8")
    assert "thoughtLevel: max" in zcode_agent.read_text(encoding="utf-8")
    # The fixed dispatch pin is a rendered config artifact: one verbatim line.
    pin = tmp / "config/asa.subagent_model"
    assert pin.read_text(encoding="utf-8") == "account:zai-start-plan/GLM-5.3-Flash$max\n"
    # The ZCode model can be configured independently while disabled or enabled.
    run("configure", "--zcode-model", "account:bigmodel-individual-coding-plan/GLM-5.3")
    assert 'model("account:bigmodel-individual-coding-plan/GLM-5.3")' in zcode_workflow.read_text(encoding="utf-8")
    assert 'model: "account:bigmodel-individual-coding-plan/GLM-5.3"' in zcode_agent.read_text(encoding="utf-8")
    assert pin.read_text(encoding="utf-8") == "account:bigmodel-individual-coding-plan/GLM-5.3$max\n"

    # Local ZCode provider metadata and the active chat rollout drive model discovery.
    provider_config = tmp / "zcode/v2/provider_config.json"
    provider_config.parent.mkdir(parents=True, exist_ok=True)
    provider_config.write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "config": {
                    "providerConfigRules": {
                        "providerRules": [
                            {
                                "providerId": "new-provider",
                                "providerName": "OpenCodeGo",
                                "config": {
                                    "personalModelIds": ["deepseek-v4.1-flash", "deepseek-v4-pro"],
                                    "modelOrder": ["deepseek-v4.1-flash", "deepseek-v4-pro"],
                                    "access": {"type": "api-key", "apiKey": "HARR_TEST_SECRET_NEVER_PRINT"},
                                },
                            },
                            {
                                "providerId": "deepseek",
                                "providerName": "DeepSeek",
                                "config": {"modelOrder": ["deepseek-flash", "deepseek-v4-pro"]},
                            },
                        ]
                    },
                    "modelConfigRules": {
                        "providerModelRules": [
                            {
                                "providerId": "new-provider",
                                "modelId": "deepseek-v4-pro",
                                "config": {"enabled": True},
                            }
                        ]
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    rollout = tmp / "zcode/cli/rollout/model-io-sess_test.jsonl"
    rollout.parent.mkdir(parents=True, exist_ok=True)
    rollout.write_text(
        json.dumps({"model": {"modelId": "deepseek-v4.1-flash", "providerId": "new-provider"}}) + "\n",
        encoding="utf-8",
    )
    listed = run("models")
    assert "Current chat model: new-provider/deepseek-v4.1-flash" in listed.stdout
    assert "new-provider/deepseek-v4-pro" in listed.stdout
    assert "deepseek/deepseek-v4-pro" in listed.stdout
    assert "[current chat]" in listed.stdout
    assert "[Asa]" in listed.stdout
    assert "HARR_TEST_SECRET_NEVER_PRINT" not in listed.stdout + listed.stderr
    bare_model = run("model")
    assert "Asa ZCode model: account:bigmodel-individual-coding-plan/GLM-5.3" in bare_model.stdout
    assert "Current provider: new-provider" in bare_model.stdout

    # Shorthand resolves in the current chat provider and rerenders every artifact.
    switched = run("model", "deepseek 4 pro")
    assert (
        "switched: account:bigmodel-individual-coding-plan/GLM-5.3 -> new-provider/deepseek-v4-pro"
        in switched.stdout
    )
    assert "restart the ZCode session to refresh the cached asa-architect model" in switched.stdout
    state = json.loads(state_path.read_text())
    assert state["zcode_model"] == "new-provider/deepseek-v4-pro"
    assert state["recent_zcode_models"] == ["account:bigmodel-individual-coding-plan/GLM-5.3"]
    assert 'model("new-provider/deepseek-v4-pro")' in zcode_workflow.read_text(encoding="utf-8")
    assert 'model: "new-provider/deepseek-v4-pro"' in zcode_agent.read_text(encoding="utf-8")
    assert pin.read_text(encoding="utf-8") == "new-provider/deepseek-v4-pro$max\n"
    listed = run("models")
    assert "new-provider/deepseek-v4-pro (OpenCodeGo) [Asa]" in listed.stdout
    assert "account:bigmodel-individual-coding-plan/GLM-5.3 [recent Asa]" in listed.stdout

    # Current-provider preference keeps "pro" in new-provider despite deepseek/deepseek-v4-pro.
    run("model", "pro")
    assert json.loads(state_path.read_text())["zcode_model"] == "new-provider/deepseek-v4-pro"

    # Ambiguous queries fail closed and list candidates.
    ambiguous = run("model", "deepseek", check=False)
    assert ambiguous.returncode != 0
    assert "ambiguous in current provider 'new-provider'" in ambiguous.stderr + ambiguous.stdout
    assert "new-provider/deepseek-v4.1-flash" in ambiguous.stderr + ambiguous.stdout
    assert json.loads(state_path.read_text())["zcode_model"] == "new-provider/deepseek-v4-pro"

    missing = run("model", "no-such-model", check=False)
    assert missing.returncode != 0
    assert "no model matching 'no-such-model'" in missing.stderr + missing.stdout

    # --provider and an explicit full id both work; effort updates rerender thoughtLevel/pin.
    run("model", "deepseek-v4-pro", "--provider", "deepseek")
    assert json.loads(state_path.read_text())["zcode_model"] == "deepseek/deepseek-v4-pro"
    assert pin.read_text(encoding="utf-8") == "deepseek/deepseek-v4-pro$max\n"
    run("model", "deepseek/deepseek-flash")  # cross-provider fallback when current provider has no match
    assert json.loads(state_path.read_text())["zcode_model"] == "deepseek/deepseek-flash"
    run("model", "GLM 5.3")  # recent Asa history lets the previous model be restored by query
    assert json.loads(state_path.read_text())["zcode_model"] == "account:bigmodel-individual-coding-plan/GLM-5.3"
    run("model", "deepseek/deepseek-flash", "--effort", "high")
    assert json.loads(state_path.read_text())["effort"] == "high"
    assert pin.read_text(encoding="utf-8") == "deepseek/deepseek-flash$high\n"
    assert "thoughtLevel: high" in zcode_agent.read_text(encoding="utf-8")

    # Restore the pre-switch state expected by the remaining contract checks.
    run("model", "account:bigmodel-individual-coding-plan/GLM-5.3", "--effort", "xhigh")
    assert json.loads(state_path.read_text())["effort"] == "xhigh"
    assert pin.read_text(encoding="utf-8") == "account:bigmodel-individual-coding-plan/GLM-5.3$max\n"

    # The ZCode skill variant is versioned in the repo and deployed per-host:
    # agents.sh installs SKILL.zcode.md as the zcode host's SKILL.md.
    stext = (ROOT / "common/skills/asa/SKILL.zcode.md").read_text(encoding="utf-8")
    assert "harr-managed-skill-v1" in stext
    assert "mode=architecture-decision" in stext
    assert "compact verified evidence packet" in stext
    assert "report that ZCode Asa orchestration requires it" in stext
    assert "send `/workflow`" in stext
    assert "User consent is required for material decisions" in stext
    assert "ReadSession" not in stext
    # Every dispatch must pin the model: the host ignores the persona model in the
    # dwf script and falls back to the run-level (session) model without it.
    assert "MUST pin the model" in stext
    assert "subagent_model" in stext
    assert "never dispatch on the default" in stext
    assert "FillWorkflowHole" in stext
    assert "session-bound" in stext
    assert "harr agents asa model" in stext
    # The primary path is the native subagent: spawn once, continue via SendMessage.
    assert "SendMessage" in stext
    assert "spawned ONCE per session" in stext
    assert "frontmatter" in stext
    # The pin comes from the fixed config artifact, never composed by hand.
    assert "asa.subagent_model" in stext
    assert "verbatim" in stext
    assert "fixed config artifact" in stext
    assert "SKILL.${agent}.md" in (ROOT / "common/shell/agents.sh").read_text(encoding="utf-8")
    otext = (ROOT / "common/skills/asa/SKILL.opencode.md").read_text(encoding="utf-8")
    assert "harr-managed-skill-v1" in otext
    assert "`subagent`" in otext
    assert "sessionID" in otext
    assert "opencode_model" in otext
    assert "asa-architect" in otext
    assert "mode=architecture-decision" in otext
    assert "mode=user-dialogue" in otext
    assert "mode=explicit-analysis" in otext
    assert "compact verified evidence packet" in otext
    assert "never override the model per call" in otext
    assert "spawn a speculative replacement Asa" in otext
    assert "persistent OpenCode subagent" in otext
    assert "spawn_agent" not in otext and "fork_turns" not in otext
    assert "SendMessage" not in otext
    # The host gaps behind the interim packet contract are tracked as requirements.
    ftext = (ROOT / "docs/zcode-host-feature-requests.md").read_text(encoding="utf-8")
    assert "read-only session tools" in ftext
    assert "persistence semantics for workflow subagents" in ftext
    assert "persona model" in ftext

    # Non-Harr ZCode workflow remains fail-closed unless an owning caller forces takeover.
    zcode_workflow.write_text("// external\n", encoding="utf-8")
    failed = run("sync", check=False)
    assert failed.returncode != 0
    assert "refusing to overwrite non-Harr Asa workflow" in failed.stderr + failed.stdout
    run("sync", "--force")
    assert "// harr-managed-agent-v1" in zcode_workflow.read_text(encoding="utf-8")

    # Non-Harr ZCode agent definition remains fail-closed unless an owning caller forces takeover.
    zcode_agent.write_text("---\nname: external\n---\n", encoding="utf-8")
    failed = run("sync", check=False)
    assert failed.returncode != 0
    assert "refusing to overwrite non-Harr Asa agent" in failed.stderr + failed.stdout
    run("sync", "--force")
    assert "<!-- harr-managed-agent-v1 -->" in zcode_agent.read_text(encoding="utf-8")

    # Non-Harr OpenCode agent profile remains fail-closed unless an owning caller forces takeover.
    opencode_agent.write_text("---\nname: external\n---\n", encoding="utf-8")
    failed = run("sync", check=False)
    assert failed.returncode != 0
    assert "refusing to overwrite non-Harr Asa agent" in failed.stderr + failed.stdout
    run("sync", "--force")
    assert "<!-- harr-managed-agent-v1 -->" in opencode_agent.read_text(encoding="utf-8")

    # Explicit disable removes only the Harr-managed role/workflow and remains disabled after sync.
    run("disable")
    run("sync")
    assert not role.exists()
    assert not zcode_workflow.exists()
    assert not zcode_agent.exists()
    assert not opencode_agent.exists()
    status = run("status").stdout
    assert "Orchestration: disabled" in status
    assert "Asa model: gpt-6-luna" in status
    assert "Asa effort: xhigh" in status
    assert "Asa OpenCode model: new-provider/deepseek-v4-pro#high" in status
    assert "ZCode workflow: missing" in status
    assert "ZCode agent: missing" in status
    assert "OpenCode agent: missing" in status
    assert run("enabled", check=False).returncode == 1

print("Orchestration/Asa opt-in contract: PASS")
