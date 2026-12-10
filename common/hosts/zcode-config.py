#!/usr/bin/env python3
"""Harr host helper: manage the LeanCTX MCP registration in the global ZCode config.

Harr owns only the `mcp.servers["lean-ctx"]` entry of `~/.zcode/cli/config.json`.
Every other key (plugins, hooks, unrelated servers) is preserved untouched.
The ZCode policy keeps Harr MCP calls minimal, so unlike Codex/OpenCode no other
Harr MCP is registered for ZCode: CodeGraph and the enabled service MCPs are
reached through the LeanCTX gateway (`mcp__lean-ctx__ctx_tools`), and Workspace
authority uses the `harr workspace` CLI through the native shell.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path
from typing import Any

SERVER_NAME = "lean-ctx"

# Native-Bash guard (PreToolUse hook). Enabled by default; HARR_BASH_GUARD=0 disables it.
BASH_GUARD_HOOK_SOURCE = Path(__file__).with_name("zcode-bash-guard-hook.py")
BASH_GUARD_RELPATH = Path("harr") / "bash-guard.py"
BASH_GUARD_MATCHER = "^Bash$"
BASH_GUARD_COMMAND = '"{python}" -I "{script}"; rc=$?; [ "$rc" -eq 77 ] && exit 2; exit 0'
BASH_GUARD_BACKUP = "config.json.harr-bak"


def bash_guard_enabled() -> bool:
    return os.environ.get("HARR_BASH_GUARD", "1") != "0"


def bash_guard_script(zcode_home: Path) -> Path:
    return zcode_home / BASH_GUARD_RELPATH


def _is_our_hook(hook: Any, script: Path) -> bool:
    return isinstance(hook, dict) and str(script) in str(hook.get("command", ""))


def _strip_our_hooks(entries: Any, script: Path) -> list[Any]:
    kept: list[Any] = []
    for entry in entries if isinstance(entries, list) else []:
        if isinstance(entry, dict) and isinstance(entry.get("hooks"), list):
            inner = [h for h in entry["hooks"] if not _is_our_hook(h, script)]
            if not inner:
                continue
            if len(inner) != len(entry["hooks"]):
                entry = dict(entry, hooks=inner)
        kept.append(entry)
    return kept


def upsert_bash_guard(config: dict[str, Any], zcode_home: Path) -> None:
    """Add/refresh the managed PreToolUse hook entry; foreign hooks are preserved."""
    script = bash_guard_script(zcode_home)
    hooks = config.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        config["hooks"] = hooks = {}
    events = hooks.setdefault("events", {})
    if not isinstance(events, dict):
        hooks["events"] = events = {}
    pre = events.get("PreToolUse")
    entry = {
        "matcher": BASH_GUARD_MATCHER,
        "hooks": [
            {
                "type": "command",
                "command": BASH_GUARD_COMMAND.format(python=sys.executable, script=script),
            }
        ],
    }
    events["PreToolUse"] = _strip_our_hooks(pre, script) + [entry]
    hooks["enabled"] = True


def remove_bash_guard(config: dict[str, Any], zcode_home: Path) -> bool:
    """Remove the managed hook entry; other hooks and `hooks.enabled` are untouched."""
    script = bash_guard_script(zcode_home)
    hooks = config.get("hooks")
    events = hooks.get("events") if isinstance(hooks, dict) else None
    pre = events.get("PreToolUse") if isinstance(events, dict) else None
    if not isinstance(pre, list):
        return False
    kept = _strip_our_hooks(pre, script)
    if kept == pre:
        return False
    events["PreToolUse"] = kept
    return True


def install_bash_guard(zcode_home: Path) -> None:
    script = bash_guard_script(zcode_home)
    script.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(BASH_GUARD_HOOK_SOURCE, script)
    config_path = CONFIG
    if config_path.exists():
        backup = config_path.with_name(BASH_GUARD_BACKUP)
        if not backup.exists():
            shutil.copy2(config_path, backup)
    config = load_config()
    upsert_bash_guard(config, zcode_home)
    write_config(config)


def uninstall_bash_guard(zcode_home: Path) -> None:
    if CONFIG.exists():
        config = load_config()
        if remove_bash_guard(config, zcode_home):
            write_config(config)
    try:
        bash_guard_script(zcode_home).unlink()
    except FileNotFoundError:
        pass


def bash_guard_state(zcode_home: Path) -> str:
    script = bash_guard_script(zcode_home)
    if not bash_guard_enabled():
        return "disabled"
    if not script.exists():
        return "missing"
    config = load_config()
    hooks = config.get("hooks")
    events = hooks.get("events") if isinstance(hooks, dict) else None
    pre = events.get("PreToolUse") if isinstance(events, dict) else None
    if isinstance(pre, list) and any(
        isinstance(e, dict)
        and e.get("matcher") == BASH_GUARD_MATCHER
        and isinstance(e.get("hooks"), list)
        and any(_is_our_hook(h, script) for h in e["hooks"])
        for e in pre
    ) and isinstance(hooks, dict) and hooks.get("enabled") is True:
        return "managed"
    return "missing"


def default_leanctx_command() -> Path:
    explicit = os.environ.get("HARR_LEANCTX_COMMAND")
    if explicit:
        return Path(explicit).expanduser()
    if os.name == "nt":
        local = Path(os.environ.get("HARR_LOCALAPPDATA") or os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        return local / "Harr" / "bin" / "lean-ctx.cmd"
    return Path.home() / ".local" / "bin" / "lean-ctx"


LEANCTX = default_leanctx_command()
ZCODE_HOME = Path(os.environ.get("HARR_ZCODE_HOME") or (Path.home() / ".zcode")).expanduser()
CONFIG = ZCODE_HOME / "cli" / "config.json"


def expected_entry() -> dict[str, Any]:
    launcher = Path(__file__).with_name("leanctx-mcp-host.py")
    return {
        "type": "stdio",
        "command": sys.executable,
        "args": [str(launcher), "zcode", str(LEANCTX)],
    }


def legacy_entry() -> dict[str, Any]:
    return {"type": "stdio", "command": str(LEANCTX), "args": ["mcp"]}


def previous_managed_entry(entry: dict[str, Any]) -> bool:
    """Recognize Harr's own launcher after checkout-to-installed-path migration.

    Only the exact Harr helper name and shape are adopted; arbitrary foreign
    commands still cause refusal instead of being silently overwritten.
    """
    args = entry.get("args")
    return (
        entry.get("type") == "stdio"
        and entry.get("command") == sys.executable
        and isinstance(args, list)
        and len(args) == 3
        and isinstance(args[0], str)
        and Path(args[0]).name == "leanctx-mcp-host.py"
        and args[1] == "zcode"
        and args[2] == str(LEANCTX)
    )


def bootstrap_entry() -> dict[str, Any]:
    """The pre-Harr manual registration shape Harr may adopt."""
    return {"type": "stdio", "command": "lean-ctx", "args": ["mcp"]}


def load_config() -> dict[str, Any]:
    if not CONFIG.exists():
        return {}
    text = CONFIG.read_text(encoding="utf-8-sig")
    if not text.strip():
        return {}
    try:
        value = json.loads(text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"cannot parse ZCode config {CONFIG}: {exc}") from exc
    if not isinstance(value, dict):
        raise RuntimeError(f"ZCode config must contain a JSON object: {CONFIG}")
    return value


def current_entry(config: dict[str, Any]) -> dict[str, Any] | None:
    mcp = config.get("mcp")
    servers = mcp.get("servers") if isinstance(mcp, dict) else None
    if not isinstance(servers, dict):
        return None
    entry = servers.get(SERVER_NAME)
    return entry if isinstance(entry, dict) else None


def write_config(config: dict[str, Any]) -> None:
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    mode = stat.S_IMODE(CONFIG.stat().st_mode) if CONFIG.exists() else 0o644
    fd, tmp_name = tempfile.mkstemp(prefix="config.json.", dir=CONFIG.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(config, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.chmod(tmp_name, mode)
        except OSError:
            # Windows ACLs, not POSIX mode bits, control the effective access.
            pass
        os.replace(tmp_name, CONFIG)
    finally:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass


def apply() -> None:
    config = load_config()
    entry = current_entry(config)
    if entry is not None and entry not in (expected_entry(), legacy_entry(), bootstrap_entry()) and not previous_managed_entry(entry):
        raise RuntimeError(
            f"refusing to overwrite a foreign ZCode MCP entry for {SERVER_NAME!r} in {CONFIG}; "
            "remove or adjust it manually before applying Harr"
        )
    mcp = config.get("mcp")
    if not isinstance(mcp, dict):
        mcp = {}
        config["mcp"] = mcp
    servers = mcp.get("servers")
    if not isinstance(servers, dict):
        servers = {}
        mcp["servers"] = servers
    servers[SERVER_NAME] = expected_entry()
    write_config(config)
    print(f"Applied Harr ZCode MCP registration: {CONFIG}")
    if bash_guard_enabled():
        install_bash_guard(ZCODE_HOME)
        print(f"Applied Harr ZCode Bash guard: {bash_guard_script(ZCODE_HOME)}")
    else:
        uninstall_bash_guard(ZCODE_HOME)
        print("Removed Harr ZCode Bash guard (HARR_BASH_GUARD=0)")


def status() -> int:
    if not CONFIG.exists():
        print(f"zcode-config\tmissing\t{CONFIG}")
        return 1
    try:
        config = load_config()
    except Exception as exc:
        print(f"zcode-config\tinvalid\t{exc}")
        return 2
    entry = current_entry(config)
    if entry is None:
        print(f"zcode-config\tmissing\tLeanCTX MCP not registered in {CONFIG}")
        return 1
    if entry == expected_entry():
        print(f"zcode-config\tmanaged\t{CONFIG}")
        return 0
    if entry in (legacy_entry(), bootstrap_entry()) or previous_managed_entry(entry):
        print(f"zcode-config\tstale\tlegacy unprofiled LeanCTX MCP entry; run apply for isolated host tool surface")
        return 1
    print(
        "zcode-config\tstale\t"
        f"expected {expected_entry()!r}; got {entry!r}"
    )
    return 1


def main() -> int:
    command = sys.argv[1] if len(sys.argv) > 1 else "status"
    if command == "apply":
        apply()
        return 0
    if command == "status":
        captured = io.StringIO()
        with contextlib.redirect_stdout(captured):
            rc = status()
        detail = captured.getvalue().rstrip("\n") or "-"
        try:
            detail += f"; guard={bash_guard_state(ZCODE_HOME)}" if rc == 0 else ""
        except Exception as exc:
            detail += f"; guard=invalid({exc})"
        print(detail)
        return rc
    print("usage: zcode-config.py {apply|status}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1)
