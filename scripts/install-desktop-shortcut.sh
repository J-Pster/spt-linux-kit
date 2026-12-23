#!/usr/bin/env bash
set -euo pipefail

SPT_BASE_DIR="${1:-$HOME/Games/Tarkov}"
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_DIR="$HOME/.local/share/applications"
UV_BIN="$(command -v uv || echo "$HOME/.local/bin/uv")"

mkdir -p "$APP_DIR"
chmod +x "$REPO_DIR/spt-tui.py"

cat > "$APP_DIR/spt-tarkov.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=SPT Tarkov
Comment=Unified Textual TUI Control Panel for Single Player Tarkov 5.0.0 on Linux
Exec=env SPT_BASE_DIR="$SPT_BASE_DIR" "$UV_BIN" run --script "$REPO_DIR/spt-tui.py"
Path=$SPT_BASE_DIR
Icon=spt
Terminal=true
Categories=Game;
StartupNotify=false
EOF

update-desktop-database "$APP_DIR" 2>/dev/null || true
echo "Installed desktop shortcut: $APP_DIR/spt-tarkov.desktop"
