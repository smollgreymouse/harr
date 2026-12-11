# Harr 1.0.5

ZCode routing policy + mechanical native-Bash guard:

- `HOST_NATIVE_POLICY` rewritten: heredoc scripts go to file + `ctx_shell`, native Bash allow-list closed to background jobs/wake timers only, sanctioned-form ladder replaces the report-blocker deadlock, wake timers legalized with a wake-cost caveat (#99).
- Shared "On a shell failure" bullet now names the permanent heredoc block and the file route for all hosts (#99).
- New mechanical **Bash guard** — a managed PreToolUse hook (`^Bash$`) in `~/.zcode/cli/config.json`, installed by `harr hosts apply`: allow-list enforced host-side with route-naming denial reasons, fail-open by construction (deny only via exit 77 mapped to 2), managed merge preserving foreign hooks, backup `config.json.harr-bak`, kill switch `HOST_BASH_GUARD='0'` (#100).
- ZCode host helper contract updated for the guard; helper `status` output stays single-line (#101, #102).

Deploy: install from the deb/tar.gz below, then run `harr hosts apply` to enable the guard on this machine.
