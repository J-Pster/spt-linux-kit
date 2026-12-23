![SPT Linux Kit Banner](docs/assets/banner.png)

# spt-linux-kit

Desktop Control Panel (Linux and Windows, Tauri 2) and Linux setup scripts for Single Player Tarkov (SPT 5.0.0).

**All mods are 100% optional.** You can run vanilla SPT 5.0.0 with zero mods using only the Control Panel and Linux setup, or add the recommended **Vanilla++** modpack and/or **ShiftBreak** if you want them.

Requires a legal copy of Escape from Tarkov. Keep SPT in a separate directory from live Tarkov and never run BSG Launcher while SPT Server is running.

## Download Control Panel

Grab prebuilt installers directly from [GitHub Releases](https://github.com/J-Pster/spt-linux-kit/releases/latest) (no Rust or .NET toolchain required):

| Platform | Asset | How to install |
| :--- | :--- | :--- |
| **Linux (one-line, no mods)** | `scripts/install.sh` | `curl -fsSL https://raw.githubusercontent.com/J-Pster/spt-linux-kit/main/scripts/install.sh \| bash` |
| **Linux (packages)** | `.AppImage` / `.deb` / binary | Install `.deb` or `chmod +x *.AppImage` and run |
| **Windows** | `.exe` / `.msi` | Run the installer and open **SPT Control Panel** |

Optional installer flags on Linux:

```bash
# Control Panel only (vanilla SPT, zero mods)
./scripts/install.sh

# Control Panel + optional ShiftBreak mod
./scripts/install.sh --with-shiftbreak /mnt/storage/Games/Tarkov/SPT

# Control Panel + optional Vanilla++ modpack (or --with-modpack-solo without Fika)
./scripts/install.sh --with-modpack /mnt/storage/Games/Tarkov/SPT
```

## Preview

![SPT 5.0.0 Desktop Control Panel](docs/screenshots/spt-gui-01-main.png)

## Optional modpack (Vanilla++)

<table>
  <tr>
    <td width="140">
      <img src="docs/assets/vanilla-plus-plus.png" alt="Vanilla++ Modpack" width="128" />
    </td>
    <td>
      <strong>Optional recommendation:</strong> if you want a curated mod list on top of SPT 5.0.0, <strong>Vanilla++ (24 mods, Fika 3.0.0 compatible)</strong> keeps Tarkov's core loop intact while improving maps, Flea Market pricing, ammo/armor tooltips, loot readability, and co-op support. Completely optional — skip this section to stay 100% vanilla.
    </td>
  </tr>
</table>

Skip this step if you want vanilla SPT 5.0.0 with no mods.

```bash
# Full 24-mod Vanilla++ pack (includes Project Fika 3.0.0)
./install-modpack.py --spt-dir /mnt/storage/Games/Tarkov/SPT

# Solo pack without Project Fika (23 QoL mods)
./install-modpack.py --spt-dir /mnt/storage/Games/Tarkov/SPT --skip-fika
```

| Group | Mods |
| :--- | :--- |
| Co-op and core | Project Fika 3.0.0 (Client + Server), BigBrain, Parmesan, HandsAreNotBusy, [ShiftBreak](mods/ShiftBreak/README.md) |
| Maps and UI | Dynamic Maps, Better BepInEx, Repair All Equipped |
| Loot and Flea | Item Valuation, MergeConsumables, Cabinet Looter, Keys In Loot (KIL), Keymaster, Better Flea, Fast Sell In Flea, Hide Locked Flea, Price Index |
| Weapons and armor | BALL (Better Ammo Loading List), Munitions Expert, Armor Expert, StatTrack |
| Visuals | Brighter Interiors, BrightLasers, Clean Face Shields, Transparent Sights |

### Optional ShiftBreak mod (pause and emergency extract)

Download `ShiftBreak-v*-SPT-5.0.zip` from [GitHub Releases](https://github.com/J-Pster/spt-linux-kit/releases/latest) and extract it into your SPT root folder (`BepInEx/plugins/ShiftBreak/`). See [mods/ShiftBreak/README.md](mods/ShiftBreak/README.md) for hotkeys and configuration.

## What is included

- [app/](app/index.html) is a cross-platform Tauri 2 desktop Control Panel with live server console, installed mods browser, LauncherSettings editor, keyboard shortcuts (`1`–`5`, `P`, `R`, `C`), single-instance server/launcher guards, and clean server shutdown on exit.
- [mods/ShiftBreak/](mods/ShiftBreak/README.md) is an SPT 5.0.0 client mod (`.NET 10` / IL2CPP / BepInXDX) adding native `ESC` pause menu buttons, auto-pause on `ESC`, `F9` quick pause, and double-tap `F10` emergency extract with a configurable Found-in-Raid loot tax (safe with Project Fika 3.0).
- [skills/spt-5-modding/](skills/spt-5-modding/SKILL.md) is an Agent Skill with SPT 5.0.0 client/server/Fika references and the `check-spt-mod.mjs` validator.
- `scripts/setup-bsg-launcher.sh` configures a working BSG Launcher prefix on Linux (`GE-Proton9-27`, `.NET 4.8`, `vcrun2022`, `UseTakeFocus=N`, `dxvk.conf`).
- `spt-tui.py` is an optional terminal Textual TUI (`SPT_BASE_DIR=/mnt/storage/Games/Tarkov ./spt-tui.py`).

## Linux setup from scratch (Ubuntu 26.04)

```bash
sudo apt-get update
sudo apt-get install -y aspnetcore-runtime-10.0 7zip
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Install `umu-launcher` from https://github.com/Open-Wine-Components/umu-launcher/releases and extract `GE-Proton11-19-x86_64` into `~/.local/share/Steam/compatibilitytools.d/`.

1. **Download live Escape from Tarkov:** grab `BsgLauncher.*.exe` from https://www.escapefromtarkov.com/profile, run `./scripts/setup-bsg-launcher.sh ~/Downloads/BsgLauncher.*.exe /mnt/storage/Games/Tarkov`, then `/mnt/storage/Games/Tarkov/run-bsg-launcher.sh`. After unpacking hits 100%, close BSG Launcher (`pkill -f BsgLauncher.exe`).
2. **Install SPT 5.0.0:** download `SPTInstaller` from https://github.com/SP-Tushonka/installer/releases, place it in `/mnt/storage/Games/Tarkov/SPT`, and run `./SPTInstaller`.
3. **Install SPT Control Panel:** run the one-line installer from the top table and press `1` to play.

## Cutting a new release

GitHub Actions builds Linux and Windows installers plus `ShiftBreak-*.zip` automatically on any `v*` tag:

```bash
./scripts/release.sh v1.0.0
```
