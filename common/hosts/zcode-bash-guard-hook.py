"""Harr ZCode native-Bash guard: PreToolUse hook, matcher ^Bash$.

Allow-list (mirrors HOST_NATIVE_POLICY):
  allow  tool_input.run_in_background is truthy for ONE real long job (a bare sleep/wake timer is denied)
  allow  ONE plain `harr workspace ...` command
  deny   every other foreground command, reason on stderr

Fail-open invariants:
  - deny is signalled ONLY by exit code 77; the wrapper in config.json maps 77 to 2.
    Never use 2 here: python3 itself exits 2 when the script file is missing.
  - anything unexpected exits 0: bad stdin, foreign shape, internal error;
  - nothing is ever written to stdout (the host may parse it as JSON);
  - no subprocesses, no file or network I/O.
"""
from __future__ import annotations

import json
import re
import sys

DENY_EXIT = 77

_WORKSPACE = re.compile(r"^\s*(?:\S*/)?harr\s+workspace(?=\s|$)")
_GIT = re.compile(r"^\s*(?:\S*/)?git\b")
_READ = re.compile(
    r"^\s*(?:\S*/)?(?:sed|grep|egrep|fgrep|rg|ag|ls|ll|la|cat|head|tail|wc|find|fd|tree|stat|file|du|df|nl|jq|yq)\b"
)
_SCRIPT = re.compile(r"<<|^\s*(?:\S*/)?(?:python[\d.]*|node|perl|ruby|php|bash|sh|zsh)\b")
_WAKE_TIMER = re.compile(r"^\s*sleep(?:\s|$)")

_GENERAL = (
    "harr guard: native Bash is allow-listed to a plain `harr workspace ...` command and to ONE "
    "long-running background job started with run_in_background (never a sleep/wake timer). Run this "
    "command through mcp__lean-ctx__ctx_shell. If ctx_shell is unavailable, report the blocker to "
    "the user; only the user lifts this guard."
)
_WAKE_MSG = (
    "harr guard: a background sleep/wake timer is not a long job. Every background completion wakes a "
    "full-context model turn, so put the whole wait inside ONE long job (a blocking watch, or a "
    "while-loop that exits only on the final state) that writes a log and an rc marker, and run that "
    "single job. Do not chain or parallelize wait timers."
)
_GIT_MSG = (
    "harr guard: every git command goes through mcp__lean-ctx__ctx_shell, and one that can contact a "
    "remote uses `harr git` there. Bare git in native Bash bypasses the Harr transport. If ctx_shell "
    "is unavailable, report the blocker to the user."
)
_READ_MSG = (
    "harr guard: reads and listings do not use native Bash. Use native Read for file contents; "
    "content search and path discovery run through mcp__lean-ctx__ctx_shell (rg/grep/find), and "
    "git history views also go through mcp__lean-ctx__ctx_shell. If ctx_shell is unavailable, "
    "report the blocker to the user."
)
_SCRIPT_MSG = (
    "harr guard: scripts do not run in native Bash. Save the script to a file and run it by absolute "
    "path through mcp__lean-ctx__ctx_shell (python3 /abs/path/snippet.py). ctx_shell permanently "
    "blocks heredoc stdin, and native Bash is not the fallback. If ctx_shell is unavailable, report "
    "the blocker to the user."
)
_CHAIN_MSG = (
    "harr guard: `harr workspace ...` is allowed only as ONE plain command, without chaining, pipes, "
    "substitution or backgrounding. Re-issue it alone and send the other steps through their own "
    "route."
)


def _control_operator(line: str) -> bool:
    """True if the line has a shell control operator outside quotes.

    Total function: an unbalanced quote never raises, its state just runs to the end.
    `&` after `<` or `>` is a redirection suffix (2>&1), not an operator.
    """
    state = ""
    i, n = 0, len(line)
    while i < n:
        ch = line[i]
        if state == "'":
            if ch == "'":
                state = ""
        elif state == '"':
            if ch == '"':
                state = ""
            elif ch == "\\":
                i += 1
            elif ch == "`" or line.startswith("$(", i):
                return True
        elif ch in "'\"":
            state = ch
        elif ch == "\\":
            i += 1
        elif ch in ";|\n`":
            return True
        elif ch == "&" and (i == 0 or line[i - 1] not in "<>"):
            return True
        elif line.startswith("$(", i) or line.startswith("<(", i) or line.startswith(">(", i):
            return True
        i += 1
    return False


def _reason(command: str) -> str:
    if _GIT.match(command):
        return _GIT_MSG
    if _READ.match(command):
        return _READ_MSG
    if _SCRIPT.search(command):
        return _SCRIPT_MSG
    return _GENERAL


def decide(tool_name: object, tool_input: object) -> str | None:
    """Return None to allow, or a deny reason."""
    if tool_name != "Bash" or not isinstance(tool_input, dict):
        return None
    command = tool_input.get("command")
    if not isinstance(command, str) or command == "":
        return None
    background = tool_input.get("run_in_background")
    if background is True or (isinstance(background, str) and background.strip().lower() == "true"):
        return _WAKE_MSG if _WAKE_TIMER.match(command) else None
    if not _WORKSPACE.match(command):
        return _reason(command)
    if _control_operator(command):
        return _CHAIN_MSG
    return None


def main() -> int:
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace") or "{}")
    except Exception:
        return 0
    if not isinstance(payload, dict):
        return 0
    try:
        reason = decide(payload.get("tool_name"), payload.get("tool_input"))
    except Exception:
        return 0
    if reason is None:
        return 0
    try:
        sys.stderr.write(reason + "\n")
    except Exception:
        pass
    return DENY_EXIT


if __name__ == "__main__":
    try:
        code = main()
    except Exception:
        code = 0
    sys.exit(code if code == DENY_EXIT else 0)
