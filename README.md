# spt-linux-kit

I spent a morning on December 23, 2026 getting Single Player Tarkov (SPT 5.0.0) running cleanly on Ubuntu 26.04.1 LTS (kernel 7.0 with `/dev/ntsync`), and I hit almost every Linux trap along the way. This repo packages the scripts, the unified TUI pre-launcher, and the 22-mod Vanilla+ PvE modpack (compatible with Project Fika 3.0.0) that actually worked on my machine.

You still need a legal copy of Escape from Tarkov. The official BattlEye anti-cheat blocks Linux on live servers and on official PvE server raids (Streets, Scav runs, co-op), so running SPT locally in a separate folder is the clean way to play PvE on Linux. Never install SPT inside your live Tarkov directory and never run the BSG Launcher while the SPT server is up.

## What is in this repo

- `scripts/setup-bsg-launcher.sh` builds a working BSG Launcher prefix with `umu-run`, `GE-Proton9-27`, Microsoft `.NET 4.8`, `vcrun2022`, `UseTakeFocus=N`, and `dxvk.conf`.
- `install-modpack.py` and `modpack.json` download and install 22 SPT 5.0.0 mods (all Fika 3.0.0 compatible) straight from the `sp-mod.com` API and the official Project Fika GitHub releases.
- `spt-tui.py` is a single TUI pre-launcher that starts `SPT.Server.Linux`, waits for port 6969, opens `SPT.Launcher.Linux`, and shuts down the server cleanly (`SIGINT`) when you close the launcher. It also opens TCF Mod Manager, views installed mods, and tails the latest server log.
- `scripts/install-desktop-shortcut.sh` registers one `SPT Tarkov` app icon in `~/.local/share/applications/` instead of two separate server and launcher shortcuts.

## Pre-launcher preview

Main menu showing the live SPT 5.0.0 path, server status, installed mod count, free disk space, and single-key actions.

![Unified SPT 5.0.0 Linux TUI main menu with status panel and actions 1 through 6 plus Quit](docs/screenshots/spt-01-main-menu.png)

Pressing `3` lists all 8 server mods and 20 BepInEx client plugins side by side.

![Side-by-side Rich tables showing 8 SPT server mods and 20 BepInEx client plugins](docs/screenshots/spt-02-installed-mods.png)

Pressing `2` starts `SPT.Server.Linux` inside the control panel and streams the live boot log on port 6969.

![Live SPT 5.0.0 server output inside the Textual RichLog showing Fika Server, BetterFlea, MergeConsumables, and KeysInLoot running on port 6969](docs/screenshots/spt-03-server-running.png)

## Why BSG Launcher broke on my machine and how this fixes it

My first attempt used `GE-Proton11-19` and `umu-run`. The BSG Launcher (`BsgLauncher.15.2.0.4683.exe`) opened, rendered the login window, and highlighted the email input when I clicked it, yet ignored every single keystroke and every paste (`Ctrl+V`, `Shift+Insert`). Passing `--disable-gpu` froze the Cloudflare captcha window completely.

Running the launcher on Wine Mono instead of Microsoft `.NET 4.8` broke WPF text input (and on `GE-Proton9-27`, Wine Mono crashed on startup with a `System.Runtime.Remoting.RemotingException` on `SingeInstanceIPCChannel`). On top of that, without `UseTakeFocus=N` in `HKCU\Software\Wine\X11 Driver`, XWayland never handed keyboard focus to the borderless launcher window. Installing `.NET 4.8` in a 64-bit Proton prefix also required `--force` in `winetricks`, otherwise `mscoree.dll` stayed missing and the launcher exited with `c0000135`.

Running `scripts/setup-bsg-launcher.sh` applies all of those fixes in one pass.

## Prerequisites on Ubuntu 26.04

Install the native `.NET 10` ASP.NET Core runtime (SPT 5.0.0 runs its server natively on Linux), `7zip`, `uv` (for the Textual TUI), and `umu-launcher`:

```bash
sudo apt-get update
sudo apt-get install -y aspnetcore-runtime-10.0 7zip
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Download the `umu-launcher` `.deb` package for your distro from https://github.com/Open-Wine-Components/umu-launcher/releases (I used `1.4.4` for Ubuntu Resolute) and install it with `sudo apt-get install -y ./python3-umu-launcher_*.deb`.

You also need a recent `GE-Proton` build (I used `GE-Proton11-19-x86_64` for the game itself because it picks up `/dev/ntsync` on kernel 7.0) extracted into `~/.local/share/Steam/compatibilitytools.d/`.

## Step-by-step setup

### 1. Download live Escape from Tarkov

Log into https://www.escapefromtarkov.com/profile in your browser and download `BsgLauncher.*.exe` (Cloudflare blocks curl downloads). Then run the setup script, pointing it at the downloaded `.exe` and the base folder you want to use (I put everything on a 2 TB ext4 drive at `/mnt/storage/Games/Tarkov`):

```bash
./scripts/setup-bsg-launcher.sh ~/Downloads/BsgLauncher.*.exe /mnt/storage/Games/Tarkov
/mnt/storage/Games/Tarkov/run-bsg-launcher.sh
```

Log in and install Escape from Tarkov to the default path inside the prefix (`C:\Battlestate Games\Escape from Tarkov`, which lives on your chosen drive inside `wine-prefix/drive_c/`).

When unpacking hits 100%, a popup will say `The required BattlEye service does not exist.` Click OK and close the BSG Launcher completely (check your system tray or run `pkill -f BsgLauncher.exe`). All 80 GB of game files are already unpacked, and SPT does not use BattlEye.

### 2. Install SPT 5.0.0 in an isolated folder

Download the Linux `SPTInstaller` binary (`v3.1.0.0` or newer) from https://github.com/SP-Tushonka/installer/releases, place it in `/mnt/storage/Games/Tarkov/SPT/`, and run it from your terminal:

```bash
mkdir -p /mnt/storage/Games/Tarkov/SPT
cd /mnt/storage/Games/Tarkov/SPT
./SPTInstaller
```

Point the installer to your live game folder (`/mnt/storage/Games/Tarkov/wine-prefix/drive_c/Battlestate Games/Escape from Tarkov`) and let it copy, downgrade (`49322 -> 48982`), and extract SPT 5.0.0. Keep 83 GB free for the copy.

### 3. Install the 22-mod Vanilla+ PvE pack

SPT 5.0.0 shipped on December 22, 2026 on Unity 6 with IL2CPP and BepInEx 6, so older SPT 4.1.x mods (including SAIN, Waypoints, Questing Bots, Looting Bots, and SVM) will crash the game until their authors port them. Every mod in `modpack.json` targets SPT 5.0.0 and carries Fika compatibility on `sp-mod.com`.

Run the installer against your SPT folder:

```bash
./install-modpack.py --spt-dir /mnt/storage/Games/Tarkov/SPT
```

On my machine, `SPT.Server.Linux` booted all 8 server mods (including Fika Server 3.0.0) with zero errors in 9 seconds. Pass `--skip-fika` if you do not want the co-op plugin.

### 4. Register the unified TUI shortcut

```bash
./scripts/install-desktop-shortcut.sh /mnt/storage/Games/Tarkov
```

Open `SPT Tarkov` from your app menu (or run `SPT_BASE_DIR=/mnt/storage/Games/Tarkov ./spt-tui.py`). Press Enter to start the server, wait for port 6969, and open the SPT Launcher. On the first launch inside `SPT.Launcher.Linux`, pick `GE-Proton11-19-x86_64`, set a dedicated Wine prefix (such as `/mnt/storage/Games/Tarkov/spt-prefix`), create your local profile with the Edge of Darkness edition, and start the game. Press `F12` in-game to configure any mod through Better BepInEx.

## Included mods (SPT 5.0.0 + Fika 3.0.0)

| Mod | Category | Role |
| :--- | :--- | :--- |
| Project Fika 3.0.0 (Client + Server) | Co-op | Private PvE co-op over Tailscale or LAN |
| BigBrain 2.0.0 | Bots | AI layer framework (base for future SAIN and Questing Bots ports) |
| Parmesan 2.0.0 | Bots | Makes Partizan hunt AI PMCs instead of focusing only on the player |
| HandsAreNotBusy 2.0.0 | Fixes | Clears the locked-hands softlock bug |
| Dynamic Maps 1.4.0 | Maps | In-game map with player position, extracts, and quest markers |
| Better BepInEx 2.0.0 | UI | Cleaner `F12` configuration menu in-game |
| Item Valuation 3.0.0 | Loot | Colors items by market value |
| BALL 1.2.0 | Ammo | Shows pen and damage inside the magazine loading list |
| Munitions Expert 4.0.0 | Ammo | Shows hidden ammo and explosive attributes |
| Armor Expert 4.0.0 | Equipment | Shows hidden armor and headset attributes |
| MergeConsumables 2.0.0 | Loot | Combines partial medkits, food, and water |
| Cabinet Looter 2.0.0 | Loot | Searches all four filing cabinet drawers at once |
| Keys In Loot (KIL) 3.0.0 | Loot | Improves quest key drops on scavs and jackets |
| Repair All Equipped 2.0.0 | UI | One-click repair for equipped gear |
| Better Flea 3.0.0 | Flea | Live-style Flea Market pricing |
| Fast Sell In Flea 1.4.0 | Flea | Quick-sell button for the Flea Market |
| Hide Locked Flea 2.0.1 | Flea | Filter to hide locked Flea offers |
| Brighter Interiors 1.1.2 | Visuals | Fixes overly dark indoor areas like Interchange and Dorms |
| BrightLasers 4.0.0 | Visuals | Makes tactical weapon lasers clearly visible |
| Clean Face Shields 2.0.0 | Visuals | Removes smudge and distortion on helmet visors |
| Transparent Sights 0.2.3 | Visuals | Less obstructive sight housings while aiming |
| StatTrack 3.0.0 | Stats | Tracks kills and headshots per weapon |

## What is still missing

SAIN, Waypoints, Questing Bots, Looting Bots, and SVM are still on SPT 4.1.x as of December 23, 2026 because of the Unity 6 and IL2CPP switch. Watch https://sp-mod.com filtered by `5.0.0` (or add their IDs to `modpack.json` once they ship) and re-run `install-modpack.py` without wiping your profile.
