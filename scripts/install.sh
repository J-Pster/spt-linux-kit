#!/usr/bin/env bash
set -euo pipefail

# Installer for SPT Control Panel from the latest GitHub Release.
# Default installs ONLY the Control Panel (zero mods).
#
# Usage:
#   ./scripts/install.sh                                      # Control Panel only (vanilla SPT)
#   ./scripts/install.sh --with-shiftbreak /path/to/SPT       # Also install optional ShiftBreak mod
#   ./scripts/install.sh --with-modpack /path/to/SPT          # Also install optional Vanilla++ pack
#   ./scripts/install.sh --with-modpack-solo /path/to/SPT     # Optional Vanilla++ pack without Fika

REPO="J-Pster/spt-linux-kit"
INSTALL_DIR="${SPT_INSTALL_DIR:-$HOME/.local/bin}"
APP_PATH="$INSTALL_DIR/spt-control-panel"
ICON_DIR="$HOME/.local/share/icons"
DESKTOP_FILE="$HOME/.local/share/applications/spt-tarkov.desktop"

WITH_SHIFTBREAK=""
WITH_MODPACK=""
SKIP_FIKA=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --with-shiftbreak)
      WITH_SHIFTBREAK="${2:-}"
      shift 2
      ;;
    --with-modpack)
      WITH_MODPACK="${2:-}"
      SKIP_FIKA=0
      shift 2
      ;;
    --with-modpack-solo)
      WITH_MODPACK="${2:-}"
      SKIP_FIKA=1
      shift 2
      ;;
    -h|--help)
      sed -n '3,12p' "$0"
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 2
      ;;
  esac
done

mkdir -p "$INSTALL_DIR" "$ICON_DIR" "$HOME/.local/share/applications"

echo "==> Fetching latest release metadata from github.com/$REPO..."
API_JSON="$(curl -fsSL "https://api.github.com/repos/$REPO/releases/latest")"

APPIMAGE_URL="$(printf '%s' "$API_JSON" | python3 -c '
import sys, json
data = json.load(sys.stdin)
for a in data.get("assets", []):
    name = a.get("name", "")
    if name.endswith(".AppImage") or name == "spt-control-panel-linux-x86_64":
        print(a["browser_download_url"])
        break
')"

if [[ -z "$APPIMAGE_URL" ]]; then
  echo "Error: no Linux binary/AppImage found in the latest release." >&2
  exit 1
fi

echo "==> Downloading SPT Control Panel (no mods installed by default)..."
curl -fL "$APPIMAGE_URL" -o "$APP_PATH"
chmod +x "$APP_PATH"

echo "==> Downloading icon..."
curl -fsSL "https://raw.githubusercontent.com/$REPO/main/app/src-tauri/icons/icon.png" -o "$ICON_DIR/spt-control-panel.png"

cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=SPT Tarkov
Comment=SPT 5.0.0 Control Panel
Exec=$APP_PATH
Icon=$ICON_DIR/spt-control-panel.png
Terminal=false
Categories=Game;
StartupWMClass=spt-control-panel
EOF
chmod +x "$DESKTOP_FILE"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

if [[ -n "$WITH_SHIFTBREAK" ]]; then
  echo "==> Installing optional ShiftBreak mod into $WITH_SHIFTBREAK..."
  SB_URL="$(printf '%s' "$API_JSON" | python3 -c '
import sys, json
data = json.load(sys.stdin)
for a in data.get("assets", []):
    if a.get("name", "").startswith("ShiftBreak-") and a.get("name", "").endswith(".zip"):
        print(a["browser_download_url"])
        break
')"
  if [[ -z "$SB_URL" ]]; then
    echo "Warning: ShiftBreak zip not found in latest release." >&2
  else
    TMP_ZIP="$(mktemp /tmp/shiftbreak-XXXXXX.zip)"
    curl -fL "$SB_URL" -o "$TMP_ZIP"
    mkdir -p "$WITH_SHIFTBREAK"
    unzip -o "$TMP_ZIP" -d "$WITH_SHIFTBREAK" >/dev/null
    rm -f "$TMP_ZIP"
    echo "==> ShiftBreak installed to $WITH_SHIFTBREAK/BepInEx/plugins/ShiftBreak"
  fi
fi

if [[ -n "$WITH_MODPACK" ]]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  if [[ -f "$SCRIPT_DIR/install-modpack.py" ]]; then
    echo "==> Installing optional Vanilla++ modpack into $WITH_MODPACK..."
    if [[ "$SKIP_FIKA" -eq 1 ]]; then
      python3 "$SCRIPT_DIR/install-modpack.py" --spt-dir "$WITH_MODPACK" --skip-fika
    else
      python3 "$SCRIPT_DIR/install-modpack.py" --spt-dir "$WITH_MODPACK"
    fi
  else
    echo "Clone https://github.com/$REPO to run install-modpack.py for the optional Vanilla++ pack."
  fi
fi

echo "==> Done! Launch 'SPT Tarkov' from your application menu or run: $APP_PATH"
