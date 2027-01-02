# Contributing to Harr

Thanks for taking the time to contribute.

## Before you start

- **Security issues** belong in private reporting, not public issues — see
  [SECURITY.md](SECURITY.md).
- **Bugs and feature requests** use the GitHub issue templates. Include your
  Harr version (`harr --version`), OS, and the relevant `harr status` output
  with secrets removed.
- **Questions and usage help** can be opened as a feature-request-style issue;
  keep them concise and reproducible.

## Development setup

Harr is a shell + Python project. The platform-independent assets live under
`common/`, and `linux/`, `macos/` and `windows/` hold the platform glue. The
installer changes global user configuration (`~/.config/harr`, agent configs),
so run destructive or clean-install tests in a disposable user account or
container, not in your main environment.

Clone and work on a branch from `master`:

```bash
git clone https://github.com/smollgreymouse/harr.git
cd harr
git switch -c fix/short-description origin/master
```

## Checks

CI (`.github/workflows/selftest.yml`) runs on Linux, macOS and Windows. Run the
relevant checks locally before opening a PR:

```bash
# shell syntax for touched scripts
bash -n install.sh uninstall.sh linux/install.sh linux/harr
for f in linux/files/harr-cli/*.sh common/shell/*.sh; do bash -n "$f"; done

# Python syntax for touched modules
python3 -m py_compile common/mcp/manager.py

# targeted contract tests
python3 tests/mcp-registry.py
python3 tests/mcp-selection.py
python3 tests/harr-doctor.py
bash tests/clean-harness.sh
```

Tests are plain `python3 tests/<name>.py` (or `bash tests/<name>.sh`) scripts
and should not require network access or real provider credentials. If a test
needs a real component (LeanCTX binary, GitHub API, etc.), it should skip
cleanly when the component is unavailable.

## Pull requests

- Keep PRs focused; unrelated changes should be separate PRs.
- Explain **what** changed and **why**, and list the commands you ran to verify.
- Add or update tests for behavior changes.
- Update README/docs when user-visible behavior or configuration changes.
- Use clear commit messages (conventional prefixes such as `fix:`, `feat:`,
  `docs:`, `chore:` are preferred but not enforced).
- Do not include secrets, tokens, personal paths or machine-specific config in
  commits, test fixtures or issue/PR text.
- By submitting a pull request you agree your contribution is licensed under
  the [MIT License](LICENSE).
- Branch protection on `master` requires a pull request and review; do not
  merge your own changes without maintainer review.

## Release process

Maintainers release by merging a release PR and pushing an annotated tag
`harr-vX.Y.Z` on `master`; the release workflow builds and publishes the
artifacts. Contributors do not need to edit version pins unless a change
explicitly requires one.
