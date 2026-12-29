#!/usr/bin/env python3
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from common.agents.harness_config import is_enabled as agent_harness_enabled

MCP_TOOL_TIMEOUT_MS = 1900000
MIN_OPENCODE_VERSION = (2, 2, 0)
OPENCODE_PLUGIN_DIRNAME = "opencode-workspace-plugin"
DEFAULT_PLUGIN_OPTIONS = {"strictWorkspaceAccess": False, "pollIntervalMs": 30000, "nativeBridge": "write"}


def default_harr_bin() -> str:
    """Path to the harr CLI the OpenCode bridge invokes for `harr workspace sync`."""
    explicit = os.environ.get("HARR_CLI_COMMAND")
    if explicit:
        return explicit
    found = shutil.which("harr")
    if found:
        return found
    return "harr" if os.name == "nt" else "/usr/bin/harr"


def default_leanctx_command() -> Path:
    explicit = os.environ.get("HARR_LEANCTX_COMMAND")
    if explicit:
        return Path(explicit).expanduser()
    if os.name == "nt":
        local = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        return local / "Harr" / "bin" / "lean-ctx.cmd"
    return Path.home() / ".local" / "bin" / "lean-ctx"


XDG_CONFIG_HOME = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
OPENCODE_DIR = XDG_CONFIG_HOME / "opencode"
JSONC = OPENCODE_DIR / "opencode.jsonc"
JSON = OPENCODE_DIR / "opencode.json"
LEANCTX = default_leanctx_command()

OLD_AGENTS = {
    "flow", "wf-design", "wf-build", "reviewer", "explorer", "git", "codegraph",
    "lean-ctx", "lean-ctx-edit", "lean-ctx-shell", "lean-ctx-git",
}
OLD_COMMANDS = {"build-log.md", "build-ok.md", "quick.md", "review.md", "safe.md", "validate.md"}
OLD_TOOL_KEYS = {"bash", "grep", "read", "edit", "write", "glob", "lean-ctx_*", "ctx_*", "codegraph_*"}
OLD_PERMISSION_KEYS = OLD_TOOL_KEYS | {"task", "git_*"}


def strip_jsonc(text: str) -> str:
    out: list[str] = []
    i = 0
    in_string = False
    escaped = False
    while i < len(text):
        ch = text[i]
        nxt = text[i + 1] if i + 1 < len(text) else ""
        if in_string:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
            continue
        if ch == "/" and nxt == "/":
            i += 2
            while i < len(text) and text[i] not in "\r\n":
                i += 1
            continue
        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < len(text) and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1

    cleaned = "".join(out)
    result: list[str] = []
    in_string = False
    escaped = False
    i = 0
    while i < len(cleaned):
        ch = cleaned[i]
        if in_string:
            result.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            result.append(ch)
            i += 1
            continue
        if ch == ",":
            j = i + 1
            while j < len(cleaned) and cleaned[j].isspace():
                j += 1
            if j < len(cleaned) and cleaned[j] in "}]":
                i += 1
                continue
        result.append(ch)
        i += 1
    return "".join(result)


def load_active() -> dict[str, Any]:
    source = JSONC if JSONC.exists() else JSON if JSON.exists() else None
    if source is None or not source.read_text(encoding="utf-8").strip():
        return {}
    raw = source.read_text(encoding="utf-8-sig")
    try:
        value = json.loads(strip_jsonc(raw))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"cannot parse OpenCode config {source}: {exc}") from exc
    if not isinstance(value, dict):
        raise RuntimeError(f"OpenCode config must be an object: {source}")
    return value


def clean_mapping(config: dict[str, Any], key: str, owned: set[str]) -> None:
    value = config.get(key)
    if not isinstance(value, dict):
        return
    for owned_key in owned:
        value.pop(owned_key, None)
    if not value:
        config.pop(key, None)


def expected_leanctx_entry() -> dict[str, Any]:
    launcher = Path(__file__).with_name("leanctx-mcp-host.py")
    return {
        "type": "local",
        "command": [sys.executable, str(launcher), "opencode", str(LEANCTX)],
        "enabled": True,
        "timeout": MCP_TOOL_TIMEOUT_MS,
    }


def workspace_server_path() -> Path:
    return Path(__file__).resolve().parents[1] / "mcp" / "workspace_control" / "server.py"


def plugin_dir() -> Path:
    return Path(__file__).resolve().parent / OPENCODE_PLUGIN_DIRNAME


def plugin_manifest_status() -> dict[str, Any]:
    directory = plugin_dir()
    package_file = directory / "package.json"
    if not package_file.is_file():
        return {"ok": False, "reason": "missing-plugin-package", "path": str(directory)}
    try:
        package = json.loads(package_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"ok": False, "reason": "invalid-plugin-package", "path": str(directory)}
    exports = package.get("exports") if isinstance(package, dict) else None
    if not isinstance(exports, dict):
        return {"ok": False, "reason": "missing-plugin-exports", "path": str(directory)}
    server_entry = exports.get(".")
    rpc_entry = exports.get("./rpc")
    if not isinstance(server_entry, str) or not (directory / server_entry).is_file():
        return {"ok": False, "reason": "missing-plugin-server-entry", "path": str(directory)}
    if not isinstance(rpc_entry, str) or not (directory / rpc_entry).is_file():
        return {"ok": False, "reason": "missing-plugin-rpc-export", "path": str(directory)}
    return {"ok": True, "reason": "ready", "path": str(directory)}


def opencode_version() -> tuple[tuple[int, int, int] | None, str]:
    command = os.environ.get("HARR_OPENCODE_COMMAND") or shutil.which("opencode")
    if not command:
        return None, "missing-opencode-binary"
    try:
        result = subprocess.run(
            [command, "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=10,
            check=False,
        )
    except FileNotFoundError:
        return None, "missing-opencode-binary"
    except (OSError, subprocess.SubprocessError):
        return None, "opencode-version-failed"
    if result.returncode != 0:
        return None, "opencode-version-failed"
    match = re.search(r"(\d+)\.(\d+)\.(\d+)", f"{result.stdout}\n{result.stderr}")
    if not match:
        return None, "unparseable-opencode-version"
    version = tuple(int(part) for part in match.groups())
    return version, ".".join(str(part) for part in version)


def plugin_support() -> dict[str, Any]:
    manifest = plugin_manifest_status()
    if not manifest["ok"]:
        return {"supported": False, "reason": manifest["reason"], "version": None}
    version, version_text = opencode_version()
    if version is None:
        return {"supported": False, "reason": version_text, "version": None}
    if version < MIN_OPENCODE_VERSION:
        return {"supported": False, "reason": f"opencode-version-too-old:{version_text}", "version": version_text}
    return {"supported": True, "reason": "supported", "version": version_text}


def plugin_entry_package(entry: Any) -> str | None:
    if isinstance(entry, str):
        return entry
    if isinstance(entry, dict) and isinstance(entry.get("package"), str):
        return entry["package"]
    return None


def is_managed_plugin_entry(entry: Any) -> bool:
    return plugin_entry_package(entry) == str(plugin_dir())


def normalize_plugins_config(config: dict[str, Any]) -> list[Any]:
    value = config.get("plugins")
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return list(value)
    raise RuntimeError("OpenCode config plugins must be an array or string")


def managed_plugin_entry(existing: Any = None) -> dict[str, Any]:
    options = dict(DEFAULT_PLUGIN_OPTIONS)
    if isinstance(existing, dict) and isinstance(existing.get("options"), dict):
        options.update(existing["options"])
    # The bridge spawns the harr CLI for write-mode syncs; keep the binary
    # path current on every apply while honoring an explicit env override.
    options["harrBin"] = default_harr_bin()
    return {"package": str(plugin_dir()), "options": options}


def apply_managed_plugin(config: dict[str, Any], include: bool) -> None:
    plugins = normalize_plugins_config(config)
    first_index = next((index for index, entry in enumerate(plugins) if is_managed_plugin_entry(entry)), None)
    existing = plugins[first_index] if first_index is not None else None
    plugins = [entry for entry in plugins if not is_managed_plugin_entry(entry)]
    if include:
        entry = managed_plugin_entry(existing)
        if first_index is not None and first_index <= len(plugins):
            plugins.insert(first_index, entry)
        else:
            plugins.append(entry)
    if plugins:
        config["plugins"] = plugins
    else:
        config.pop("plugins", None)


def managed_plugin_options_valid(entry: Any) -> bool:
    if not isinstance(entry, dict) or not is_managed_plugin_entry(entry):
        return False
    options = entry.get("options")
    if not isinstance(options, dict):
        return False
    if "strictWorkspaceAccess" in options and not isinstance(options["strictWorkspaceAccess"], bool):
        return False
    if "pollIntervalMs" in options and (
        not isinstance(options["pollIntervalMs"], int) or isinstance(options["pollIntervalMs"], bool) or options["pollIntervalMs"] <= 0
    ):
        return False
    if "nativeBridge" in options and options["nativeBridge"] not in ("observe", "write", "disabled"):
        return False
    if "harrBin" in options and (not isinstance(options["harrBin"], str) or not options["harrBin"].strip()):
        return False
    return True


def workspace_control_enabled() -> bool:
    if not agent_harness_enabled():
        return False
    platform = os.environ.get("HARR_PLATFORM")
    return platform == "linux" if platform else sys.platform.startswith("linux")


def expected_workspace_entry() -> dict[str, Any]:
    return {"type": "local", "command": [sys.executable, str(workspace_server_path())], "enabled": True, "timeout": 60000}


def build_harr_config(current: dict[str, Any], *, plugin_include: bool | None = None) -> dict[str, Any]:
    config = dict(current)
    plugins = config.get("plugin")
    if isinstance(plugins, str):
        plugins = [plugins]
    if isinstance(plugins, list):
        plugins = [p for p in plugins if str(p).strip() != "opencode-mcp-triage"]
        if plugins:
            config["plugin"] = plugins
        else:
            config.pop("plugin", None)

    agents = config.get("agent")
    if isinstance(agents, dict):
        for name in OLD_AGENTS:
            agents.pop(name, None)
        if not agents:
            config.pop("agent", None)

    if config.get("default_agent") == "flow":
        config.pop("default_agent", None)
    if config.get("subagent_depth") == 2:
        config.pop("subagent_depth", None)

    clean_mapping(config, "tools", OLD_TOOL_KEYS)
    clean_mapping(config, "permission", OLD_PERMISSION_KEYS)

    mcp = config.get("mcp")
    mcp = dict(mcp) if isinstance(mcp, dict) else {}
    mcp.pop("codegraph", None)
    mcp.pop("gitlab", None)
    mcp["lean-ctx"] = expected_leanctx_entry()
    if workspace_control_enabled():
        mcp["harr-workspace"] = expected_workspace_entry()
    else:
        mcp.pop("harr-workspace", None)
    config["mcp"] = mcp
    if plugin_include is None:
        plugin_include = workspace_control_enabled() and plugin_support()["supported"]
    apply_managed_plugin(config, bool(plugin_include))
    config.setdefault("$schema", "https://opencode.ai/config.json")
    return config


def apply() -> None:
    support = plugin_support()
    include_plugin = workspace_control_enabled() and support["supported"]
    config = build_harr_config(load_active(), plugin_include=include_plugin)
    OPENCODE_DIR.mkdir(parents=True, exist_ok=True)
    JSONC.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if JSON.exists():
        JSON.unlink()
    command_dir = OPENCODE_DIR / "commands"
    for name in OLD_COMMANDS:
        path = command_dir / name
        if path.exists() or path.is_symlink():
            path.unlink()
    print(f"Applied Harr OpenCode global harness config: {JSONC}")


def uninstall_plugin() -> None:
    if not JSONC.exists() and not JSON.exists():
        print("No OpenCode config to clean")
        return
    config = load_active()
    apply_managed_plugin(config, False)
    OPENCODE_DIR.mkdir(parents=True, exist_ok=True)
    JSONC.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if JSON.exists():
        JSON.unlink()
    print(f"Removed Harr OpenCode workspace plugin entry from {JSONC}")


def status() -> int:
    try:
        config = load_active()
    except Exception as exc:
        print(f"opencode-config\tinvalid\t{exc}")
        return 2

    problems: list[str] = []
    agents = config.get("agent")
    if isinstance(agents, dict):
        present = sorted(OLD_AGENTS.intersection(agents))
        if present:
            problems.append("legacy-agents=" + ",".join(present))
    plugins = config.get("plugin")
    if isinstance(plugins, str):
        plugins = [plugins]
    if isinstance(plugins, list) and "opencode-mcp-triage" in plugins:
        problems.append("legacy-triage-plugin")

    support = plugin_support()
    try:
        plugin_entries = [entry for entry in normalize_plugins_config(config) if is_managed_plugin_entry(entry)]
    except RuntimeError:
        plugin_entries = []
        problems.append("plugins-invalid")
    if workspace_control_enabled():
        if support["supported"]:
            if not plugin_entries:
                problems.append("opencode-workspace-plugin-missing")
            elif len(plugin_entries) != 1 or not managed_plugin_options_valid(plugin_entries[0]):
                problems.append("opencode-workspace-plugin-stale")
        elif plugin_entries:
            problems.append("opencode-workspace-plugin-unexpected")
    elif plugin_entries:
        problems.append("opencode-workspace-plugin-unexpected")

    mcp = config.get("mcp")
    if not isinstance(mcp, dict):
        problems.append("lean-ctx-missing")
    else:
        if mcp.get("lean-ctx") != expected_leanctx_entry():
            problems.append("lean-ctx-stale")
        if workspace_control_enabled():
            if mcp.get("harr-workspace") != expected_workspace_entry():
                problems.append("harr-workspace-stale")
        elif "harr-workspace" in mcp:
            problems.append("harr-workspace-unexpected")
        if "codegraph" in mcp:
            problems.append("direct-codegraph-present")
        if "gitlab" in mcp:
            problems.append("direct-gitlab-present")

    if problems:
        print("opencode-config\tstale\t" + ";".join(problems))
        return 1
    if workspace_control_enabled() and support["supported"]:
        plugin_detail = "plugin=managed"
    elif workspace_control_enabled():
        plugin_detail = f"plugin=skipped:{support['reason']}"
    else:
        plugin_detail = "plugin=disabled"
    config_path = JSONC if JSONC.exists() else JSON
    print(f"opencode-config\tmanaged\t{config_path}\t{plugin_detail}")
    return 0


def main() -> int:
    command = sys.argv[1] if len(sys.argv) > 1 else "status"
    if command == "apply":
        apply()
        return 0
    if command == "uninstall":
        uninstall_plugin()
        return 0
    if command == "status":
        return status()
    print("usage: opencode-config.py {apply|status|uninstall}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1)
