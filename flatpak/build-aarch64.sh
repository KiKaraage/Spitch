#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."

echo "=== Spitch aarch64 flatpak build (qemu via binfmt_misc) ==="
echo "Host arch: $(uname -m)"
echo "qemu-aarch64: $(qemu-aarch64 --version 2>&1 | head -1)"
if [ -f /proc/sys/fs/binfmt_misc/qemu-aarch64 ]; then
  echo "binfmt_misc qemu-aarch64: enabled"
else
  echo "binfmt_misc qemu-aarch64: NOT enabled"
  echo "Run: sudo mount -t binfmt_misc none /proc/sys/fs/binfmt_misc && sudo systemctl restart systemd-binfmt"
  exit 1
fi

MANIFEST="flatpak/io.github.kikaraage.Spitch-aarch64.json"
BUILD_DIR="${1:-.flatpak-builder/aarch64-build}"
REPO_DIR="${2:-/tmp/spitch-flatpak-aarch64/repo}"

echo "Manifest: $MANIFEST"
echo "Build dir: $BUILD_DIR"
echo "Repo dir: $REPO_DIR"
echo "Wheels: cp314 manylinux2014_aarch64 for sherpa-onnx"

mkdir -p "$REPO_DIR"

echo "Checking aarch64 runtimes..."
if ! flatpak list --user --arch=aarch64 --runtime 2>/dev/null | grep -q "org.projectluma.Platform.*aarch64"; then
  flatpak install -y --user --arch=aarch64 luma runtime/org.projectluma.Platform/aarch64/44
fi
if ! flatpak list --user --arch=aarch64 --runtime 2>/dev/null | grep -q "org.projectluma.Sdk"; then
  flatpak install -y --user --arch=aarch64 luma runtime/org.projectluma.Sdk/aarch64/44
fi

echo "Building for aarch64..."
rm -rf "$BUILD_DIR"
flatpak run --filesystem=home org.flatpak.Builder \
  --arch=aarch64 \
  --force-clean \
  --repo="$REPO_DIR" \
  "$BUILD_DIR" "$MANIFEST" 2>&1 | tee /tmp/spitch-aarch64-build.log

echo "Build complete. Log: /tmp/spitch-aarch64-build.log"
echo "To bundle:"
echo "  flatpak build-bundle $REPO_DIR spitch-aarch64.flatpak io.github.kikaraage.Spitch --arch=aarch64"
