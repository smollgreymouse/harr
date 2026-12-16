#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
if ! command -v node >/dev/null 2>&1; then
  echo "SKIP: node is not installed; skipping OpenCode workspace plugin core tests"
  exit 0
fi
node --test "$ROOT"/tests/opencode-workspace-plugin/*.test.js
