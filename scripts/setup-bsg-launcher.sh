#!/usr/bin/env bash
set -euo pipefail

# Sets up a working BSG Launcher Wine prefix on Linux using GE-Proton9-27,
# real Microsoft .NET 4.8 (fixes broken Wine Mono WPF text input), vcrun2022,
# UseTakeFocus=N, and dxvk.conf.
#
# Usage:
#   ./scripts/setup-bsg-launcher.sh /path/to/BsgLauncher.*.exe [/target/base/dir]

BSG_INSTALLER="${1:?Pass the path to BsgLauncher.*.exe downloaded from escapefromtarkov.com/profile}"
BASE_DIR="${2:-$HOME/Games/Tarkov}"
PREFIX_DIR="$BASE_DIR/wine-prefix"
PROTON_DIR="$HOME/.local/share/Steam/compatibilitytools.d/GE-Proton9-27"

if ! command -v umu-run >/dev/null 2>&1; then
  echo "umu-run not found. Install umu-launcher first." >&2
  exit 1
fi

if [ ! -d "$PROTON_DIR" ]; then
  echo "Downloading GE-Proton9-27..."
  mkdir -p "$HOME/.local/share/Steam/compatibilitytools.d"
  TMP_TAR="$(mktemp /tmp/ge-proton9-27-XXXX.tar.gz)"
  curl -fsSL -o "$TMP_TAR" "https://github.com/GloriousEggroll/proton-ge-custom/releases/download/GE-Proton9-27/GE-Proton9-27.tar.gz"
  tar -xzf "$TMP_TAR" -C "$HOME/.local/share/Steam/compatibilitytools.d/"
  rm -f "$TMP_TAR"
fi

mkdir -p "$PREFIX_DIR"
export WINEPREFIX="$PREFIX_DIR"
export PROTONPATH="$PROTON_DIR"
export GAMEID="umu-0"
export PROTON_ENABLE_WAYLAND=0
unset XMODIFIERS GTK_IM_MODULE QT_IM_MODULE

echo "[1/4] Installing Microsoft .NET 4.8 (native WPF fixes BSG Launcher keyboard input)..."
umu-run winetricks -q --force dotnet48

echo "[2/4] Installing VC++ 2022..."
umu-run winetricks -q vcrun2022 || true

echo "[3/4] Applying UseTakeFocus=N and installing BSG Launcher..."
umu-run reg add "HKCU\\Software\\Wine\\X11 Driver" /v UseTakeFocus /t REG_SZ /d N /f
umu-run "$BSG_INSTALLER" /VERYSILENT /NORESTART || true

mkdir -p "$PREFIX_DIR/drive_c/Battlestate Games/BsgLauncher"
printf "d3d9.shaderModel = 1\n" > "$PREFIX_DIR/drive_c/Battlestate Games/BsgLauncher/dxvk.conf"

echo "[4/4] Writing helper launcher script: $BASE_DIR/run-bsg-launcher.sh"
cat > "$BASE_DIR/run-bsg-launcher.sh" <<EOF
#!/usr/bin/env bash
set -euo pipefail
unset XMODIFIERS GTK_IM_MODULE QT_IM_MODULE
export WINEPREFIX="$PREFIX_DIR"
export PROTONPATH="$PROTON_DIR"
export GAMEID="umu-0"
export PROTON_ENABLE_WAYLAND=0
exec umu-run "\$WINEPREFIX/drive_c/Battlestate Games/BsgLauncher/BsgLauncher.exe" --disable-software-rasterizer "\$@"
EOF
chmod +x "$BASE_DIR/run-bsg-launcher.sh"

echo "Done. Run $BASE_DIR/run-bsg-launcher.sh to log in and download Escape from Tarkov."
