#!/usr/bin/env bash
set -euo pipefail

# One-line Linux installer for SPT Control Panel from the latest GitHub Release.
# Usage: curl -fsSL https://raw.githubusercontent.com/J-Pster/spt-linux-kit/main/scripts/install.sh | bash

REPO="J-Pster/spt-linux-kit"
INSTALL_DIR="${SPT_INSTALL_DIR:-$HOME/.local/bin}"
APP_PATH="$INSTALL_DIR/spt-control-panel"
ICON_DIR="$HOME/.local/share/icons"
DESKTOP_FILE="$HOME/.local/share/applications/spt-tarkov.desktop"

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

echo "==> Downloading SPT Control Panel..."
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

echo "==> Installed! Launch 'SPT Tarkov' from your application menu or run: $APP_PATH"
