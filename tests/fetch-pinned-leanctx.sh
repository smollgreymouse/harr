#!/usr/bin/env bash
# Fetch the pinned Harr LeanCTX release binary into a target directory.
#
# Shared by CI pairing (selftest.yml linux-pinned-leanctx) so pull requests are
# gated against exactly the artifact a harr release would bundle. Reads the pin
# from linux/files/harr-cli/components.sh without sourcing the CLI library.
#
# Usage: fetch-pinned-leanctx.sh <target-dir> [target-triple]
set -Eeuo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="${1:?usage: fetch-pinned-leanctx.sh <target-dir> [target-triple]}"
TARGET="${2:-x86_64-unknown-linux-gnu}"

pin() { grep -oE "^readonly $1=\"[^\"]+\"" "$ROOT/linux/files/harr-cli/components.sh" | sed -E "s/^readonly $1=\"([^\"]+)\"$/\1/"; }
TAG="$(pin HARR_LEANCTX_RELEASE_TAG)"
ID="$(pin HARR_LEANCTX_ID)"
VERSION="$(pin HARR_LEANCTX_VERSION)"
REPO="$(pin HARR_LEANCTX_REPO)"
[[ -n "$TAG" && -n "$ID" && -n "$VERSION" && -n "$REPO" ]] || {
  echo "cannot read LeanCTX pin from components.sh" >&2
  exit 1
}

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
BASE="https://github.com/${REPO}/releases/download/${TAG}"

curl -fsSL "${BASE}/lean-ctx-${TARGET}.tar.gz" -o "$WORK/lean-ctx-${TARGET}.tar.gz"
curl -fsSL "${BASE}/SHA256SUMS" -o "$WORK/SHA256SUMS"

expected="$(awk -v f="lean-ctx-${TARGET}.tar.gz" '$2 == f || $2 == "*" f {print $1; exit}' "$WORK/SHA256SUMS")"
[[ -n "$expected" ]] || { echo "checksum entry not found for lean-ctx-${TARGET}.tar.gz" >&2; exit 1; }
echo "$expected  $WORK/lean-ctx-${TARGET}.tar.gz" | sha256sum -c - >/dev/null

tar -xzf "$WORK/lean-ctx-${TARGET}.tar.gz" -C "$WORK"
identity="$("$WORK/lean-ctx" --version 2>/dev/null || true)"
[[ "$identity" == *"Harr build ${ID},"* ]] || {
  echo "pinned LeanCTX identity mismatch: expected Harr build ${ID}, got: ${identity}" >&2
  exit 1
}

mkdir -p "$OUT_DIR"
install -m 0755 "$WORK/lean-ctx" "$OUT_DIR/lean-ctx"
printf '%s\n' "$OUT_DIR/lean-ctx"
