#!/usr/bin/env python3
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "common" / "hosts" / "opencode-config.py"
PLUGIN_DIR = ROOT / "common" / "hosts" / "opencode-workspace-plugin"


def run_helper(env, *args):
    return subprocess.run(
        [sys.executable, str(HELPER), *args],
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=30,
        check=False,
    )


def read_config(path):
    return json.loads(path.read_text(encoding="utf-8"))


def managed_entries(config):
    return [
        entry for entry in config.get("plugins", [])
        if (isinstance(entry, str) and entry == str(PLUGIN_DIR))
        or (isinstance(entry, dict) and entry.get("package") == str(PLUGIN_DIR))
    ]


with tempfile.TemporaryDirectory(prefix="harr-opencode-config-plugin-") as td:
    base = Path(td)
    home = base / "home"
    config_home = home / ".config"
    opencode_dir = config_home / "opencode"
    opencode_dir.mkdir(parents=True)
    config_path = opencode_dir / "opencode.jsonc"

    current_version = base / "version.txt"
    current_version.write_text("2.2.0\n")
    fake_bin = base / "bin"
    fake_bin.mkdir()
    fake_opencode = fake_bin / "opencode"
    fake_opencode.write_text(
        "#!/bin/sh\n"
        f"cat {current_version}\n"
    )
    fake_opencode.chmod(0o755)

    env = {
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(config_home),
        "XDG_STATE_HOME": str(home / ".local" / "state"),
        "HARR_OPENCODE_COMMAND": str(fake_opencode),
        "PATH": os.environ.get("PATH", ""),
    }
    env["HARR_CONFIG_DIR"] = str(config_home / "harr")

    config_path.write_text(json.dumps({
        "$schema": "https://opencode.ai/config.json",
        "plugin": ["external-plugin", "opencode-mcp-triage"],
        "plugins": ["user-plugin", {"package": "other-plugin", "options": {"keep": True}}],
        "provider": {"external-provider": {"api": "keep"}},
        "tools": {"bash": False, "read": False, "external_tool": True},
        "permission": {"task": "allow", "bash": "deny", "external_perm": "allow"},
        "mcp": {
            "lean-ctx": {"type": "local", "command": ["old"]},
            "harr-workspace": {"old": True},
            "external-mcp": {"url": "https://example.invalid/mcp"},
        },
        "references": {"user-ref": {"path": "/tmp/user-reference"}},
        "agent": {"flow": {"description": "old"}, "custom-agent": {"description": "keep"}},
        "default_agent": "flow",
        "subagent_depth": 2,
    }, indent=2) + "\n", encoding="utf-8")
    (opencode_dir / "opencode.json").write_text("{}\n", encoding="utf-8")

    applied = run_helper(env, "apply")
    assert applied.returncode == 0, (applied.stdout, applied.stderr)
    cfg = read_config(config_path)
    assert not (opencode_dir / "opencode.json").exists()
    assert cfg["provider"]["external-provider"]["api"] == "keep"
    assert "external-plugin" in cfg["plugin"] and "opencode-mcp-triage" not in cfg["plugin"]
    assert "user-plugin" in cfg["plugins"]
    assert {"package": "other-plugin", "options": {"keep": True}} in cfg["plugins"]
    managed = managed_entries(cfg)
    assert len(managed) == 1, managed
    assert managed[0]["package"] == str(PLUGIN_DIR)
    expected_harr_bin = shutil.which("harr") or ("harr" if os.name == "nt" else "/usr/bin/harr")
    assert managed[0]["options"] == {
        "strictWorkspaceAccess": False,
        "pollIntervalMs": 30000,
        "nativeBridge": "write",
        "harrBin": expected_harr_bin,
    }, managed[0]["options"]
    assert cfg["tools"] == {"external_tool": True}
    assert cfg["permission"] == {"external_perm": "allow"}
    assert cfg["mcp"]["external-mcp"] == {"url": "https://example.invalid/mcp"}
    assert cfg["mcp"]["harr-workspace"]["enabled"] is True
    assert cfg["references"] == {"user-ref": {"path": "/tmp/user-reference"}}
    assert cfg["agent"] == {"custom-agent": {"description": "keep"}}
    assert "default_agent" not in cfg and "subagent_depth" not in cfg

    status = run_helper(env, "status")
    assert status.returncode == 0, (status.stdout, status.stderr)
    assert "opencode-config\tmanaged" in status.stdout and "plugin=managed" in status.stdout

    # Idempotent repeated apply.
    first = json.loads(config_path.read_text())
    again = run_helper(env, "apply")
    assert again.returncode == 0
    assert read_config(config_path) == first

    # Preserve user-edited plugin options across apply.
    edited = read_config(config_path)
    for entry in edited["plugins"]:
        if isinstance(entry, dict) and entry.get("package") == str(PLUGIN_DIR):
            entry["options"]["strictWorkspaceAccess"] = True
            entry["options"]["pollIntervalMs"] = 5000
    config_path.write_text(json.dumps(edited, indent=2) + "\n")
    assert run_helper(env, "apply").returncode == 0
    preserved = managed_entries(read_config(config_path))[0]
    assert preserved["options"] == {
        "strictWorkspaceAccess": True,
        "pollIntervalMs": 5000,
        "nativeBridge": "write",
        "harrBin": expected_harr_bin,
    }

    # Uninstall removes only the managed plugin entry.
    uninstalled = run_helper(env, "uninstall")
    assert uninstalled.returncode == 0
    after_uninstall = read_config(config_path)
    assert managed_entries(after_uninstall) == []
    assert "user-plugin" in after_uninstall["plugins"]
    assert {"package": "other-plugin", "options": {"keep": True}} in after_uninstall["plugins"]
    assert after_uninstall["references"] == {"user-ref": {"path": "/tmp/user-reference"}}

    # Re-apply and then disable the agent harness: managed entry is removed.
    assert run_helper(env, "apply").returncode == 0
    harness_path = config_home / "harr" / "agent-harness.json"
    harness_path.parent.mkdir(parents=True, exist_ok=True)
    harness_path.write_text('{"enabled": false}\n')
    assert run_helper(env, "apply").returncode == 0
    disabled_cfg = read_config(config_path)
    assert managed_entries(disabled_cfg) == []
    disabled_status = run_helper(env, "status")
    assert disabled_status.returncode == 0
    assert "plugin=disabled" in disabled_status.stdout
    harness_path.write_text('{"enabled": true}\n')

    # Unsupported old OpenCode version skips the plugin entry and reports a reason.
    assert run_helper(env, "apply").returncode == 0
    current_version.write_text("1.9.0\n")
    assert run_helper(env, "apply").returncode == 0
    assert managed_entries(read_config(config_path)) == []
    old_status = run_helper(env, "status")
    assert old_status.returncode == 0, (old_status.stdout, old_status.stderr)
    assert "plugin=skipped:opencode-version-too-old:1.9.0" in old_status.stdout, (old_status.returncode, old_status.stdout, old_status.stderr)

    # Missing OpenCode binary skips too.
    current_version.write_text("2.2.0\n")
    missing_env = dict(env)
    missing_env["HARR_OPENCODE_COMMAND"] = str(base / "does-not-exist")
    assert run_helper(missing_env, "apply").returncode == 0
    assert managed_entries(read_config(config_path)) == []
    missing_status = run_helper(missing_env, "status")
    assert missing_status.returncode == 0
    assert "plugin=skipped:missing-opencode-binary" in missing_status.stdout

    # Plugins string form is normalized without losing the user entry.
    config_path.write_text(json.dumps({"plugins": "solo-user-plugin", "mcp": {}}, indent=2) + "\n")
    assert run_helper(env, "apply").returncode == 0
    string_form = read_config(config_path)
    assert string_form["plugins"][0] == "solo-user-plugin"
    assert len(managed_entries(string_form)) == 1

    # Malformed JSON: apply must fail without overwriting the original file.
    config_path.write_text("{ broken json\n")
    broken_before = config_path.read_text()
    broken = run_helper(env, "apply")
    assert broken.returncode != 0
    assert config_path.read_text() == broken_before
    invalid_status = run_helper(env, "status")
    assert invalid_status.returncode == 2
    assert "opencode-config\tinvalid" in invalid_status.stdout

    # Invalid plugins type: fail without overwriting.
    config_path.write_text(json.dumps({"plugins": 42}, indent=2) + "\n")
    invalid_plugins_before = config_path.read_text()
    invalid_plugins = run_helper(env, "apply")
    assert invalid_plugins.returncode != 0
    assert config_path.read_text() == invalid_plugins_before

print("PASS: OpenCode config managed plugin apply/status/uninstall/preserve/skip")
