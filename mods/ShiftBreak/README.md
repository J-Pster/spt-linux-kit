# ShiftBreak

SPT 5.0.0 client mod (BepInXDX / IL2CPP / .NET 10) for players who need to step away mid-raid.

## Features

- **Native ESC pause menu buttons:** Clones Tarkov's native `DefaultUIButton` inside the in-raid `ESC` menu (`PAUSE RAID / RESUME RAID` and `EMERGENCY EXTRACT` with live confirmation countdown and tooltips). Hidden automatically on the main menu.
- **Auto-pause on ESC (configurable):** Automatically pauses solo raids when opening the `ESC` menu and resumes when closing it.
- **In-raid pause (`F9`):** Freezes `Time.timeScale`, mutes audio, unlocks the cursor, and shows a pause banner. Restores time scale automatically on raid end.
- **Emergency extract (`F10` x2 or click twice in ESC menu):** Triggers an immediate `Survived` extraction while forfeiting a configurable percentage (default `40%`) of Found-in-Raid leaf items from backpack, rig, and pockets. Equipped gear, secure container, and quest items are never touched.
- **Project Fika 3.0 safe:** Automatically disables pause and emergency extract during multiplayer sessions.

All hotkeys, auto-pause toggle, confirmation window, overlay toggle, and loot tax percentage are configurable in-game via `F12`.

## Build and test

```bash
dotnet build ShiftBreak.csproj -c Release
dotnet test ShiftBreak.Tests/ShiftBreak.Tests.csproj -c Release
```

Copy `bin/Release/net10.0/ShiftBreak.dll` and `ShiftBreak.pdb` to `<SPT>/BepInEx/plugins/ShiftBreak/`.
