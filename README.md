# spt-linux-kit

Linux setup scripts, unified Textual TUI pre-launcher, and optional 24-mod Vanilla++ pack (Fika 3.0.0 compatible) for Single Player Tarkov (SPT 5.0.0).

Requires a legal copy of Escape from Tarkov. Keep SPT in a separate directory from live Tarkov and never run BSG Launcher while SPT Server is running.

## Preview

![SPT 5.0.0 Desktop Control Panel (Tauri 2)](docs/screenshots/spt-gui-01-main.png)

![SPT 5.0.0 Control Panel TUI main menu](docs/screenshots/spt-01-main-menu.png)

![Installed SPT 5.0.0 Mods modal](docs/screenshots/spt-02-installed-mods.png)

![Live SPT 5.0.0 server running inside Textual RichLog](docs/screenshots/spt-03-server-running.png)

## What is included

- `scripts/setup-bsg-launcher.sh` creates a working BSG Launcher prefix (`GE-Proton9-27`, Microsoft `.NET 4.8` via `winetricks -q --force dotnet48`, `vcrun2022`, `UseTakeFocus=N`, and `dxvk.conf`), fixing broken WPF keyboard input and `mscoree.dll` errors on Linux.
- `app/` is a cross-platform Tauri 2 desktop Control Panel (Linux, Windows, macOS) with live server console, installed mods browser, keyboard shortcuts (`1`–`6`, `P`, `R`, `C`), and automatic server shutdown on exit.
- `spt-tui.py` is an optional terminal Textual TUI with the same controls (`SPT_BASE_DIR=/mnt/storage/Games/Tarkov ./spt-tui.py`).
- `scripts/install-desktop-shortcut.sh` creates one `SPT Tarkov` app entry in `~/.local/share/applications/`.
- `install-modpack.py` and `modpack.json` (optional) install 24 SPT 5.0.0 mods directly from `sp-mod.com` and Project Fika GitHub releases.
- `mods/ShiftBreak/` is an SPT 5.0.0 client mod (`.NET 10` / IL2CPP / BepInXDX) adding in-raid pause (`F9`) and double-tap emergency extract (`F10` x2) with a configurable Found-in-Raid loot tax, safe with Project Fika 3.0.
- `skills/spt-5-modding/` is an Agent Skill with SPT 5.0.0 client/server/Fika references and a deterministic `check-spt-mod.mjs` validator.

## Prerequisites (Ubuntu 26.04)

```bash
sudo apt-get update
sudo apt-get install -y aspnetcore-runtime-10.0 7zip
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Install `umu-launcher` from https://github.com/Open-Wine-Components/umu-launcher/releases (`sudo apt-get install -y ./python3-umu-launcher_*.deb`) and extract a recent `GE-Proton` build (such as `GE-Proton11-19-x86_64`) into `~/.local/share/Steam/compatibilitytools.d/`.

## Setup

### 1. Download live Escape from Tarkov

Download `BsgLauncher.*.exe` from https://www.escapefromtarkov.com/profile in your browser, then run:

```bash
./scripts/setup-bsg-launcher.sh ~/Downloads/BsgLauncher.*.exe /mnt/storage/Games/Tarkov
/mnt/storage/Games/Tarkov/run-bsg-launcher.sh
```

Log in and install Tarkov to the default path inside the prefix (`C:\Battlestate Games\Escape from Tarkov`). When unpacking hits 100% and shows `The required BattlEye service does not exist.`, click OK and close BSG Launcher completely (`pkill -f BsgLauncher.exe`).

### 2. Install SPT 5.0.0

Download the Linux `SPTInstaller` binary from https://github.com/SP-Tushonka/installer/releases, place it in your target SPT folder, and run it:

```bash
mkdir -p /mnt/storage/Games/Tarkov/SPT
cd /mnt/storage/Games/Tarkov/SPT
./SPTInstaller
```

Point it to `/mnt/storage/Games/Tarkov/wine-prefix/drive_c/Battlestate Games/Escape from Tarkov` and install SPT 5.0.0.

### 3. Install mods (optional)

Skip this step if you want vanilla SPT 5.0.0 with no mods.

Install the full 24-mod Vanilla++ pack (including Project Fika 3.0.0):

```bash
./install-modpack.py --spt-dir /mnt/storage/Games/Tarkov/SPT
```

Install the 23 QoL mods without Project Fika (solo only):

```bash
./install-modpack.py --spt-dir /mnt/storage/Games/Tarkov/SPT --skip-fika
```

### 4. Register the unified TUI shortcut

```bash
./scripts/install-desktop-shortcut.sh /mnt/storage/Games/Tarkov
```

Open `SPT Tarkov` from your app menu (or run `SPT_BASE_DIR=/mnt/storage/Games/Tarkov ./spt-tui.py`) and press `1` to play. On first launch in `SPT.Launcher.Linux`, pick `GE-Proton11-19-x86_64` and a separate prefix (such as `/mnt/storage/Games/Tarkov/spt-prefix`). Press `F12` in-game to configure mods.

## Optional modpack list (SPT 5.0.0 + Fika 3.0.0)

| Group | Mods |
| :--- | :--- |
| Co-op and core | Project Fika 3.0.0 (Client + Server), BigBrain, Parmesan, HandsAreNotBusy |
| Maps and UI | Dynamic Maps, Better BepInEx, Repair All Equipped |
| Loot and Flea | Item Valuation, MergeConsumables, Cabinet Looter, Keys In Loot (KIL), Keymaster, Better Flea, Fast Sell In Flea, Hide Locked Flea, Price Index |
| Weapons and armor | BALL (Better Ammo Loading List), Munitions Expert, Armor Expert, StatTrack |
| Visuals | Brighter Interiors, BrightLasers, Clean Face Shields, Transparent Sights |

SAIN, Waypoints, Questing Bots, Looting Bots, and SVM are not included yet because they are still on SPT 4.1.x (prior to the SPT 5.0.0 Unity 6 and IL2CPP switch). Check https://sp-mod.com filtered by `5.0.0` as ports land.
