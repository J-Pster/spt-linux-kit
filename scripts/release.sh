#!/usr/bin/env bash
set -euo pipefail

# Create and push a versioned release tag (vX.Y.Z) to trigger GitHub Actions
# cross-platform builds (Linux AppImage/deb, Windows exe/msi, macOS dmg, ShiftBreak.zip).
#
# Usage: ./scripts/release.sh v1.0.0

TAG="${1:-}"
if [[ -z "$TAG" || ! "$TAG" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "Usage: $0 vX.Y.Z  (example: $0 v1.0.0)" >&2
  exit 2
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [[ -n "$(git status --porcelain)" ]]; then
  echo "Error: working tree is not clean. Commit or stash changes first." >&2
  exit 1
fi

if git rev-parse "$TAG" >/dev/null 2>&1; then
  echo "Error: tag $TAG already exists." >&2
  exit 1
fi

echo "==> Running ShiftBreak SPT 5.0 validator..."
node skills/spt-5-modding/scripts/check-spt-mod.mjs --path mods/ShiftBreak

echo "==> Running ShiftBreak unit tests..."
dotnet test mods/ShiftBreak/ShiftBreak.Tests/ShiftBreak.Tests.csproj -c Release --nologo

echo "==> Running skill validator unit tests..."
node --test skills/spt-5-modding/scripts/check-spt-mod.test.mjs

echo "==> Building Control Panel frontend..."
(cd app && bun run build)

echo "==> Creating and pushing tag $TAG..."
git tag -a "$TAG" -m "Release $TAG"
git push origin main
git push origin "$TAG"

echo "Done! GitHub Actions is building release assets at:"
echo "https://github.com/J-Pster/spt-linux-kit/actions"
