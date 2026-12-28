#!/usr/bin/env python3
from __future__ import annotations

import argparse
import errno
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import tempfile
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_REGISTRY = HERE / "registry.json"
DEFAULT_TEMPLATE_DIR = HERE
WORKSPACE_STORE_NAME = re.compile(r"[0-9a-f]{24}\.json\Z")
WORKSPACE_SIDECAR_NAME = re.compile(r"([0-9a-f]{24}\.json)\.(?:meta|lock)\Z")


class WorkspaceLifecycleBusy(RuntimeError):
    """Another Harr Workspace lifecycle operation currently holds the lock."""


class WorkspaceLifecycleLock:
    """Stable per-config lock coordinated by Harr Workspace users and prune."""

    def __init__(self, *, exclusive: bool = False, inheritable: bool = False):
        self.path = harr_config_dir() / "workspace-lifecycle.lock"
        self.exclusive = exclusive
        self.inheritable = inheritable
        self.fd: int | None = None
        self._overlapped = None
        self._windows_api = None
        self._windows_locked = False

    def acquire(self) -> "WorkspaceLifecycleLock":
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            existing = self.path.lstat()
        except FileNotFoundError:
            existing = None
        if existing is not None and (stat.S_ISLNK(existing.st_mode) or not stat.S_ISREG(existing.st_mode)):
            raise RuntimeError(f"Workspace lifecycle lock is not a regular non-symlink file: {self.path}")
        flags = os.O_RDWR | os.O_CREAT
        if os.name == "posix":
            flags |= getattr(os, "O_NOFOLLOW", 0)
        try:
            self.fd = os.open(self.path, flags, 0o600)
            metadata = os.fstat(self.fd)
            if not stat.S_ISREG(metadata.st_mode):
                raise RuntimeError(f"Workspace lifecycle lock is not a regular file: {self.path}")
            if os.name == "posix":
                if metadata.st_uid != os.getuid() or metadata.st_mode & 0o077:
                    raise RuntimeError(f"Workspace lifecycle lock has unsafe owner or permissions: {self.path}")
                self._acquire_posix()
            elif os.name == "nt":
                self._acquire_windows()
            else:
                raise RuntimeError(f"Workspace lifecycle locking is unsupported on {os.name}")
            if self.inheritable and os.name == "posix":
                os.set_inheritable(self.fd, True)
            return self
        except Exception:
            self.release()
            raise

    def _acquire_posix(self) -> None:
        import fcntl

        operation = fcntl.LOCK_EX if self.exclusive else fcntl.LOCK_SH
        try:
            fcntl.flock(self.fd, operation | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in {errno.EACCES, errno.EAGAIN}:
                raise WorkspaceLifecycleBusy("Workspace lifecycle is busy") from exc
            raise

    def _acquire_windows(self) -> None:
        import ctypes
        import msvcrt
        from ctypes import wintypes

        class Overlapped(ctypes.Structure):
            _fields_ = [
                ("Internal", ctypes.c_void_p),
                ("InternalHigh", ctypes.c_void_p),
                ("Offset", wintypes.DWORD),
                ("OffsetHigh", wintypes.DWORD),
                ("hEvent", wintypes.HANDLE),
            ]

        api = ctypes.WinDLL("kernel32", use_last_error=True)
        lock_file = api.LockFileEx
        lock_file.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
                              wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(Overlapped)]
        lock_file.restype = wintypes.BOOL
        overlapped = Overlapped()
        flags = 0x00000001  # LOCKFILE_FAIL_IMMEDIATELY
        if self.exclusive:
            flags |= 0x00000002  # LOCKFILE_EXCLUSIVE_LOCK
        handle = wintypes.HANDLE(msvcrt.get_osfhandle(self.fd))
        if not lock_file(handle, flags, 0, 1, 0, ctypes.byref(overlapped)):
            code = ctypes.get_last_error()
            if code == 33:  # ERROR_LOCK_VIOLATION
                raise WorkspaceLifecycleBusy("Workspace lifecycle is busy")
            raise OSError(code, "LockFileEx failed", str(self.path))
        self._overlapped = overlapped
        self._windows_api = api
        self._windows_locked = True

    def release(self) -> None:
        fd = self.fd
        if fd is None:
            return
        try:
            if os.name == "posix":
                import fcntl

                fcntl.flock(fd, fcntl.LOCK_UN)
            elif os.name == "nt" and self._windows_locked:
                import ctypes
                import msvcrt
                from ctypes import wintypes

                unlock_file = self._windows_api.UnlockFileEx
                unlock_file.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                        wintypes.DWORD, wintypes.DWORD,
                                        ctypes.POINTER(type(self._overlapped))]
                unlock_file.restype = wintypes.BOOL
                handle = wintypes.HANDLE(msvcrt.get_osfhandle(fd))
                if not unlock_file(handle, 0, 1, 0, ctypes.byref(self._overlapped)):
                    code = ctypes.get_last_error()
                    raise OSError(code, "UnlockFileEx failed", str(self.path))
        finally:
            self.fd = None
            os.close(fd)
            self._windows_locked = False

    def __enter__(self) -> "WorkspaceLifecycleLock":
        return self.acquire()

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.release()


def load_registry(path: Path = DEFAULT_REGISTRY) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != 1 or not isinstance(data.get("servers"), list):
        raise SystemExit(f"unsupported Harr MCP registry: {path}")
    names: set[str] = set()
    for server in data["servers"]:
        name = server.get("name")
        if not isinstance(name, str) or not name or name in names:
            raise SystemExit(f"invalid or duplicate Harr MCP name: {name!r}")
        names.add(name)
        doctor = server.get("doctor")
        if doctor is not None:
            if not isinstance(doctor, dict):
                raise SystemExit(f"invalid doctor metadata for MCP {name}: doctor must be an object")
            unknown = set(doctor).difference({"required_tools", "probe", "repair"})
            if unknown:
                raise SystemExit(f"invalid doctor metadata for MCP {name}: unknown fields {sorted(unknown)}")
            required = doctor.get("required_tools", [])
            if not isinstance(required, list) or not all(isinstance(item, str) and item for item in required):
                raise SystemExit(f"invalid doctor metadata for MCP {name}: required_tools must be non-empty strings")
            probe = doctor.get("probe")
            if probe is not None:
                if not isinstance(probe, dict):
                    raise SystemExit(f"invalid doctor metadata for MCP {name}: probe must be an object")
                unknown_probe = set(probe).difference({"kind", "tool", "arguments", "timeout_sec", "success"})
                if unknown_probe:
                    raise SystemExit(f"invalid doctor metadata for MCP {name}: unknown probe fields {sorted(unknown_probe)}")
                kind = probe.get("kind")
                if kind not in {"catalog-only", "mcp-ping", "tool"}:
                    raise SystemExit(f"invalid doctor metadata for MCP {name}: invalid probe kind {kind!r}")
                if kind == "tool" and (not isinstance(probe.get("tool"), str) or not probe.get("tool")):
                    raise SystemExit(f"invalid doctor metadata for MCP {name}: tool probe requires a tool")
                if "arguments" in probe and not isinstance(probe.get("arguments"), dict):
                    raise SystemExit(f"invalid doctor metadata for MCP {name}: probe arguments must be an object")
                timeout = probe.get("timeout_sec", 10)
                if not isinstance(timeout, int) or timeout < 1 or timeout > 30:
                    raise SystemExit(f"invalid doctor metadata for MCP {name}: probe timeout must be 1..30")
                success = probe.get("success", {})
                if not isinstance(success, dict) or set(success).difference({"json_content"}):
                    raise SystemExit(f"invalid doctor metadata for MCP {name}: invalid probe success")
                if "json_content" in success and not isinstance(success.get("json_content"), dict):
                    raise SystemExit(f"invalid doctor metadata for MCP {name}: success.json_content must be an object")
            repair = doctor.get("repair")
            if repair is not None:
                if not isinstance(repair, dict) or set(repair).difference({"runtime_reinstall", "credential_auto_repair"}):
                    raise SystemExit(f"invalid doctor metadata for MCP {name}: invalid repair metadata")
                if not all(isinstance(value, bool) for value in repair.values()):
                    raise SystemExit(f"invalid doctor metadata for MCP {name}: repair fields must be booleans")
    return data


def servers(data: dict, lifecycle: str | None = None) -> list[dict]:
    result = data["servers"]
    if lifecycle is not None:
        result = [item for item in result if item.get("lifecycle") == lifecycle]
    return result


def server_by_name(data: dict, name: str) -> dict:
    for item in data["servers"]:
        if item["name"] == name:
            return item
    raise SystemExit(f"unknown Harr MCP: {name}")


def secret_records(data: dict) -> list[tuple[dict, dict]]:
    out: list[tuple[dict, dict]] = []
    for server in data["servers"]:
        for secret in server.get("secrets", []):
            out.append((server, secret))
    return out


def secret_by_name(data: dict, name: str) -> tuple[dict, dict]:
    found = [(server, secret) for server, secret in secret_records(data) if secret.get("name") == name]
    if len(found) != 1:
        raise SystemExit(f"unknown or ambiguous Harr secret: {name}")
    return found[0]


def toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def gateway_entry_from_server(server: dict, runner_command: str) -> dict:
    """Normalize a registry server entry into a gateway entry description."""
    name = server["name"]
    transport = server.get("transport")
    entry: dict = {"name": name, "transport": transport, "enabled": True}
    # Rootless scope policy projection: only entries explicitly marked
    # `workspace_required = false` in the registry are reachable without
    # project authority. Everything else keeps LeanCTX's trusted default.
    if server.get("workspace_required") is False:
        entry["workspace_required"] = False
    if transport == "stdio":
        entry["command"] = runner_command
        entry["args"] = [name]
        entry["url"] = ""
        entry["env"] = {}
        entry["headers"] = {}
    elif transport == "http":
        url = server.get("url")
        if not url:
            raise SystemExit(f"HTTP MCP {name} has no url")
        entry["url"] = url
        entry["headers"] = {}
        if server.get("oauth"):
            entry["oauth"] = True
    else:
        raise SystemExit(f"unsupported MCP transport for {name}: {transport}")

    secret_env: list[tuple[str, str]] = []
    secret_headers: list[tuple[str, str, str]] = []
    for secret in server.get("secrets", []):
        target = secret.get("target", {})
        item = (target.get("name"), secret.get("memento_id"))
        if not all(item):
            raise SystemExit(f"invalid secret target for MCP {name}")
        if target.get("kind") == "env":
            secret_env.append(item)  # type: ignore[arg-type]
        elif target.get("kind") == "header":
            fmt = str(target.get("format") or "")
            if fmt and "{secret}" not in fmt:
                raise SystemExit(f"secret header format for MCP {name} has no {{secret}} placeholder")
            secret_headers.append((*item, fmt))  # type: ignore[arg-type]
        else:
            raise SystemExit(f"unsupported secret target for MCP {name}: {target.get('kind')}")
    if secret_env and transport == "stdio":
        entry["secret_env"] = dict(secret_env)
    if secret_headers and transport == "http":
        entry["secret_headers"] = {
            key: ({"id": secret_id, "format": fmt} if fmt else {"id": secret_id})
            for key, secret_id, fmt in secret_headers
        }
    return entry


def render_gateway_entry(entry: dict) -> str:
    """Render one `[[gateway.servers]]` block from a normalized entry."""
    name = entry["name"]
    transport = entry["transport"]
    lines = ["[[gateway.servers]]", f"name = {toml_string(name)}", f"transport = {toml_string(transport)}", "enabled = true"]
    if entry.get("workspace_required") is False:
        lines.append("workspace_required = false")
    if transport == "stdio":
        rendered_args = ", ".join(toml_string(item) for item in entry.get("args", []))
        lines += [f"command = {toml_string(entry['command'])}", f"args = [{rendered_args}]", 'url = ""', "", "[gateway.servers.env]", "", "[gateway.servers.headers]"]
    elif transport == "http":
        url = entry.get("url")
        if not url:
            raise SystemExit(f"HTTP MCP {name} has no url")
        lines += [f"url = {toml_string(url)}"]
        if entry.get("oauth"):
            lines += ["oauth = true"]
        lines += ["", "[gateway.servers.headers]"]
    else:
        raise SystemExit(f"unsupported MCP transport for {name}: {transport}")

    secret_env = entry.get("secret_env") or {}
    if secret_env and transport == "stdio":
        lines += ["", "[gateway.servers.secret_env]"]
        lines += [f"{key} = {{ id = {toml_string(secret_id)} }}" for key, secret_id in secret_env.items()]
    secret_headers = entry.get("secret_headers") or {}
    if secret_headers and transport == "http":
        lines += ["", "[gateway.servers.secret_headers]"]
        for key, reference in secret_headers.items():
            fields = f"id = {toml_string(reference['id'] if isinstance(reference, dict) else reference)}"
            fmt = reference.get("format") if isinstance(reference, dict) else None
            if fmt:
                fields += f", format = {toml_string(fmt)}"
            lines += [f"{toml_string(key)} = {{ {fields} }}"]
    return "\n".join(lines)


def render_gateway_servers(entries: list[dict]) -> str:
    chunks = [render_gateway_entry(entry) for entry in entries]
    return "\n\n".join(chunks) + ("\n" if chunks else "")


def render_gateway(data: dict, runner_command: str) -> str:
    entries = [gateway_entry_from_server(server, runner_command) for server in data["servers"]]
    return render_gateway_servers(entries)


def shell_allowlist(platform: str) -> list[str]:
    # CodeGraph indexing (`codegraph init|sync|status`) is a user/agent-authorized
    # CLI operation; the CodeGraph MCP surface itself is query-only
    # (`codegraph_explore`), so the allowlist must permit the pinned CLI.
    common = ["clang-format", "codegraph"]
    if platform == "linux":
        return ["adb", "harr", "sudo", "apt-get", "openssl", *common]
    if platform == "windows":
        return ["adb", "harr", "openssl", *common]
    if platform == "macos":
        return ["adb", "harr", "sudo", "brew", "openssl", *common]
    raise SystemExit(f"unsupported Harr platform: {platform}")


def render_leanctx(args: argparse.Namespace, data: dict) -> None:
    text = Path(args.base).read_text(encoding="utf-8")
    allow = ",\n".join(f"    {toml_string(item)}" for item in shell_allowlist(args.platform))
    text = text.replace("{{HARR_SHELL_ALLOWLIST_EXTRA}}", allow)

    allow_paths: list[str] = []
    for raw in getattr(args, "allow_path", []):
        path = Path(raw).expanduser()
        if not path.is_absolute():
            raise SystemExit(f"LeanCTX allow path must be absolute: {raw}")
        value = str(path)
        if value not in allow_paths:
            allow_paths.append(value)
    rendered_paths = ",\n".join(f"    {toml_string(item)}" for item in allow_paths)
    text = text.replace("{{HARR_ALLOW_PATHS}}", rendered_paths)

    marker = "# {{HARR_GATEWAY_SERVERS}}"
    if marker not in text:
        raise SystemExit(f"LeanCTX base config has no marker: {marker}")
    text = text.replace(marker, render_gateway(data, args.runner_command).rstrip())

    # Tool-search keys (tool-search plan PR-D): repo baseline
    # (common/leanctx/tool-search-keys.toml) plus the user file
    # ~/.config/harr/tool-search-keys.toml, which replaces per-handle lists.
    # Rendered as [[gateway.search_keys]] — trusted gateway config, so there
    # is deliberately no write surface at runtime. Older lean-ctx binaries
    # ignore the unknown section silently; the mimir ritual verifies via
    # ctx_tools status after apply.
    section = render_search_keys(Path(args.base).parent / "tool-search-keys.toml")
    text = text.rstrip() + "\n\n" + section + "\n"
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(text, encoding="utf-8")


def render_search_keys(baseline_path: Path) -> str:
    """Render the [[gateway.search_keys]] section: baseline + user overrides."""
    import tomllib

    merged: dict[str, list[str]] = {}
    sources: list[tuple[Path, bool]] = [
        (baseline_path, False),
        (harr_config_dir() / "tool-search-keys.toml", True),
    ]
    for path, user in sources:
        if not path.is_file():
            continue
        try:
            parsed = tomllib.loads(path.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as error:
            raise SystemExit(f"cannot parse tool-search keys {path}: {error}")
        for entry in parsed.get("search_keys", []):
            handle = entry.get("handle")
            keys = entry.get("keys")
            if not handle or not isinstance(keys, list):
                raise SystemExit(f"invalid search_keys entry in {path}: {entry}")
            if user:
                print(f"tool-search keys (user override)\t{handle}\t{len(keys)}")
            merged[handle] = [str(key) for key in keys]
    lines: list[str] = []
    for handle, keys in merged.items():
        lines.append("[[gateway.search_keys]]")
        lines.append(f"handle = {toml_string(handle)}")
        rendered = ",\n".join(f"    {toml_string(key)}" for key in keys)
        lines.append("keys = [\n" + rendered + ",\n]")
    return "\n".join(lines)


def npm_package_json(data: dict) -> None:
    deps: dict[str, str] = {}
    for server in data["servers"]:
        runtime = server.get("runtime", {})
        if runtime.get("kind") == "npm":
            package = runtime.get("package")
            version = runtime.get("version")
            if not package or not version:
                raise SystemExit(f"invalid npm runtime for MCP {server['name']}")
            deps[package] = version
    print(json.dumps({"name": "harr-mcp-runtime", "private": True, "dependencies": deps}, indent=2))


def install_configs(args: argparse.Namespace, data: dict) -> None:
    target_dir = Path(args.config_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    for server in data["servers"]:
        template_name = server.get("env_template")
        if not template_name:
            continue
        source = DEFAULT_TEMPLATE_DIR / template_name
        target = target_dir / f"{server['name']}.env"
        if not source.is_file():
            raise SystemExit(f"missing MCP env template for {server['name']}: {source}")
        if target.exists():
            print(f"preserve\t{server['name']}\t{target}")
            continue
        shutil.copyfile(source, target)
        try:
            target.chmod(0o600)
        except OSError:
            pass
        print(f"create\t{server['name']}\t{target}")


def config_home() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg)
    return Path.home() / ".config"


def harr_config_dir() -> Path:
    return Path(os.environ.get("HARR_CONFIG_DIR", config_home() / "harr"))


def workspace_root(cwd: Path | None = None) -> Path:
    current = (cwd or Path.cwd()).expanduser().resolve()
    for candidate in (current, *current.parents):
        if (candidate / ".git").exists():
            return candidate
    return current


def mcp_workspace_root() -> Path | None:
    """Validate the explicit ``HARR_WORKSPACE_ROOT`` override only.

    This resolver never scans the launch cwd: user-level MCP hosts may start
    servers from HOME or an application directory, and cwd-derived authority is
    the ``strict`` mode's job (``workspace_root()``). An explicitly set but
    invalid root is a fatal error — it must never silently downgrade the launch
    to rootless.
    """
    override = os.environ.get("HARR_WORKSPACE_ROOT")
    if override is None:
        return None
    if not override.strip():
        raise SystemExit("HARR_WORKSPACE_ROOT must be a non-empty absolute project directory")
    candidate = Path(override).expanduser()
    if not candidate.is_absolute():
        raise SystemExit("HARR_WORKSPACE_ROOT must be an absolute project directory")
    if not candidate.is_dir():
        raise SystemExit(f"HARR_WORKSPACE_ROOT is not an existing directory: {candidate}")
    return candidate.resolve()


def workspace_store_dir() -> Path:
    root = harr_config_dir() / "workspaces"
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        root.chmod(0o700)
    except OSError:
        pass
    return root


def workspace_store_path(primary: Path) -> Path:
    canonical = primary.expanduser().resolve()
    digest = hashlib.sha256(str(canonical).encode("utf-8")).hexdigest()[:24]
    return workspace_store_dir() / f"{digest}.json"


def workspace_admin(real: str | Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["LEAN_CTX_HEADLESS"] = "1"
    return subprocess.run(
        [str(real), "workspace-admin", *args],
        env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False, timeout=30,
    )


def git_checkout_admin_dir(root: Path) -> Path | None:
    env = os.environ.copy()
    env.update({
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
    })
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE"):
        env.pop(key, None)
    result = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--absolute-git-dir"],
        env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        check=False, timeout=10,
    )
    if result.returncode != 0 or not result.stdout.strip():
        return None
    return Path(result.stdout.strip()).expanduser().resolve(strict=False)


def workspace_primary_binding(state: dict) -> dict | None:
    primary = state.get("primary")
    bindings = state.get("checkout_bindings")
    if not isinstance(primary, str) or not isinstance(bindings, dict):
        return None
    binding = bindings.get(primary)
    return binding if isinstance(binding, dict) else None


def git_admin_generation(git_dir: Path) -> str | None:
    if os.name != "posix":
        return None
    marker = (
        git_dir / "commondir"
        if (git_dir / "commondir").is_file()
        else git_dir / "description"
        if (git_dir / "description").is_file()
        else git_dir
    )
    try:
        stat = marker.stat()
    except OSError:
        return None
    ctime_ns = stat.st_ctime_ns
    return (
        f"unix:{stat.st_dev}:{stat.st_ino}:"
        f"{ctime_ns // 1_000_000_000}:{ctime_ns % 1_000_000_000}"
    )


def binding_matches_checkout(binding: dict, primary: Path) -> bool:
    current_git_dir = git_checkout_admin_dir(primary)
    if current_git_dir is None:
        return False
    stored_git_dir = binding.get("git_dir")
    if (
        not isinstance(stored_git_dir, str)
        or Path(stored_git_dir).expanduser().resolve(strict=False) != current_git_dir
    ):
        return False
    stored_generation = binding.get("checkout_generation")
    current_generation = git_admin_generation(current_git_dir)
    if isinstance(stored_generation, str) and current_generation is not None:
        return stored_generation == current_generation
    return True


def workspace_state_matches_primary(state: dict, primary: Path) -> bool:
    binding = workspace_primary_binding(state)
    if binding is not None:
        return binding_matches_checkout(binding, primary)
    configured = state.get("primary")
    return (
        isinstance(configured, str)
        and Path(configured).expanduser().resolve(strict=False) == primary
    )


def find_workspace_store_by_checkout(real: str | Path, primary: Path) -> Path | None:
    current_git_dir = git_checkout_admin_dir(primary)
    if current_git_dir is None:
        return None
    matches: list[Path] = []
    for candidate in sorted(workspace_store_dir().glob("*.json")):
        shown = workspace_admin(real, "show", str(candidate))
        if shown.returncode != 0:
            # Store discovery is intentionally read-only. Repair/reconciliation
            # is allowed only after a store has been selected explicitly.
            continue
        try:
            state = json.loads(shown.stdout)
        except json.JSONDecodeError:
            continue
        binding = workspace_primary_binding(state)
        if binding is None:
            continue
        if binding_matches_checkout(binding, primary):
            matches.append(candidate)
    if len(matches) > 1:
        raise SystemExit(
            "ambiguous Harr Workspace checkout binding: "
            + ", ".join(str(path) for path in matches)
        )
    return matches[0] if matches else None


def workspace_primary_mismatch_error(state: dict, primary: Path) -> str:
    """Explain a primary binding failure without weakening fail-closed checks.

    The literal "primary mismatch" substring is asserted by
    tests/workspace-cli.sh (recreated checkout must not inherit authority).
    """
    configured = state.get("primary")
    if configured != str(primary):
        return (
            f"Harr Workspace store primary mismatch: store primary is {configured}, "
            f"checkout is {primary}. Authority is not inherited automatically; "
            f"remove this store registration and sync the checkout instead."
        )
    binding = workspace_primary_binding(state)
    stored_git_dir = binding.get("git_dir") if isinstance(binding, dict) else None
    current_git_dir = git_checkout_admin_dir(primary)
    if (
        isinstance(stored_git_dir, str)
        and current_git_dir is not None
        and Path(stored_git_dir).resolve(strict=False) != current_git_dir
    ):
        return (
            f"Harr Workspace store primary mismatch: git admin dir changed for {primary} "
            f"(store: {stored_git_dir}, checkout: {current_git_dir}). Authority is not "
            f"inherited automatically. If this replacement is intended, remove and "
            f"re-sync: harr workspace remove {primary} && harr workspace sync {primary}"
        )
    stored_generation = binding.get("checkout_generation") if isinstance(binding, dict) else None
    current_generation = git_admin_generation(current_git_dir) if current_git_dir is not None else None
    if (
        isinstance(stored_generation, str)
        and current_generation is not None
        and stored_generation != current_generation
    ):
        return (
            f"Harr Workspace store primary mismatch: the checkout at {primary} was "
            f"re-created (stored generation {stored_generation}, current "
            f"{current_generation}). Authority is not inherited automatically. If this "
            f"re-clone is intended, run: harr workspace rebind {primary}"
        )
    return f"Harr Workspace store primary mismatch: expected {primary}, got {configured}"


def ensure_workspace_store(real: str | Path, primary: Path) -> Path:
    primary = primary.expanduser().resolve()
    store = workspace_store_path(primary)
    if not store.exists():
        matched = find_workspace_store_by_checkout(real, primary)
        if matched is not None:
            store = matched
        else:
            result = workspace_admin(real, "create", str(store), str(primary))
            if result.returncode != 0:
                raise SystemExit(f"cannot create Harr Workspace store: {result.stderr.strip() or result.stdout.strip()}")
    reconciled = workspace_admin(real, "reconcile", str(store))
    if reconciled.returncode != 0:
        raise SystemExit(
            "cannot reconcile Harr Workspace checkout identity: "
            + (reconciled.stderr.strip() or reconciled.stdout.strip())
        )
    shown = workspace_admin(real, "show", str(store))
    if shown.returncode != 0:
        raise SystemExit(f"cannot read Harr Workspace store: {shown.stderr.strip() or shown.stdout.strip()}")
    try:
        state = json.loads(shown.stdout)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"invalid Harr Workspace store output: {exc}") from exc
    if not workspace_state_matches_primary(state, primary):
        raise SystemExit(workspace_primary_mismatch_error(state, primary))
    return store


def leanctx_is_mcp(rest: list[str]) -> bool:
    return not rest or rest[0] == "mcp"


LEANCTX_REQUIRED_CAPABILITIES = frozenset({
    "authority-mode-v1",
    "no-workspace-v1",
    "workspace-sibling-checkouts-v1",
})
LEANCTX_WORKSPACE_ROOT_VALIDATION_CAPABILITY = "workspace-root-validation-v1"
LEANCTX_CAPABILITY_OUTPUT_LIMIT = 16 * 1024


def verify_leanctx_capabilities(
    real: str | Path, *, require_workspace_root_validation: bool = False
) -> Path:
    """Verify the exact LeanCTX runtime before any Harr Workspace side effect."""
    binary = Path(real).expanduser().resolve(strict=False)
    # The probe must see the runtime as the MCP child will be launched, minus
    # any stale launcher-owned authority variables from the parent environment:
    # they belong to this launcher, not to the capability check.
    probe_env = os.environ.copy()
    for key in LEANCTX_LAUNCHER_AUTHORITY_VARS:
        probe_env.pop(key, None)
    try:
        result = subprocess.run(
            [str(binary), "harr-capabilities", "--json"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=probe_env,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise SystemExit(f"LeanCTX capability probe timed out: {binary}") from exc
    except OSError as exc:
        raise SystemExit(f"cannot run LeanCTX capability probe at {binary}: {exc}") from exc

    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip() or f"exit {result.returncode}"
        raise SystemExit(f"LeanCTX capability probe failed: {detail}")
    if (
        len(result.stdout.encode("utf-8")) > LEANCTX_CAPABILITY_OUTPUT_LIMIT
        or len(result.stderr.encode("utf-8")) > LEANCTX_CAPABILITY_OUTPUT_LIMIT
    ):
        raise SystemExit("LeanCTX capability probe output exceeded 16 KiB")
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"LeanCTX returned invalid capability JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise SystemExit("LeanCTX capability response must be a JSON object")
    if type(payload.get("schema_version")) is not int or payload["schema_version"] != 1:
        raise SystemExit("LeanCTX capability response has an unsupported schema_version")
    if payload.get("runtime") != "lean-ctx":
        raise SystemExit("LeanCTX capability response has an invalid runtime name")
    capabilities = payload.get("capabilities")
    if not isinstance(capabilities, list) or any(not isinstance(item, str) for item in capabilities):
        raise SystemExit("LeanCTX capability response has an invalid capabilities list")
    required = set(LEANCTX_REQUIRED_CAPABILITIES)
    if require_workspace_root_validation:
        required.add(LEANCTX_WORKSPACE_ROOT_VALIDATION_CAPABILITY)
    missing = sorted(required.difference(capabilities))
    if missing:
        raise SystemExit("LeanCTX runtime is missing required capabilities: " + ", ".join(missing))
    return binary


def validate_leanctx_workspace_root(binary: str | Path, candidate: Path) -> Path | None:
    """Ask LeanCTX's Workspace validator whether an automatic CWD root fits."""
    runtime = Path(binary).expanduser().resolve(strict=False)
    probe_env = os.environ.copy()
    for key in LEANCTX_LAUNCHER_AUTHORITY_VARS:
        probe_env.pop(key, None)
    try:
        result = subprocess.run(
            [str(runtime), "workspace-admin", "validate-root", str(candidate)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=probe_env,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise SystemExit(f"LeanCTX Workspace root validation timed out: {runtime}") from exc
    except OSError as exc:
        raise SystemExit(f"cannot run LeanCTX Workspace root validation at {runtime}: {exc}") from exc

    if (
        len(result.stdout.encode("utf-8")) > LEANCTX_CAPABILITY_OUTPUT_LIMIT
        or len(result.stderr.encode("utf-8")) > LEANCTX_CAPABILITY_OUTPUT_LIMIT
    ):
        raise SystemExit("LeanCTX Workspace root validation output exceeded 16 KiB")
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip() or f"exit {result.returncode}"
        raise SystemExit(f"LeanCTX Workspace root validation failed: {detail}")
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"LeanCTX returned invalid Workspace root validation JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise SystemExit("LeanCTX Workspace root validation response must be a JSON object")
    if type(payload.get("schema_version")) is not int or payload["schema_version"] != 1:
        raise SystemExit("LeanCTX Workspace root validation response has an unsupported schema_version")
    if payload.get("operation") != "validate-root":
        raise SystemExit("LeanCTX Workspace root validation response has an invalid operation")
    status = payload.get("status")
    if status == "valid":
        if set(payload) != {"schema_version", "operation", "status", "root"}:
            raise SystemExit("LeanCTX Workspace root validation response has invalid fields")
        canonical = payload.get("root")
        if not isinstance(canonical, str) or not canonical or not Path(canonical).is_absolute():
            raise SystemExit("LeanCTX Workspace root validation response has an invalid root")
        return Path(canonical)
    if status == "unsuitable":
        if set(payload) != {"schema_version", "operation", "status", "reason"}:
            raise SystemExit("LeanCTX Workspace root validation response has invalid fields")
        if payload.get("reason") != "unavailable-or-unsafe":
            raise SystemExit("LeanCTX Workspace root validation response has an invalid reason")
        return None
    raise SystemExit("LeanCTX Workspace root validation response has an unknown status")


LEANCTX_LAUNCHER_AUTHORITY_VARS = (
    "LEAN_CTX_AUTHORITY_MODE",
    "LEAN_CTX_WORKSPACE_FILE",
    "LEAN_CTX_STRICT_WORKSPACE",
    "LEAN_CTX_STRICT_WORKSPACE_LEGACY_TOOLS",
)


def resolve_mcp_authority() -> tuple[str, Path | None]:
    """Resolve the launcher authority mode for a managed MCP launch.

    Fixed contract:
    - absent / ``auto``: an explicit ``HARR_WORKSPACE_ROOT`` grants the
      workspace; otherwise the launch cwd is the legacy automatic candidate.
      The candidate is checked by LeanCTX before Harr creates a store.
    - ``strict``: the explicit root, or the existing ``workspace_root()``
      resolver (nearest ``.git``, else the cwd candidate) followed by the
      existing canonical/safety validation in the Workspace layer. An
      unavailable or unsafe candidate errors — it never downgrades.
    - ``none``: rootless; any ``HARR_WORKSPACE_ROOT`` is a fatal conflict.
    - ``legacy``: the explicit pre-Workspace compatibility branch. It never
      parses ``HARR_WORKSPACE_ROOT`` through this resolver and is never chosen
      as a fallback.

    Empty or unknown ``HARR_WORKSPACE_MODE`` values are fatal, as is an
    explicitly set but invalid root.
    """
    configured = os.environ.get("HARR_WORKSPACE_MODE", "auto").strip().lower()
    if configured not in {"auto", "strict", "none", "legacy"}:
        raise SystemExit("HARR_WORKSPACE_MODE must be one of: auto, strict, none, legacy")

    if configured == "legacy":
        return "legacy", None

    if configured == "none":
        if os.environ.get("HARR_WORKSPACE_ROOT") is not None:
            raise SystemExit("HARR_WORKSPACE_MODE=none cannot be combined with HARR_WORKSPACE_ROOT")
        return "none", None

    root = mcp_workspace_root()
    if configured == "strict":
        if root is not None:
            return "workspace", root
        # Existing resolver: nearest .git, else the cwd candidate. The candidate
        # is validated later by the Workspace layer (canonical/safety), so an
        # unsafe or unavailable one errors instead of downgrading to rootless.
        return "workspace", workspace_root()
    return ("workspace", root) if root is not None else ("auto-candidate", workspace_root())


def build_leanctx_authority_env(
    base_env: dict[str, str], mode: str, workspace_file: Path | None = None
) -> dict[str, str]:
    """Build the child environment with launcher-owned authority variables set.

    ``base_env`` is not mutated. For ``auto|strict|none`` every launcher-owned
    authority variable is removed first, then only the ones this mode grants
    are set. ``legacy`` removes only the new ``LEAN_CTX_AUTHORITY_MODE`` and
    keeps every pre-Workspace variable (including ``HARR_WORKSPACE_ROOT``)
    exactly as the parent passed them.
    """
    env = dict(base_env)
    if mode == "legacy":
        env.pop("LEAN_CTX_AUTHORITY_MODE", None)
        return env
    if mode not in {"workspace", "none"}:
        raise SystemExit(f"unknown LeanCTX authority mode: {mode}")
    for key in LEANCTX_LAUNCHER_AUTHORITY_VARS:
        env.pop(key, None)
    if mode == "workspace":
        if workspace_file is None:
            raise SystemExit("workspace authority requires a launcher-bound Workspace store")
        env["LEAN_CTX_AUTHORITY_MODE"] = "workspace"
        env["LEAN_CTX_STRICT_WORKSPACE"] = "1"
        # Workspace changes root authority, not the familiar Harr tool surface.
        # Preserve the pre-Workspace Codex/OpenCode tools in every Harr-managed
        # strict session; LeanCTX still enforces request-scoped Workspace roots.
        env["LEAN_CTX_STRICT_WORKSPACE_LEGACY_TOOLS"] = "1"
        env["LEAN_CTX_WORKSPACE_FILE"] = str(workspace_file)
    else:
        env["LEAN_CTX_AUTHORITY_MODE"] = "none"
    return env


def npm_bin_dir() -> Path:
    override = os.environ.get("HARR_NPM_BIN_DIR")
    if override:
        return Path(override)
    if os.name == "nt":
        local = os.environ.get("HARR_LOCALAPPDATA") or os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(local) / "Harr" / "share" / "npm" / "node_modules" / ".bin"
    return Path.home() / ".local" / "share" / "harr" / "npm" / "node_modules" / ".bin"


def load_env_file(path: Path, forbidden: set[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    if not path.exists():
        return result
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise SystemExit(f"invalid Harr MCP env line in {path}: {raw}")
        key, value = line.split("=", 1)
        key = key.strip()
        if key in forbidden:
            raise SystemExit(f"secret {key} must not be stored in {path}")
        result[key] = value
    return result


def path_runtime_executable(server: dict) -> str | None:
    runtime = server.get("runtime", {})
    kind = runtime.get("kind")
    if kind == "bundled-python":
        script = runtime.get("script")
        if not script:
            raise SystemExit(f"MCP {server['name']} bundled runtime has no script")
        candidate = DEFAULT_TEMPLATE_DIR / str(script)
        if not candidate.is_file():
            raise SystemExit(f"MCP {server['name']} bundled runtime is missing: {candidate}")
        return sys.executable

    command = runtime.get("command")
    if not command:
        raise SystemExit(f"MCP {server['name']} has no runtime command")
    if kind == "npm":
        candidate = npm_bin_dir() / command
        if os.name == "nt" and not candidate.exists() and (candidate.with_suffix(".cmd")).exists():
            candidate = candidate.with_suffix(".cmd")
        if not candidate.exists():
            raise SystemExit(f"MCP {server['name']} runtime is not installed: {candidate}")
        return str(candidate)
    if kind in {"path", "uvx"}:
        found = shutil.which(command)
        if found:
            return found
        candidates: list[Path] = []
        if os.name == "nt":
            candidates.extend([
                Path.home() / ".local" / "bin" / f"{command}.exe",
                Path.home() / ".local" / "bin" / f"{command}.cmd",
            ])
        else:
            candidates.extend([
                Path.home() / ".local" / "bin" / command,
                Path.home() / ".cargo" / "bin" / command,
                Path("/opt/homebrew/bin") / command,
                Path("/usr/local/bin") / command,
            ])
        return next((str(candidate) for candidate in candidates if candidate.is_file()), None)
    raise SystemExit(f"unsupported runtime kind for MCP {server['name']}: {kind}")


def runtime_command(server: dict) -> list[str]:
    runtime = server.get("runtime", {})
    executable = path_runtime_executable(server)
    if not executable:
        command = runtime.get("command", "")
        hint = runtime.get("install_hint") or f"required command not found: {command}"
        raise SystemExit(hint)

    requires_command = runtime.get("requires_command")
    if requires_command and not shutil.which(str(requires_command)):
        hint = runtime.get("install_hint") or f"required command not found: {requires_command}"
        raise SystemExit(hint)

    args = [str(item) for item in runtime.get("args", [])]
    if runtime.get("kind") == "bundled-python":
        script = DEFAULT_TEMPLATE_DIR / str(runtime["script"])
        return [executable, str(script), *args]
    if runtime.get("readonly_proxy"):
        proxy = DEFAULT_TEMPLATE_DIR / str(runtime["readonly_proxy"])
        if not proxy.is_file() or proxy.parent != DEFAULT_TEMPLATE_DIR:
            raise SystemExit(f"MCP {server['name']} read-only proxy missing")
        return [sys.executable, str(proxy), executable, *args]
    return [executable, *args]


def runtime_maintenance_command(server: dict, field: str) -> list[str] | None:
    runtime = server.get("runtime", {})
    args = runtime.get(field)
    if args is None:
        return None
    executable = path_runtime_executable(server)
    if not executable:
        command = runtime.get("command", "")
        hint = runtime.get("install_hint") or f"required command not found: {command}"
        raise SystemExit(hint)
    if not isinstance(args, list) or not all(isinstance(item, str) for item in args):
        raise SystemExit(f"invalid {field} for MCP {server['name']}")
    return [executable, *args]


def service_secret_env(server: dict) -> dict[str, str]:
    secret_root = harr_config_dir() / "secrets"
    result: dict[str, str] = {}
    for secret in server.get("secrets", []):
        target = secret.get("target", {})
        if target.get("kind") != "env":
            continue
        name = target.get("name")
        filename = secret.get("file")
        if not name or not filename:
            raise SystemExit(f"invalid env secret target for MCP {server['name']}")
        path = secret_root / filename
        if not path.is_file():
            continue
        value = path.read_text(encoding="utf-8").strip()
        if value:
            result[str(name)] = value
    return result


def prefetch_runtimes(data: dict) -> None:
    for server in data["servers"]:
        cmd = runtime_maintenance_command(server, "prefetch_args")
        if not cmd:
            continue
        print(f"Preparing {server['label']} MCP runtime...")
        subprocess.run(cmd, check=True)


def runtime_env(server: dict) -> dict[str, str]:
    runtime = server.get("runtime", {})
    env = runtime.get("env")
    if env is None:
        return {}
    if not isinstance(env, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in env.items()):
        raise SystemExit(f"invalid runtime.env for MCP {server['name']}")
    forbidden = {
        secret.get("target", {}).get("name")
        for secret in server.get("secrets", [])
        if secret.get("target", {}).get("kind") == "env"
    }
    forbidden.discard(None)
    for key in env:
        if key in forbidden:
            raise SystemExit(f"secret {key} must not be stored in runtime.env for MCP {server['name']}")
    return dict(env)


def system_trust_bundle() -> Path | None:
    """Combine system OpenSSL CAs with explicitly TLS-trusted user NSS CAs.

    Never use arbitrary certificates from a directory or server handshake as roots.
    """
    if sys.platform != "linux":
        return None
    system = Path("/etc/ssl/certs/ca-certificates.crt")
    nss = Path.home() / ".pki" / "nssdb"
    certutil = shutil.which("certutil")
    if not system.is_file() or not (nss / "cert9.db").is_file():
        return system if system.is_file() else None
    if not certutil:
        return system

    listing = subprocess.run(
        [certutil, "-L", "-d", f"sql:{nss}"],
        capture_output=True, text=True, check=False, timeout=12,
    )
    if listing.returncode != 0:
        return system

    anchors = []
    for line in listing.stdout.splitlines():
        parts = line.rsplit(None, 1)
        if len(parts) != 2:
            continue
        nickname, flags = parts
        # NSS certutil marks trust for TLS in the first comma-separated column.
        tls_trust = flags.split(",", 1)[0]
        if "C" not in tls_trust:
            continue
        cert = subprocess.run(
            [certutil, "-L", "-d", f"sql:{nss}", "-n", nickname, "-a"],
            capture_output=True, check=False, timeout=12,
        )
        if cert.returncode == 0 and b"-----BEGIN CERTIFICATE-----" in cert.stdout:
            anchors.append(cert.stdout)
    if not anchors:
        return system

    destination = harr_config_dir() / "ca" / "system-nss-bundle.pem"
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".ca-", dir=destination.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(system.read_bytes())
            for anchor in anchors:
                output.write(b"\n" + anchor)
        os.chmod(temporary, 0o600)
        os.replace(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return destination


def prepare_jira_env(env: dict[str, str]) -> dict[str, str]:
    """Validate Jira authentication settings without logging secrets."""
    from urllib.parse import urlsplit

    result = dict(env)
    endpoint = result.get("JIRA_URL", "")
    parsed = urlsplit(endpoint)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise SystemExit("Jira URL must be an HTTPS endpoint without embedded credentials")
    host = result.get("JIRA_HOST", "").strip()
    if host:
        if any(ch in host for ch in "/:@ \t\r\n") or host.lower() != parsed.hostname.lower():
            raise SystemExit("JIRA_HOST differs from Jira URL host; upstream MCP cannot safely override Host (requires separate reverse-proxy adapter)")
    mode = result.get("JIRA_AUTH_MODE", "pat").strip().lower()
    if mode == "basic":
        user = result.pop("JIRA_USER_NAME", "")
        password = result.pop("JIRA_USER_PASS", "")
        if not user or not password:
            raise SystemExit("Jira basic auth requires JIRA_USER_NAME and the Harr jira secret")
        result["JIRA_USERNAME"] = user
        result["JIRA_API_TOKEN"] = password
        result.pop("JIRA_PERSONAL_TOKEN", None)
    elif mode == "pat":
        if not result.get("JIRA_PERSONAL_TOKEN"):
            raise SystemExit("Jira PAT auth requires harr secret set jira-pat")
        result.pop("JIRA_USER_PASS", None)
        result.pop("JIRA_USER_NAME", None)
    else:
        raise SystemExit("JIRA_AUTH_MODE must be basic or pat")
    return result


def materialize_jira_nss_client_cert(env: dict[str, str]) -> tuple[dict[str, str], Path | None]:
    """Export a selected NSS client identity into a private runtime directory.

    The private key is never written to repository/config files and is removed
    when the Jira MCP child exits.
    """
    nickname = env.get("JIRA_CLIENT_CERT_NSS", "").strip()
    if not nickname:
        return env, None
    if env.get("JIRA_CLIENT_CERT") or env.get("JIRA_CLIENT_KEY"):
        raise SystemExit("Configure either JIRA_CLIENT_CERT_NSS or PEM client certificate paths, not both")
    if sys.platform != "linux":
        raise SystemExit("JIRA_CLIENT_CERT_NSS is currently supported only on Linux")

    nss_dir = Path(env.get("JIRA_CLIENT_CERT_NSS_DB", str(Path.home() / ".pki" / "nssdb"))).expanduser()
    if not (nss_dir / "cert9.db").is_file():
        raise SystemExit(f"Jira NSS certificate database is missing: {nss_dir}")

    pk12util = shutil.which("pk12util")
    openssl = shutil.which("openssl")
    if not pk12util or not openssl:
        raise SystemExit("Jira NSS client certificate support requires pk12util and openssl")

    runtime_base = Path(os.environ.get("XDG_RUNTIME_DIR", tempfile.gettempdir())) / "harr"
    runtime_base.mkdir(parents=True, exist_ok=True)
    os.chmod(runtime_base, 0o700)
    runtime_dir = Path(tempfile.mkdtemp(prefix="jira-client-", dir=runtime_base))
    os.chmod(runtime_dir, 0o700)

    password_file = runtime_dir / ".p12-password"
    p12_file = runtime_dir / "client.p12"
    cert_file = runtime_dir / "client-cert.pem"
    key_file = runtime_dir / "client-key.pem"
    password_file.write_text(os.urandom(24).hex(), encoding="ascii")
    os.chmod(password_file, 0o600)

    try:
        exported = subprocess.run(
            [pk12util, "-o", str(p12_file), "-n", nickname, "-d", f"sql:{nss_dir}", "-w", str(password_file)],
            stdin=subprocess.DEVNULL, capture_output=True, check=False, timeout=15,
        )
        if exported.returncode != 0:
            raise SystemExit(f"Failed to export Jira client certificate {nickname!r} from NSS")

        for output, args in (
            (cert_file, ["-clcerts", "-nokeys"]),
            (key_file, ["-nocerts", "-nodes"]),
        ):
            converted = subprocess.run(
                [openssl, "pkcs12", "-in", str(p12_file), "-passin", f"file:{password_file}", *args, "-out", str(output)],
                stdin=subprocess.DEVNULL, capture_output=True, check=False, timeout=15,
            )
            if converted.returncode != 0:
                raise SystemExit(f"Failed to prepare Jira client certificate {nickname!r} for TLS")
            os.chmod(output, 0o600)
    except BaseException:
        shutil.rmtree(runtime_dir, ignore_errors=True)
        raise
    finally:
        p12_file.unlink(missing_ok=True)
        password_file.unlink(missing_ok=True)

    result = dict(env)
    result.pop("JIRA_CLIENT_CERT_NSS", None)
    result.pop("JIRA_CLIENT_CERT_NSS_DB", None)
    result["JIRA_CLIENT_CERT"] = str(cert_file)
    result["JIRA_CLIENT_KEY"] = str(key_file)
    return result, runtime_dir


def jira_preflight(env: dict[str, str]) -> int:
    """Probe Jira identity with verified TLS; return status without credential disclosure."""
    import base64
    import ssl
    import urllib.error
    import urllib.request

    url = env["JIRA_URL"].rstrip("/") + "/rest/api/2/myself"
    if env.get("JIRA_AUTH_MODE", "pat").lower() == "basic":
        raw = (env["JIRA_USERNAME"] + ":" + env["JIRA_API_TOKEN"]).encode()
        authorization = "Basic " + base64.b64encode(raw).decode("ascii")
    else:
        authorization = "Bearer " + env["JIRA_PERSONAL_TOKEN"]
    context = ssl.create_default_context(cafile=env.get("SSL_CERT_FILE") or None)
    client_cert = env.get("JIRA_CLIENT_CERT")
    if client_cert:
        context.load_cert_chain(
            certfile=client_cert,
            keyfile=env.get("JIRA_CLIENT_KEY") or None,
            password=env.get("JIRA_CLIENT_KEY_PASSWORD") or None,
        )
    request = urllib.request.Request(url, headers={"Authorization": authorization, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, context=context, timeout=12) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


JIRA_PREFLIGHT_CACHE_VERSION = 1
JIRA_PREFLIGHT_CACHE_TTL_SECONDS = 15 * 60


def jira_preflight_cache_path() -> Path:
    cache_home = os.environ.get("XDG_CACHE_HOME")
    base = Path(cache_home) if cache_home else Path.home() / ".cache"
    return base / "harr" / "jira-preflight.json"


def _file_digest(path: str) -> str:
    try:
        with open(path, "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()
    except OSError:
        return "missing"


def jira_preflight_fingerprint(env: dict[str, str]) -> str:
    """Hash the preflight-relevant inputs; only the digest is ever written to disk."""
    material = hashlib.sha256()
    for name in (
        "JIRA_URL",
        "JIRA_HOST",
        "JIRA_AUTH_MODE",
        "JIRA_USERNAME",
        "JIRA_API_TOKEN",
        "JIRA_PERSONAL_TOKEN",
        "JIRA_CLIENT_CERT_NSS",
        "JIRA_CLIENT_CERT_NSS_DB",
        "JIRA_CLIENT_CERT",
        "JIRA_CLIENT_KEY",
        "JIRA_CLIENT_KEY_PASSWORD",
    ):
        value = env.get(name, "")
        material.update(name.encode("utf-8") + b"\0" + str(value).encode("utf-8") + b"\0")
    for name in ("SSL_CERT_FILE", "JIRA_CLIENT_CERT", "JIRA_CLIENT_KEY"):
        value = env.get(name, "")
        if value:
            material.update(
                name.encode("utf-8") + b"\0file\0" + _file_digest(value).encode("ascii") + b"\0"
            )
    return material.hexdigest()


def _read_jira_preflight_cache(path: Path) -> dict | None:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return document if isinstance(document, dict) else None


def _write_jira_preflight_cache(path: Path, payload: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd, temporary = tempfile.mkstemp(prefix=".jira-preflight-", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, sort_keys=True)
            os.chmod(temporary, 0o600)
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
    except OSError:
        # The cache is a latency optimization only; a read-only cache dir must
        # never prevent the Jira MCP from starting.
        pass


def cached_jira_preflight(env: dict[str, str], fingerprint: str | None = None) -> int:
    """Run the Jira credential probe, reusing a recent successful result.

    The probe runs before every Jira MCP spawn; a gateway catalog refresh or a
    new host session would otherwise pay another network round trip (up to the
    12s timeout) just to relaunch the same server with the same inputs.
    """
    key = fingerprint or jira_preflight_fingerprint(env)
    cache_path = jira_preflight_cache_path()
    cached = _read_jira_preflight_cache(cache_path)
    if cached is not None:
        checked_at = cached.get("checked_at")
        if (
            cached.get("version") == JIRA_PREFLIGHT_CACHE_VERSION
            and cached.get("fingerprint") == key
            and cached.get("status") == 200
            and isinstance(checked_at, (int, float))
            and not isinstance(checked_at, bool)
            and 0 <= time.time() - checked_at < JIRA_PREFLIGHT_CACHE_TTL_SECONDS
        ):
            return 200
    status = jira_preflight(env)
    if status == 200:
        _write_jira_preflight_cache(
            cache_path,
            {
                "version": JIRA_PREFLIGHT_CACHE_VERSION,
                "fingerprint": key,
                "status": status,
                "checked_at": time.time(),
            },
        )
    return status


def run_server(args: argparse.Namespace, data: dict) -> None:
    server = server_by_name(data, args.name)
    if server.get("transport") == "http":
        raise SystemExit(
            f"MCP {server['name']} is a remote HTTP server reached directly by LeanCTX; no local runner command exists"
        )
    # Gateway memento env vars belong to the gateway process only; the real
    # upstream receives its own wired credential via service_secret_env below.
    env = {key: value for key, value in os.environ.items() if not key.startswith("LEAN_CTX_SECRET_")}
    forbidden = {
        secret.get("target", {}).get("name")
        for secret in server.get("secrets", [])
        if secret.get("target", {}).get("kind") == "env"
    }
    forbidden.discard(None)
    env_path = harr_config_dir() / "mcp" / f"{server['name']}.env"
    if server.get("env_template") and not env_path.exists():
        raise SystemExit(f"MCP {server['name']} configuration is missing: {env_path}")
    env.update(load_env_file(env_path, forbidden))
    env.update(runtime_env(server))
    # Instance identity must be supplied by Harr, not inherited from callers.
    env.pop("HARR_EIN_INSTANCE", None)
    env.pop("HARR_EIN_EXECUTABLE", None)
    if server.get("ein_instance"):
        from ein_instances import prepare_instance_runtime_env
        try:
            env = prepare_instance_runtime_env(str(server["ein_instance"]), env)
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
    env.update(service_secret_env(server))
    if server.get("trust_store") == "system":
        bundle = system_trust_bundle()
        if bundle:
            env["SSL_CERT_FILE"] = str(bundle)
            env["REQUESTS_CA_BUNDLE"] = str(bundle)
    jira_runtime_dir: Path | None = None
    if server["name"] == "jira":
        env = prepare_jira_env(env)
        # Fingerprint the durable configuration before materializing the
        # per-spawn temporary client-certificate paths.
        preflight_fingerprint = jira_preflight_fingerprint(env)
        env, jira_runtime_dir = materialize_jira_nss_client_cert(env)
        try:
            status = cached_jira_preflight(env, preflight_fingerprint)
            if status != 200:
                raise SystemExit(f"Jira credential preflight failed (HTTP {status}); MCP was not started")
        except BaseException:
            if jira_runtime_dir:
                shutil.rmtree(jira_runtime_dir, ignore_errors=True)
            raise
    cmd = runtime_command(server)
    if os.name == "nt" or jira_runtime_dir is not None:
        try:
            raise SystemExit(subprocess.call(cmd, env=env))
        finally:
            if jira_runtime_dir:
                shutil.rmtree(jira_runtime_dir, ignore_errors=True)
    os.execvpe(cmd[0], cmd, env)


def memento_var(secret_id: str) -> str:
    return "LEAN_CTX_SECRET_" + secret_id.encode("utf-8").hex().upper()


def read_workspace_state(real: str | Path, store: Path) -> dict:
    result = workspace_admin(real, "show", str(store))
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or result.stdout.strip() or f"cannot read Workspace {store}")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"invalid Workspace JSON from LeanCTX: {exc}") from exc


def workspace_warnings(state: dict) -> list[dict]:
    status_messages = {
        "missing": ("workspace-root-missing", "Configured Workspace root is missing and inactive.", True),
        "unavailable": ("workspace-root-unavailable", "Configured Workspace root is unavailable and inactive.", False),
        "unsafe": ("workspace-root-unsafe", "Configured Workspace root no longer resolves to a safe active directory.", False),
        "identity_mismatch": ("workspace-root-identity-mismatch", "Configured Git checkout identity no longer matches this Workspace root.", True),
        "sibling_worktree": ("workspace-root-sibling-worktree", "Legacy sibling worktree is inactive Workspace authority.", True),
    }
    warnings: list[dict] = []
    statuses = state.get("additional_statuses")
    if not isinstance(statuses, list):
        return warnings
    for status in statuses:
        if not isinstance(status, dict):
            continue
        configured = status.get("configured")
        root_state = status.get("state")
        if not isinstance(configured, str) or root_state not in status_messages:
            continue
        code, message, removable = status_messages[root_state]
        warning = {
            "code": code,
            "path": configured,
            "state": root_state,
            "message": message,
        }
        if removable:
            warning["remove_command"] = shlex.join(["harr", "workspace", "remove", configured])
        warnings.append(warning)
    return warnings


def with_workspace_warnings(payload: dict) -> dict:
    warnings = workspace_warnings(payload)
    if warnings:
        payload["warnings"] = warnings
    else:
        payload.pop("warnings", None)
    return payload


def workspace_lifecycle_lock(*, exclusive: bool = False, inheritable: bool = False) -> WorkspaceLifecycleLock:
    return WorkspaceLifecycleLock(exclusive=exclusive, inheritable=inheritable)


WORKTREE_OWNERS_SCHEMA_VERSION = 1


class WorktreeOwnerLock:
    """Short exclusive lock for one owner-registry read-modify-write.

    Deliberately separate from ``WorkspaceLifecycleLock``: a strict MCP server
    holds the lifecycle lock shared for its whole runtime, so an exclusive
    owner claim on it would wedge against every active session. This lock is
    acquired for a single registry update and released immediately.
    """

    def __init__(self) -> None:
        self.path = harr_config_dir() / "worktree-owners.lock"
        self.fd: int | None = None

    def __enter__(self) -> "WorktreeOwnerLock":
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        flags = os.O_RDWR | os.O_CREAT
        if os.name == "posix":
            flags |= getattr(os, "O_NOFOLLOW", 0)
        self.fd = os.open(self.path, flags, 0o600)
        if os.name == "posix":
            os.fchmod(self.fd, 0o600)
            import fcntl

            fcntl.flock(self.fd, fcntl.LOCK_EX)
        elif os.name == "nt":
            import msvcrt

            msvcrt.locking(self.fd, msvcrt.LK_LOCK, 1)
        else:
            os.close(self.fd)
            self.fd = None
            raise RuntimeError(f"worktree owner locking is unsupported on {os.name}")
        return self

    def __exit__(self, *exc: object) -> bool:
        if self.fd is not None:
            if os.name == "nt":
                import msvcrt

                try:
                    msvcrt.locking(self.fd, msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
            os.close(self.fd)
            self.fd = None
        return False


def owner_registry_paths() -> tuple[Path, Path]:
    directory = harr_config_dir()
    return directory / "worktree-owners.json", directory / "worktree-owners.lock"


def owner_record_key(checkout_key: str, checkout_generation: str | None) -> str:
    payload = json.dumps(
        [checkout_key, checkout_generation], ensure_ascii=False, separators=(",", ":")
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def read_owner_registry() -> dict:
    """Read the cooperative owner registry; a missing file is an empty one.

    A corrupt file or an unknown schema is never treated as empty: the caller
    must fix the registry instead of silently losing ownership notes.
    """
    path, _ = owner_registry_paths()
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"schema_version": WORKTREE_OWNERS_SCHEMA_VERSION, "owners": {}}
    except OSError as exc:
        raise SystemExit(f"cannot read worktree owner registry {path}: {exc}") from exc
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"corrupt worktree owner registry {path}: {exc}") from exc
    if (
        not isinstance(value, dict)
        or type(value.get("schema_version")) is not int
        or value["schema_version"] != WORKTREE_OWNERS_SCHEMA_VERSION
    ):
        raise SystemExit(f"unsupported worktree owner registry schema in {path}")
    owners = value.get("owners")
    if not isinstance(owners, dict):
        raise SystemExit(f"corrupt worktree owner registry {path}: owners must be an object")
    return {"schema_version": WORKTREE_OWNERS_SCHEMA_VERSION, "owners": owners}


def write_owner_registry_atomic(registry: dict) -> None:
    path, _ = owner_registry_paths()
    directory = path.parent
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    payload = json.dumps(registry, ensure_ascii=False, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".worktree-owners-", suffix=".tmp", dir=str(directory))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        path.chmod(0o600)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def resolve_registered_owner_binding(
    real: str | Path, project: str | None, root: str
) -> tuple[str, dict]:
    """Read-only lookup of the effective active Workspace binding for ``root``.

    Never creates, reconciles, syncs or repairs a Workspace, and never reads
    the Rust sidecar directly: the state comes from ``workspace-admin show``.
    The given root must exactly match a registered root of the selected
    Workspace — a sibling, descendant or unregistered path is an error, and a
    stale or inactive binding never grants anything.
    """
    if project is not None and not str(project).strip():
        raise SystemExit("--project must be a directory inside the Workspace primary root")
    primary = workspace_root(Path(project).expanduser() if project else None)
    store = workspace_store_path(primary)
    if not store.exists():
        matched = find_workspace_store_by_checkout(real, primary)
        if matched is None:
            raise SystemExit(
                f"no Harr Workspace store is registered for project {primary}; "
                "register it first with 'harr workspace sync'"
            )
        store = matched
    state = read_workspace_state(real, store)

    configured_roots = []
    if isinstance(state.get("primary"), str):
        configured_roots.append(state["primary"])
    additional = state.get("additional")
    if isinstance(additional, list):
        configured_roots.extend(entry for entry in additional if isinstance(entry, str))

    candidate = str(Path(root).expanduser().resolve(strict=False))
    if candidate not in configured_roots:
        raise SystemExit(
            f"Workspace root {candidate} is not exactly registered in {store}; "
            "owner notes apply only to registered roots, never to siblings or descendants"
        )

    bindings = state.get("checkout_bindings")
    binding = bindings.get(candidate) if isinstance(bindings, dict) else None
    if not isinstance(binding, dict):
        raise SystemExit(
            f"Workspace root {candidate} has no persisted checkout binding in {store}"
        )

    statuses: dict[str, str] = {}
    primary_status = state.get("primary_status")
    if isinstance(primary_status, dict):
        statuses[primary_status.get("configured", state["primary"])] = str(
            primary_status.get("state", "")
        )
    additional_statuses = state.get("additional_statuses")
    if isinstance(additional_statuses, list):
        for status in additional_statuses:
            if isinstance(status, dict) and isinstance(status.get("configured"), str):
                statuses[status["configured"]] = str(status.get("state", ""))

    if statuses.get(candidate) != "active":
        raise SystemExit(
            f"Workspace root {candidate} is not an effective active binding "
            f"(state: {statuses.get(candidate, 'unknown')})"
        )
    return candidate, binding


def workspace_owner_command(args: argparse.Namespace) -> None:
    """Cooperative per-checkout owner note: get, claim, release.

    The marker is a note, not a lease: no expiry, no heartbeat, no fencing.
    ``take_over_from`` asserts the user already agreed to the transfer; the
    comparison is on owner ID under the short registry lock, never on time.
    """
    real = Path(args.real).expanduser().resolve()
    if not real.is_file():
        raise SystemExit(f"LeanCTX binary not found: {real}")
    if len(args.paths) != 2 or args.paths[0] not in {"get", "claim", "release"}:
        raise SystemExit(
            "workspace owner requires an operation (get|claim|release) and exactly one root path"
        )
    operation, raw_root = args.paths
    binding_root, binding = resolve_registered_owner_binding(real, args.project, raw_root)
    checkout_key = binding.get("checkout_key")
    if not isinstance(checkout_key, str) or not checkout_key:
        raise SystemExit(f"Workspace binding for {binding_root} has no checkout key")
    generation = binding.get("checkout_generation")
    key = owner_record_key(checkout_key, generation if isinstance(generation, str) else None)

    if operation == "get":
        registry = read_owner_registry()
        record = registry["owners"].get(key)
        print(json.dumps({
            "root": binding_root,
            "checkoutKey": checkout_key,
            "checkoutGeneration": generation,
            "owner": record if isinstance(record, dict) else None,
        }, ensure_ascii=False, indent=2))
        return

    owner_id = (args.owner_id or "").strip()
    if not owner_id:
        raise SystemExit(f"workspace owner {operation} requires --owner-id")
    owner_label: str | None = None
    take_over_from: str | None = None
    if operation == "claim":
        owner_label = (args.owner_label or "").strip() or owner_id
        take_over_from = (args.take_over_from or "").strip() or None

    with WorktreeOwnerLock():
        registry = read_owner_registry()
        owners = registry["owners"]
        current = owners.get(key)
        if current is not None and not isinstance(current, dict):
            raise SystemExit(f"corrupt worktree owner record for {binding_root} in registry")

        if operation == "release":
            if current is None:
                result = {"status": "absent", "root": binding_root, "owner": None}
            elif current.get("owner_id") != owner_id:
                result = {"status": "not_owner", "root": binding_root, "owner": current}
            else:
                del owners[key]
                write_owner_registry_atomic(registry)
                result = {"status": "released", "root": binding_root, "owner": None}
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return

        now = datetime.now(timezone.utc).isoformat()
        if current is None:
            record = {
                "checkout_key": checkout_key,
                "checkout_generation": generation,
                "owner_id": owner_id,
                "owner_label": owner_label,
                "last_seen_at": now,
            }
            owners[key] = record
            write_owner_registry_atomic(registry)
            result = {"status": "claimed", "root": binding_root, "owner": record}
        elif current.get("owner_id") == owner_id:
            # Same owner updating its note: comparing IDs, not timestamps, so
            # an update never creates a takeover conflict with itself.
            record = {**current, "owner_label": owner_label, "last_seen_at": now}
            owners[key] = record
            write_owner_registry_atomic(registry)
            result = {"status": "reclaimed", "root": binding_root, "owner": record}
        elif take_over_from is None:
            result = {
                "status": "confirmation_required",
                "root": binding_root,
                "owner": current,
            }
        elif current.get("owner_id") == take_over_from:
            record = {
                "checkout_key": checkout_key,
                "checkout_generation": generation,
                "owner_id": owner_id,
                "owner_label": owner_label,
                "last_seen_at": now,
            }
            owners[key] = record
            write_owner_registry_atomic(registry)
            result = {
                "status": "transferred",
                "root": binding_root,
                "owner": record,
                "previousOwner": current,
                "note": (
                    f"Worktree ранее был отмечен за задачей "
                    f"'{current.get('owner_label') or current.get('owner_id')}'. "
                    "С вашего согласия отметка передана текущей задаче."
                ),
            }
        else:
            result = {"status": "owner_changed", "root": binding_root, "owner": current}
        print(json.dumps(result, ensure_ascii=False, indent=2))


def _workspace_prune_directory() -> Path | None:
    directory = harr_config_dir() / "workspaces"
    try:
        metadata = directory.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise RuntimeError(f"Harr Workspace store path is not a real directory: {directory}")
    if os.name == "posix" and (metadata.st_uid != os.getuid() or metadata.st_mode & 0o077):
        raise RuntimeError(f"Harr Workspace store directory has unsafe owner or permissions: {directory}")
    return directory


def _workspace_prune_files(directory: Path) -> list[str]:
    names: set[str] = set()
    for entry in directory.iterdir():
        if WORKSPACE_STORE_NAME.fullmatch(entry.name):
            names.add(entry.name)
            continue
        match = WORKSPACE_SIDECAR_NAME.fullmatch(entry.name)
        if match:
            names.add(match.group(1))
    return sorted(names)


def _inspect_workspace_prune_file(path: Path) -> os.stat_result | None:
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
        raise ValueError(f"managed store member is not a regular non-symlink file: {path.name}")
    if os.name == "posix" and metadata.st_uid != os.getuid():
        raise ValueError(f"managed store member has a different owner: {path.name}")
    return metadata


def _read_workspace_prune_json(path: Path, *, limit: int = 4 * 1024 * 1024) -> dict:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    try:
        metadata = os.fstat(fd)
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError(f"managed store member is not a regular file: {path.name}")
        if os.name == "posix" and metadata.st_uid != os.getuid():
            raise ValueError(f"managed store member has a different owner: {path.name}")
        if metadata.st_size > limit:
            raise ValueError(f"managed store member is too large to inspect: {path.name}")
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            fd = -1
            payload = stream.read(limit + 1)
        if len(payload) > limit:
            raise ValueError(f"managed store member is too large to inspect: {path.name}")
        value = json.loads(payload)
        if not isinstance(value, dict):
            raise ValueError(f"Workspace store is not a JSON object: {path.name}")
        return value
    finally:
        if fd >= 0:
            os.close(fd)


def _workspace_primary_git_dir(metadata_path: Path, state: dict) -> Path | None:
    try:
        metadata = _read_workspace_prune_json(metadata_path)
    except FileNotFoundError:
        return None
    versions = metadata.get("versions")
    if metadata.get("schema_version") != 2 or not isinstance(versions, list):
        raise ValueError(f"unsupported Workspace metadata: {metadata_path.name}")
    matches = [
        item for item in versions
        if isinstance(item, dict)
        and item.get("workspace_id") == state.get("id")
        and item.get("revision") == state.get("revision")
    ]
    if len(matches) != 1:
        raise ValueError(f"Workspace metadata does not match the current store revision: {metadata_path.name}")
    bindings = matches[0].get("checkout_bindings")
    if not isinstance(bindings, dict):
        raise ValueError(f"Workspace metadata has no checkout bindings: {metadata_path.name}")
    primary = state.get("primary")
    binding = bindings.get(primary) if isinstance(primary, str) else None
    if binding is None:
        return None
    if not isinstance(binding, dict) or not isinstance(binding.get("git_dir"), str):
        raise ValueError(f"Workspace primary checkout binding is invalid: {metadata_path.name}")
    git_dir = Path(binding["git_dir"])
    if not git_dir.is_absolute():
        raise ValueError(f"Workspace primary Git directory is not absolute: {metadata_path.name}")
    return git_dir


def _path_entry_exists(path: Path) -> bool:
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def _workspace_prune_plan(directory: Path | None, *, full_reset: bool) -> list[dict]:
    if directory is None:
        return []
    plan: list[dict] = []
    for name in _workspace_prune_files(directory):
        store = directory / name
        metadata_path = directory / f"{name}.meta"
        lock_path = directory / f"{name}.lock"
        files = [path for path in (store, metadata_path, lock_path) if _path_entry_exists(path)]
        item = {"store": str(store), "files": [path.name for path in files]}
        if not files:
            continue
        try:
            for path in files:
                _inspect_workspace_prune_file(path)
        except (OSError, ValueError) as exc:
            item.update(status="blocked", reason="unsafe-store-file", error=str(exc))
            plan.append(item)
            continue
        if full_reset:
            item.update(status="planned", reason="full-reset")
            plan.append(item)
            continue
        if not store.exists():
            item.update(status="planned", reason="orphaned-sidecar")
            plan.append(item)
            continue
        try:
            state = _read_workspace_prune_json(store)
            primary = state.get("primary")
            workspace_id = state.get("id")
            revision = state.get("revision")
            additional = state.get("additional")
            if (
                not isinstance(primary, str)
                or not Path(primary).is_absolute()
                or not isinstance(workspace_id, str)
                or not workspace_id
                or not isinstance(revision, int)
                or isinstance(revision, bool)
                or revision < 1
                or not isinstance(additional, list)
                or not all(isinstance(path, str) for path in additional)
            ):
                raise ValueError("Workspace store has invalid core fields")
            if _path_entry_exists(Path(primary)):
                item.update(status="retained", reason="primary-path-present")
                plan.append(item)
                continue
            primary_git_dir = _workspace_primary_git_dir(metadata_path, state) if metadata_path.exists() else None
            if primary_git_dir is not None and _path_entry_exists(primary_git_dir):
                item.update(status="retained", reason="git-admin-directory-present")
                plan.append(item)
                continue
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            item.update(status="blocked", reason="workspace-state-unavailable", error=str(exc))
            plan.append(item)
            continue
        item.update(status="planned", reason="primary-and-git-admin-missing")
        plan.append(item)
    return plan


def _sync_workspace_prune_directory(directory: Path) -> None:
    if os.name != "posix":
        return
    fd = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def workspace_prune_command(args: argparse.Namespace) -> None:
    full_reset = bool(args.full_reset)
    if args.paths:
        raise SystemExit("workspace prune does not accept paths")
    if args.dry_run:
        try:
            directory = _workspace_prune_directory()
            plan = _workspace_prune_plan(directory, full_reset=full_reset)
        except (OSError, RuntimeError) as exc:
            print(json.dumps({
                "mode": "all" if full_reset else "prune",
                "dry_run": True,
                "results": [{"status": "blocked", "reason": "unsafe-store-directory", "error": str(exc)}],
            }, ensure_ascii=False, indent=2))
            raise SystemExit(1) from exc
    else:
        try:
            with workspace_lifecycle_lock(exclusive=True):
                directory = _workspace_prune_directory()
                plan = _workspace_prune_plan(directory, full_reset=full_reset)
                if full_reset and any(item["status"] == "blocked" for item in plan):
                    for item in plan:
                        if item["status"] == "planned":
                            item.update(status="blocked", reason="full-reset-preflight-failed")
                elif directory is not None:
                    for item in plan:
                        if item["status"] != "planned":
                            continue
                        store = Path(item["store"])
                        deleted: list[str] = []
                        try:
                            for path in (store, Path(f"{store}.meta"), Path(f"{store}.lock")):
                                if _path_entry_exists(path):
                                    path.unlink()
                                    deleted.append(path.name)
                            item.update(status="removed", files=deleted)
                        except OSError as exc:
                            item.update(status="blocked", reason="delete-failed", error=str(exc), files=deleted)
                    if any(item.get("status") == "removed" for item in plan):
                        try:
                            _sync_workspace_prune_directory(directory)
                        except OSError as exc:
                            plan.append({
                                "status": "blocked",
                                "reason": "directory-sync-failed",
                                "error": str(exc),
                            })
        except WorkspaceLifecycleBusy as exc:
            print(json.dumps({
                "mode": "all" if full_reset else "prune",
                "dry_run": False,
                "results": [{"status": "blocked", "reason": "busy", "error": str(exc)}],
            }, ensure_ascii=False, indent=2))
            raise SystemExit(1) from exc
        except (OSError, RuntimeError) as exc:
            print(json.dumps({
                "mode": "all" if full_reset else "prune",
                "dry_run": False,
                "results": [{"status": "blocked", "reason": "unsafe-store-directory", "error": str(exc)}],
            }, ensure_ascii=False, indent=2))
            raise SystemExit(1) from exc
    summary = {
        status: sum(item.get("status") == status for item in plan)
        for status in ("planned", "removed", "retained", "blocked")
    }
    print(json.dumps({
        "mode": "all" if full_reset else "prune",
        "dry_run": bool(args.dry_run),
        "results": plan,
        "summary": summary,
    }, ensure_ascii=False, indent=2))
    if any(item.get("status") == "blocked" for item in plan):
        raise SystemExit(1)


def workspace_command(args: argparse.Namespace) -> None:
    if args.action == "prune":
        if args.project is not None or args.expected_revision is not None:
            raise SystemExit("--project and --expected-revision do not apply to workspace prune")
        workspace_prune_command(args)
        return
    if args.action == "owner":
        # Owner notes branch before any path that calls ensure_workspace_store():
        # a get/claim against a missing or inactive binding must stay a
        # read-only error, never create or reconcile a Workspace.
        workspace_owner_command(args)
        return
    if args.dry_run or args.full_reset:
        raise SystemExit("--dry-run and --all apply only to workspace prune")
    real = Path(args.real).expanduser().resolve()
    if not real.is_file():
        raise SystemExit(f"LeanCTX binary not found: {real}")
    if args.action == "list":
        rows: list[dict] = []
        for store in sorted(workspace_store_dir().glob("*.json")):
            try:
                state = read_workspace_state(real, store)
            except SystemExit as exc:
                rows.append({
                    "store": str(store),
                    "status": "error",
                    "error": str(exc),
                })
                continue
            rows.append(with_workspace_warnings({"store": str(store), "status": "ok", **state}))
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return

    primary = workspace_root(Path(args.project).expanduser() if args.project else None)
    if args.action == "rebind":
        # Explicit user-declared repair of a stale primary checkout binding.
        # Must NOT pass through ensure_workspace_store(): its binding-match gate
        # is exactly the failure this verb repairs. Store resolution is by the
        # deterministic primary-path store name; identity guards live in the
        # Rust `workspace-admin rebind` verb.
        if len(args.paths) != 1:
            raise SystemExit("workspace rebind requires exactly one path")
        target = Path(args.paths[0]).expanduser()
        target = target if target.is_absolute() else Path.cwd() / target
        target = target.resolve(strict=False)
        if target != primary:
            raise SystemExit(
                "workspace rebind repairs the primary root of the current workspace; "
                f"pass the primary root ({primary}) or run from its checkout"
            )
        store = workspace_store_path(primary)
        if not store.exists():
            raise SystemExit(
                f"No Harr Workspace store for {primary}; run: harr workspace sync {primary}"
            )
        result = workspace_admin(real, "rebind", str(store), str(primary))
        if result.returncode != 0:
            raise SystemExit(result.stderr.strip() or result.stdout.strip() or "workspace rebind failed")
        outcome = json.loads(result.stdout)
        print(json.dumps({"store": str(store), **outcome}, ensure_ascii=False, indent=2))
        return
    if args.action == "remove":
        # Removal only ever drops authority, so it must stay reachable from a
        # store whose primary binding is stale — that state is exactly when the
        # documented remove+sync fallback is needed.
        store = workspace_store_path(primary)
        if not store.exists():
            raise SystemExit(f"No Harr Workspace store for {primary}")
    else:
        store = ensure_workspace_store(real, primary)
    state = read_workspace_state(real, store)
    if args.action == "show":
        payload = {"store": str(store), **state}
        configured_primary = state.get("primary")
        if isinstance(configured_primary, str) and Path(configured_primary).resolve(strict=False) != primary:
            payload["activePrimary"] = str(primary)
            payload["primaryStatus"] = "moved"
        else:
            payload["activePrimary"] = str(primary)
            payload["primaryStatus"] = "active"
        print(json.dumps(with_workspace_warnings(payload), ensure_ascii=False, indent=2))
        return

    def resolve_target(raw: str, *, require_directory: bool = True) -> Path:
        target = Path(raw).expanduser()
        if not target.is_absolute():
            target = Path.cwd() / target
        target = target.resolve(strict=False)
        if require_directory and not target.is_dir():
            raise SystemExit(f"Workspace root is not a directory: {target}")
        return target

    if args.action == "sync":
        if not args.paths:
            raise SystemExit("workspace sync requires at least one path")
        primary_path = primary
        existing = {str(Path(path).resolve()) for path in state.get("additional", [])}
        seen: set[str] = set()
        added: list[str] = []
        skipped: list[dict[str, str]] = []
        for raw in args.paths:
            target = resolve_target(raw)
            target_text = str(target)
            if target == primary_path:
                skipped.append({"path": target_text, "reason": "primary"})
                continue
            if target_text in seen:
                skipped.append({"path": target_text, "reason": "duplicate-input"})
                continue
            seen.add(target_text)
            if target_text in existing:
                skipped.append({"path": target_text, "reason": "already-present"})
                continue
            result = workspace_admin(real, "add", str(store), target_text, str(state["revision"]))
            if result.returncode != 0:
                message = result.stderr.strip() or result.stdout.strip() or f"workspace add failed: {target_text}"
                raise SystemExit(message)
            state = json.loads(result.stdout)
            existing.add(target_text)
            added.append(target_text)
        payload = {"store": str(store), **state, "sync": {"added": added, "skipped": skipped}}
        print(json.dumps(with_workspace_warnings(payload), ensure_ascii=False, indent=2))
        return

    if len(args.paths) != 1:
        raise SystemExit(f"workspace {args.action} requires exactly one path")
    operation = "add" if args.action == "add" else "remove"
    target = resolve_target(args.paths[0], require_directory=operation == "add")
    expected_revision = args.expected_revision if args.expected_revision is not None else int(state["revision"])
    result = workspace_admin(real, operation, str(store), str(target), str(expected_revision))
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or result.stdout.strip() or f"workspace {operation} failed")
    updated = json.loads(result.stdout)
    print(json.dumps(with_workspace_warnings({"store": str(store), **updated}), ensure_ascii=False, indent=2))


def _overlay_modules() -> tuple[object | None, object | None]:
    """Lazy import of the project overlay modules; missing modules = legacy path."""
    try:
        import project_overlay as overlay
        import profiles as profiles_mod
    except ImportError:
        return None, None
    return overlay, profiles_mod


def _export_registry_secrets(env: dict, data: dict) -> None:
    secret_root = harr_config_dir() / "secrets"
    for _, secret in secret_records(data):
        path = secret_root / secret["file"]
        if not path.is_file():
            continue
        value = path.read_text(encoding="utf-8").strip()
        if value:
            env[memento_var(secret["memento_id"])] = value


def _export_secret_ids(env: dict, references: list[dict]) -> None:
    """Export exactly the memento ids the session config wires — nothing else."""
    secret_root = harr_config_dir() / "secrets"
    for reference in references:
        path = secret_root / str(reference["file"])
        if not path.is_file():
            continue
        value = path.read_text(encoding="utf-8").strip()
        if value:
            env[memento_var(str(reference["memento_id"]))] = value


def _session_project(data: dict) -> dict | None:
    """Resolve the nearest project overlay for the session cwd.

    Returns None when there is no manifest, the overlay modules are missing, or
    the manifest is untrusted — each of those keeps the global behavior. An
    invalid manifest raises ProjectOverlayError (fail-closed, safe ids only)."""
    overlay, _ = _overlay_modules()
    if overlay is None:
        return None
    manifest_path = overlay.find_manifest(Path.cwd())
    if manifest_path is None:
        return None
    manifest = overlay.load_manifest(manifest_path)
    root = Path(manifest["root"])
    if not overlay.is_trusted(root, harr_config_dir(), manifest["digest"]):
        print(
            f"harr project overlay: untrusted {manifest_path}; approve with: harr mcp project trust",
            file=sys.stderr,
        )
        return None
    return {"overlay": overlay, "manifest": manifest, "root": root}


def effective_servers(data: dict, session: dict) -> tuple[list[dict], list[dict]]:
    """Merge the global selection with the trusted project overlay.

    Returns (gateway entries, secret references). Secret bytes are never
    copied; unknown providers, name conflicts, and unbound/disabled profiles
    fail closed. v1 project instances select http providers only; a disable
    entry turns off any inherited instance."""
    overlay = session["overlay"]
    manifest = session["manifest"]
    profiles_mod = _overlay_modules()[1]
    assert profiles_mod is not None
    config_dir = harr_config_dir()
    project = overlay.project_key(session["root"])
    providers = data.get("providers", {})

    merged: dict[str, dict] = {server["name"]: dict(server) for server in data["servers"]}
    secret_refs: list[dict] = []

    for name, inst in manifest["instances"].items():
        profile_doc = None
        if inst["profile"]:
            profile_doc = profiles_mod.get_profile(profiles_mod.profiles_dir(config_dir), inst["profile"])
            if profile_doc is None:
                raise SystemExit(f"instance {name}: unknown profile {inst['profile']}")
            if profile_doc.get("state") != "enabled":
                raise SystemExit(f"instance {name}: profile {inst['profile']} is disabled")
            if project not in profile_doc.get("bound_projects", []):
                raise SystemExit(f"instance {name}: profile {inst['profile']} is not bound to this project")
        if not inst["enabled"] and inst["provider"] is None:
            merged.pop(name, None)
            continue
        provider = providers.get(inst["provider"] or "")
        if provider is None:
            raise SystemExit(f"instance {name}: unknown provider {inst['provider']}")
        if name in merged:
            raise SystemExit(f"instance {name}: name conflicts with an existing instance")
        if provider.get("transport") != "http":
            raise SystemExit(f"instance {name}: project selection supports http providers only")
        entry: dict = {"name": name, "transport": "http", "enabled": True, "headers": {}}
        if inst["profile"]:
            entry["profile"] = inst["profile"]
        if provider.get("profile_endpoint"):
            if profile_doc is None:
                raise SystemExit(f"instance {name}: provider requires a bound profile for its endpoint")
            entry["url"] = profile_doc.get("endpoint")
        else:
            entry["url"] = provider.get("url")
        if not entry["url"]:
            raise SystemExit(f"instance {name}: provider has no endpoint")
        if provider.get("oauth"):
            entry["oauth"] = True
        if profile_doc and profile_doc.get("secret"):
            if entry.get("oauth"):
                raise SystemExit(
                    f"instance {name}: profile supplies a secret but the provider uses OAuth; "
                    "bind it to a token-based provider (the gateway cannot carry both)"
                )
            entry["secret_headers"] = {
                "Authorization": {
                    "id": profile_doc["secret"]["memento_id"],
                    "format": "Bearer {secret}",
                }
            }
            secret_refs.append({
                "memento_id": profile_doc["secret"]["memento_id"],
                "file": profile_doc["secret"]["file"],
            })
        merged[name] = entry

    for name, ext in manifest["extensions"].items():
        if name in merged:
            raise SystemExit(f"extension {name}: name conflicts with an existing instance")
        merged[name] = {"name": name, "transport": "http", "enabled": True, "url": ext["url"], "headers": {}}

    # Collect the surviving instances' secret references only after the
    # overlay merge — a disabled instance must not export its secret.
    seen_refs: set[tuple[str, str]] = set()
    for server in merged.values():
        for secret in server.get("secrets", []):
            ref = {"memento_id": secret.get("memento_id"), "file": secret.get("file")}
            key = (str(ref["memento_id"]), str(ref["file"]))
            if key not in seen_refs:
                seen_refs.add(key)
                secret_refs.append(ref)

    # Registry-shaped entries (global selection) render through the standard
    # gateway entry path; overlay instances/extensions are already normalized.
    rendered: list[dict] = []
    for entry in merged.values():
        if "runtime" in entry:
            rendered.append(gateway_entry_from_server(entry, "harr-mcp-run"))
        else:
            rendered.append(entry)
    return rendered, secret_refs


GATEWAY_SESSION_FORMAT = 1
SESSION_BASE_CONFIG = HERE.parent / "leanctx" / "config.base.toml"


def harr_platform() -> str:
    if os.name == "nt":
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def _inherit_global_tuning() -> tuple[list[str], list[str]]:
    """Carry allow_paths/shell_allowlist_extra from the global rendered config.

    Session configs are rendered from the pristine base template; without this
    they would silently drop the installer's PathJail readability allowances."""
    try:
        import tomllib
    except ImportError:  # pragma: no cover (py<3.11 has no session configs)
        return [], []
    base = os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config")
    global_path = Path(base) / "lean-ctx" / "config.toml"
    if not global_path.is_file():
        return [], []
    try:
        doc = tomllib.loads(global_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return [], []
    allow_paths: list[str] = []
    raw_paths = doc.get("allow_paths")
    if isinstance(raw_paths, list):
        allow_paths = [str(item) for item in raw_paths if isinstance(item, str)]
    allowlist: list[str] = []
    for table in doc.values():
        if isinstance(table, dict) and isinstance(table.get("shell_allowlist_extra"), list):
            allowlist = [str(item) for item in table["shell_allowlist_extra"] if isinstance(item, str)]
    return allow_paths, allowlist


def _session_config(data: dict, session: dict) -> tuple[Path, list[dict]]:
    """Render the per-project session gateway config.

    The cache key hashes the registry, manifest digest, trust digest and
    profile states — any instance-config or credential-binding change yields a
    new config, so new sessions pick the change up deterministically."""
    overlay = session["overlay"]
    profiles_mod = _overlay_modules()[1]
    assert profiles_mod is not None
    entries, secret_refs = effective_servers(data, session)
    registry_digest = hashlib.sha256(
        json.dumps(data, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()
    fingerprint = profiles_mod.profile_fingerprint(profiles_mod.profiles_dir(harr_config_dir()))
    trust_digest = overlay.trusted_digest(session["root"], harr_config_dir()) or ""
    key_material = json.dumps(
        [
            GATEWAY_SESSION_FORMAT,
            overlay.project_key(session["root"]),
            registry_digest,
            session["manifest"]["digest"],
            trust_digest,
            fingerprint,
        ],
        sort_keys=True,
    )
    key = hashlib.sha256(key_material.encode("utf-8")).hexdigest()[:16]
    directory = harr_config_dir() / "mcp-sessions" / key
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        directory.chmod(0o700)
    except OSError:
        pass

    text = Path(SESSION_BASE_CONFIG).read_text(encoding="utf-8")
    allow_paths, allowlist = _inherit_global_tuning()
    if not allowlist:
        allowlist = shell_allowlist(harr_platform())
    rendered_paths = ",\n".join(f"    {toml_string(item)}" for item in allow_paths)
    rendered_allowlist = ",\n".join(f"    {toml_string(item)}" for item in allowlist)
    text = text.replace("{{HARR_SHELL_ALLOWLIST_EXTRA}}", rendered_allowlist)
    text = text.replace("{{HARR_ALLOW_PATHS}}", rendered_paths)
    marker = "# {{HARR_GATEWAY_SERVERS}}"
    if marker not in text:
        raise SystemExit(f"LeanCTX base config has no marker: {marker}")
    text = text.replace(marker, render_gateway_servers(entries).rstrip())
    config_path = directory / "config.toml"
    tmp = directory / ".config.toml.tmp"
    tmp.write_text(text.rstrip() + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, config_path)
    return config_path, secret_refs


def resolve_command(args: argparse.Namespace, data: dict) -> None:
    """Diagnostics for the project overlay resolution. Never contacts providers."""
    overlay, _ = _overlay_modules()
    output: dict = {
        "project": str(Path.cwd().resolve()),
        "manifest": None,
        "trusted": False,
        "instances": [],
        "extensions": [],
        "error": None,
    }
    if overlay is None:
        output["error"] = "project overlay support is not installed"
        print(json.dumps(output, indent=1))
        return
    manifest_path = overlay.find_manifest(Path.cwd())
    if manifest_path is None:
        print(json.dumps(output, indent=1))
        return
    output["manifest"] = str(manifest_path)
    try:
        manifest = overlay.load_manifest(manifest_path)
    except overlay.ProjectOverlayError as exc:
        output["error"] = str(exc)
        print(json.dumps(output, indent=1))
        return
    manifest_root = Path(manifest["root"])
    if not overlay.is_trusted(manifest_root, harr_config_dir(), manifest["digest"]):
        output["hint"] = "approve with: harr mcp project trust"
        print(json.dumps(output, indent=1))
        return
    output["trusted"] = True
    entries, secret_refs = effective_servers(data, {"overlay": overlay, "manifest": manifest, "root": manifest_root})
    rows = []
    for entry in entries:
        source = "global-selection"
        profile = None
        if entry["name"] in manifest["instances"]:
            source = "project-overlay"
            profile = manifest["instances"][entry["name"]].get("profile")
        elif entry["name"] in manifest["extensions"]:
            source = "project-extension"
        rows.append({
            "name": entry["name"],
            "transport": entry.get("transport"),
            "source": source,
            "profile": profile,
            "url": entry.get("url") or None,
        })
    output["instances"] = rows
    output["extensions"] = [{"name": name, "url": ext["url"]} for name, ext in manifest["extensions"].items()]
    output["secret_ids"] = sorted({str(ref["memento_id"]) for ref in secret_refs if ref.get("memento_id")})
    print(json.dumps(output, indent=1))


def project_command(args: argparse.Namespace, data: dict) -> None:
    """User-local trust lifecycle for the nearest project overlay."""
    overlay, _ = _overlay_modules()
    if overlay is None:
        raise SystemExit("project overlay support is not installed")
    root = Path.cwd()
    if args.action == "status":
        manifest_path = overlay.find_manifest(root)
        state: dict = {
            "project": str(root.resolve()),
            "project_key": overlay.project_key(root),
            "manifest": str(manifest_path) if manifest_path else None,
        }
        if manifest_path is None:
            state["status"] = "none"
        else:
            try:
                manifest = overlay.load_manifest(manifest_path)
            except overlay.ProjectOverlayError as exc:
                state["status"] = "invalid"
                state["error"] = str(exc)
            else:
                state["root"] = manifest["root"]
                state["digest"] = manifest["digest"]
                trusted = overlay.is_trusted(Path(manifest["root"]), harr_config_dir(), manifest["digest"])
                state["status"] = "trusted" if trusted else "untrusted"
        print(json.dumps(state, indent=1))
        return
    manifest_path = overlay.find_manifest(root)
    if manifest_path is None:
        raise SystemExit("no project overlay manifest found from cwd")
    manifest = overlay.load_manifest(manifest_path)
    manifest_root = Path(manifest["root"])
    if args.action == "trust":
        overlay.approve(manifest_root, harr_config_dir(), manifest["digest"])
        print(f"project overlay trusted: {manifest_path} (digest {manifest['digest'][:12]}...)")
        return
    removed = overlay.revoke(manifest_root, harr_config_dir())
    print("project overlay trust revoked" if removed else "project overlay trust was not set")


def profile_command(args: argparse.Namespace) -> None:
    """User-local credential profile lifecycle. Never handles secret bytes."""
    overlay, profiles_mod = _overlay_modules()
    if profiles_mod is None:
        raise SystemExit("profile support is not installed")
    directory = profiles_mod.profiles_dir(harr_config_dir())
    if args.action == "list":
        rows = profiles_mod.list_profiles(directory)
        visible = ("provider", "kind", "endpoint", "state", "bound_projects", "secret")
        print(json.dumps(
            {pid: {key: value for key, value in doc.items() if key in visible} for pid, doc in rows.items()},
            indent=1,
        ))
        return
    if args.action == "set":
        if args.kind == "http" and not args.endpoint:
            raise SystemExit("http profiles require --endpoint")
        if bool(args.secret_file) != bool(args.memento_id):
            raise SystemExit("a profile secret requires both --secret-file and --memento-id")
        profile: dict = {
            "id": args.profile,
            "provider": args.provider,
            "kind": args.kind,
            "endpoint": args.endpoint,
            "state": "enabled",
            "bound_projects": [],
        }
        if args.secret_file:
            profile["secret"] = {"file": args.secret_file, "memento_id": args.memento_id}
        roots = [Path(item).resolve() for item in (args.bind_project or [str(Path.cwd().resolve())])]
        profile["bound_projects"] = [overlay.project_key(root) for root in roots]
        path = profiles_mod.write_profile(directory, profile)
        print(f"profile {args.profile} stored in {path} (0600)")
        return
    if args.action in {"enable", "disable"}:
        doc = profiles_mod.set_state(directory, args.profile, f"{args.action}d")
        print(f"profile {args.profile} is now {doc['state']}")
        return
    removed = profiles_mod.remove_profile(directory, args.profile)
    print(f"profile {args.profile} removed" if removed else f"profile {args.profile} was not set")
def prepare_mcp_child_logging_env(env: dict[str, str]) -> None:
    """Apply the managed-MCP logging and icon preparation in place.

    Shared by every managed launch branch (including ``legacy``): rmcp logs
    whole initialize payloads at info, including base64 icons, which can
    overflow a host's nonblocking stderr and panic discovery. Keep normal
    server logs while allowing an explicit LeanCTX override.
    """
    env.setdefault("LEAN_CTX_LOG", f"{env.get('RUST_LOG') or 'info'},rmcp=warn")
    # The managed server-info icon lives beside the installed MCP runtime.
    # Keep the source checkout fallback useful for direct development runs.
    icon = HERE / "assets" / "harr.png"
    if not icon.is_file():
        checkout_icon = HERE.parents[1] / "harr.png"
        if checkout_icon.is_file():
            icon = checkout_icon
    if icon.is_file():
        env["HARR_MCP_ICON_PATH"] = str(icon)


def exec_leanctx(args: argparse.Namespace, data: dict) -> None:
    env = os.environ.copy()
    lifecycle_lock = None
    is_mcp = leanctx_is_mcp(args.rest)
    leanctx_binary: Path | None = None
    authority_mode: str | None = None
    primary: Path | None = None
    try:
        if is_mcp:
            # Mode selection happens first. Explicitly chosen `legacy` is the
            # pre-Workspace compatibility branch: no resolver, probe, lock,
            # store or reconcile. It removes only the new mode variable and
            # passes every other authority variable through unchanged.
            authority_mode, primary = resolve_mcp_authority()
            if authority_mode == "legacy":
                env.pop("LEAN_CTX_AUTHORITY_MODE", None)
                prepare_mcp_child_logging_env(env)
            else:
                # Verify the paired runtime before acquiring locks or touching
                # a Workspace store. Use this exact absolute path for probe and
                # exec; the probe runs with launcher-owned authority variables
                # cleared so a stale parent env cannot influence it.
                auto_candidate = authority_mode == "auto-candidate"
                leanctx_binary = verify_leanctx_capabilities(
                    args.real,
                    require_workspace_root_validation=auto_candidate,
                )
                if auto_candidate:
                    assert primary is not None
                    primary = validate_leanctx_workspace_root(leanctx_binary, primary)
                    authority_mode = "workspace" if primary is not None else "none"
                if authority_mode == "workspace":
                    assert primary is not None
                    lifecycle_lock = workspace_lifecycle_lock(inheritable=True).acquire()
                    store = ensure_workspace_store(leanctx_binary, primary)
                    env = build_leanctx_authority_env(env, "workspace", workspace_file=store)
                else:
                    env = build_leanctx_authority_env(env, "none")
                prepare_mcp_child_logging_env(env)
        # Project overlays remain scoped to the current session and export only
        # the secrets referenced by that effective configuration.
        session = None
        overlay, _ = _overlay_modules()
        if overlay is not None:
            try:
                session = _session_project(data)
            except overlay.ProjectOverlayError as exc:
                print(f"harr project overlay: rejected: {exc}", file=sys.stderr)
                session = None
        if session is None:
            _export_registry_secrets(env, data)
        else:
            try:
                config_path, secret_refs = _session_config(data, session)
            except (overlay.ProjectOverlayError, SystemExit) as exc:
                reason = str(exc) or exc.__class__.__name__
                print(f"harr project overlay: rejected: {reason}", file=sys.stderr)
                _export_registry_secrets(env, data)
            else:
                env["LEAN_CTX_CONFIG_DIR"] = str(config_path.parent)
                _export_secret_ids(env, secret_refs)
        cmd = [str(leanctx_binary) if leanctx_binary is not None else args.real, *args.rest]
        if os.name == "nt":
            raise SystemExit(subprocess.call(cmd, env=env))
        os.execvpe(cmd[0], cmd, env)
    finally:
        # On POSIX a successful exec keeps this inherited descriptor locked until
        # LeanCTX exits. On Windows subprocess.call returns only when it exits.
        if lifecycle_lock is not None:
            lifecycle_lock.release()


def component_rows(args: argparse.Namespace, data: dict) -> None:
    prefix = Path(args.npm_prefix) if args.npm_prefix else None
    for server in data["servers"]:
        runtime = server.get("runtime", {})
        kind = runtime.get("kind")
        expected = runtime.get("version") or runtime.get("package") or runtime.get("command") or "-"
        installed = "-"
        state = "missing"
        if kind == "npm" and prefix is not None:
            package = runtime.get("package")
            package_json = prefix / "node_modules" / Path(*str(package).split("/")) / "package.json"
            if package_json.is_file():
                try:
                    installed = json.loads(package_json.read_text(encoding="utf-8")).get("version", "-")
                except Exception:
                    installed = "invalid"
                state = "ok" if installed == expected else "version-mismatch"
        elif kind in {"path", "uvx", "bundled-python"}:
            resolved = path_runtime_executable(server)
            if resolved:
                installed = resolved
                if kind == "uvx":
                    probe = runtime_maintenance_command(server, "probe_args")
                    try:
                        result = subprocess.run(probe or [], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False, timeout=15)
                    except (OSError, subprocess.TimeoutExpired):
                        state = "not-ready"
                    else:
                        if result.returncode == 0:
                            version = next((line.strip() for line in result.stdout.splitlines() if line.strip()), "cached")
                            installed = version
                            state = "ready"
                        else:
                            state = "not-cached"
                elif kind == "bundled-python":
                    requires_command = runtime.get("requires_command")
                    if requires_command and not shutil.which(str(requires_command)):
                        state = "dependency-missing"
                        installed = f"{resolved} (missing {requires_command})"
                    else:
                        state = "available"
                else:
                    state = "available"
        print(f"{server['name']}\t{expected}\t{state}\t{installed}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Harr platform-independent MCP registry manager")
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    sub = parser.add_subparsers(dest="command", required=True)

    p_names = sub.add_parser("names")
    p_names.add_argument("--lifecycle")

    sub.add_parser("npm-package-json")
    sub.add_parser("prefetch-runtimes")

    p_render = sub.add_parser("render-leanctx")
    p_render.add_argument("--base", required=True)
    p_render.add_argument("--output", required=True)
    p_render.add_argument("--platform", required=True, choices=["linux", "windows", "macos"])
    p_render.add_argument("--runner-command", default="harr-mcp-run")
    p_render.add_argument("--allow-path", action="append", default=[])

    p_install = sub.add_parser("install-configs")
    p_install.add_argument("--config-dir", required=True)

    p_secret = sub.add_parser("secret")
    p_secret.add_argument("name")

    sub.add_parser("secrets")

    p_field = sub.add_parser("server-field")
    p_field.add_argument("name")
    p_field.add_argument("field")

    p_run = sub.add_parser("run")
    p_run.add_argument("name")

    p_exec = sub.add_parser("exec-leanctx")
    p_exec.add_argument("real")
    p_exec.add_argument("rest", nargs=argparse.REMAINDER)

    sub.add_parser("resolve")

    p_project = sub.add_parser("project")
    p_project.add_argument("action", choices=["status", "trust", "revoke"])

    p_profile = sub.add_parser("profile")
    p_profile.add_argument("action", choices=["list", "set", "enable", "disable", "remove"])
    p_profile.add_argument("profile", nargs="?", default="")
    p_profile.add_argument("--provider", help="Harr provider definition id this profile binds to")
    p_profile.add_argument("--kind", choices=["http", "stdio"], default="http")
    p_profile.add_argument("--endpoint", help="approved endpoint carried by the profile (https)")
    p_profile.add_argument("--secret-file", help="plain file name inside the Harr secret store")
    p_profile.add_argument("--memento-id", help="memento id the gateway references this secret by")
    p_profile.add_argument("--bind-project", action="append", default=[], help="project path allowed to use this profile (repeatable; default: cwd)")

    p_workspace = sub.add_parser("workspace")
    p_workspace.add_argument("action", choices=["show", "list", "add", "remove", "sync", "rebind", "prune", "owner"])
    p_workspace.add_argument("paths", nargs="*")
    p_workspace.add_argument("--real", required=True)
    p_workspace.add_argument("--project")
    p_workspace.add_argument("--expected-revision", type=int)
    p_workspace.add_argument("--dry-run", action="store_true")
    p_workspace.add_argument("--all", dest="full_reset", action="store_true")
    # Cooperative owner note (`workspace owner get|claim|release <root>`).
    p_workspace.add_argument("--owner-id")
    p_workspace.add_argument("--owner-label")
    p_workspace.add_argument("--take-over-from")

    p_components = sub.add_parser("components")
    p_components.add_argument("--npm-prefix")

    args = parser.parse_args()
    is_workspace_prune = args.command == "workspace" and args.action == "prune"
    data = {} if is_workspace_prune else load_registry(args.registry)

    if args.command == "names":
        for item in servers(data, args.lifecycle):
            print(item["name"])
    elif args.command == "npm-package-json":
        npm_package_json(data)
    elif args.command == "prefetch-runtimes":
        prefetch_runtimes(data)
    elif args.command == "render-leanctx":
        render_leanctx(args, data)
    elif args.command == "install-configs":
        install_configs(args, data)
    elif args.command == "secret":
        server, secret = secret_by_name(data, args.name)
        print(json.dumps({"server": server["name"], **secret}, ensure_ascii=False))
    elif args.command == "secrets":
        for server, secret in secret_records(data):
            print(json.dumps({"server": server["name"], **secret}, ensure_ascii=False))
    elif args.command == "server-field":
        value = server_by_name(data, args.name).get(args.field, "")
        if isinstance(value, (dict, list)):
            print(json.dumps(value, ensure_ascii=False))
        else:
            print(value)
    elif args.command == "run":
        run_server(args, data)
    elif args.command == "exec-leanctx":
        if args.rest and args.rest[0] == "--":
            args.rest = args.rest[1:]
        exec_leanctx(args, data)
    elif args.command == "resolve":
        resolve_command(args, data)
    elif args.command == "project":
        project_command(args, data)
    elif args.command == "profile":
        if args.action == "set":
            if not args.profile:
                raise SystemExit("profile set requires a profile id")
            if not args.provider:
                raise SystemExit("profile set requires --provider")
        elif args.action != "list" and not args.profile:
            raise SystemExit(f"profile {args.action} requires a profile id")
        profile_command(args)
    elif args.command == "workspace":
        if args.action == "prune":
            workspace_command(args)
        else:
            try:
                with workspace_lifecycle_lock():
                    workspace_command(args)
            except WorkspaceLifecycleBusy as exc:
                raise SystemExit(str(exc)) from exc
    elif args.command == "components":
        component_rows(args, data)


if __name__ == "__main__":
    main()
