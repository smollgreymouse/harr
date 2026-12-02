# Harr 1.0.3

- Clarify generated ZCode policy: native Bash is limited to Harr Workspace authority commands; all other shell and CLI commands must use `ctx_shell`. If `ctx_shell` is unavailable or rejects a command, report the blocker instead of retrying it through native Bash.
