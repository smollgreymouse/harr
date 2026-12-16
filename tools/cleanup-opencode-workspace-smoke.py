#!/usr/bin/env python3
"""Clean the OpenCode workspace plugin smoke artifacts before downgrade.

This script removes only the Harr OpenCode workspace plugin entry from the
OpenCode config and its private state directory. It intentionally preserves
shared/user configuration, secrets, Workspace stores and unrelated plugins.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

PLUGIN_SUFFIX = "/common/hosts/opencode-workspace-plugin"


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


def plugin_package(entry: Any) -> str | None:
    if isinstance(entry, str):
        return entry
    if isinstance(entry, dict) and isinstance(entry.get("package"), str):
        return entry["package"]
    return None


def is_managed_plugin(entry: Any, script_plugin_dir: str | None = None) -> bool:
    package = plugin_package(entry)
    if not package:
        return False
    normalized = package.replace("\\", "/").rstrip("/")
    if script_plugin_dir and normalized == script_plugin_dir.rstrip("/"):
        return True
    if normalized == "/usr/lib/harr/common/hosts/opencode-workspace-plugin":
        return True
    return normalized.endswith(PLUGIN_SUFFIX)


def remove_managed_plugins(config: dict[str, Any], script_plugin_dir: str | None = None) -> tuple[int, bool]:
    if "plugins" not in config:
        return 0, False
    value = config["plugins"]
    if isinstance(value, str):
        if is_managed_plugin(value, script_plugin_dir):
            config.pop("plugins", None)
            return 1, True
        return 0, False
    if not isinstance(value, list):
        raise RuntimeError("OpenCode config 'plugins' must be an array or string")
    removed = 0
    kept: list[Any] = []
    for entry in value:
        if is_managed_plugin(entry, script_plugin_dir):
            removed += 1
        else:
            kept.append(entry)
    if removed == 0:
        return 0, False
    if kept:
        config["plugins"] = kept
    else:
        config.pop("plugins", None)
    return removed, True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="show planned cleanup without writing/removing")
    parser.add_argument("--backup", action="store_true", help="write a timestamped backup before editing the OpenCode config")
    parser.add_argument("--config", help="explicit OpenCode config path (defaults to XDG_CONFIG_HOME/opencode/opencode.jsonc)")
    parser.add_argument("--state-home", help="explicit XDG_STATE_HOME (defaults to $XDG_STATE_HOME or ~/.local/state)")
    args = parser.parse_args()

    home = Path.home()
    config_home = Path(os.environ.get("XDG_CONFIG_HOME") or (home / ".config"))
    state_home = Path(args.state_home) if args.state_home else Path(os.environ.get("XDG_STATE_HOME") or (home / ".local" / "state"))
    opencode_dir = config_home / "opencode"
    config_path = Path(args.config).expanduser() if args.config else (opencode_dir / "opencode.jsonc")
    if not args.config and not config_path.exists():
        json_path = opencode_dir / "opencode.json"
        if json_path.exists():
            config_path = json_path
    sidecar_dir = state_home / "harr" / "opencode-refs"
    script_plugin_dir = str((Path(__file__).resolve().parent.parent / "common" / "hosts" / "opencode-workspace-plugin"))
    actions: list[str] = []

    if config_path.exists():
        raw = config_path.read_text(encoding="utf-8-sig")
        try:
            config = json.loads(strip_jsonc(raw))
        except json.JSONDecodeError as exc:
            print(f"Error: cannot parse {config_path}: {exc}", file=sys.stderr)
            return 2
        if not isinstance(config, dict):
            print(f"Error: OpenCode config must be an object: {config_path}", file=sys.stderr)
            return 2
        removed, changed = remove_managed_plugins(config, script_plugin_dir)
        if changed:
            actions.append(f"remove {removed} managed OpenCode workspace plugin entries from {config_path}")
            if not args.dry_run:
                if args.backup:
                    backup = config_path.with_name(config_path.name + f".bak-{time.strftime('%Y%m%d-%H%M%S')}")
                    backup.write_text(raw, encoding="utf-8")
                    actions.append(f"backup written to {backup}")
                tmp = config_path.with_name(config_path.name + ".harr-cleanup.tmp")
                tmp.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                tmp.replace(config_path)
        else:
            actions.append(f"no managed OpenCode workspace plugin entry in {config_path}")
    else:
        actions.append(f"OpenCode config not found at {config_path}")

    if sidecar_dir.exists():
        actions.append(f"remove plugin state directory {sidecar_dir}")
        if not args.dry_run:
            import shutil
            shutil.rmtree(sidecar_dir)
    else:
        actions.append(f"no plugin state directory at {sidecar_dir}")

    prefix = "DRY-RUN: " if args.dry_run else ""
    for action in actions:
        print(prefix + action)
    print("Preserved: OpenCode user keys/plugins/references/permissions, ~/.config/harr/secrets, Workspace stores, MCP registry/selection, LeanCTX/Codex/ZCode configs.")
    if not args.dry_run:
        print("Next: after installing the older Harr release, run: harr hosts apply && harr agents apply all && harr leanctx apply")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
