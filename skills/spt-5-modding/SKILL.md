---
name: spt-5-modding
description: Build, port, and validate SPT 5.0 client (IL2CPP/BepInXDX/.NET 10) and server mods, including Fika 3.0 interop.
---

# SPT 5.0 Modding

**Paths:** `${CLAUDE_SKILL_DIR}` is the directory containing this `SKILL.md`. On harnesses that do not expand `${CLAUDE_SKILL_DIR}`, resolve `references/` and `scripts/` relative to this `SKILL.md` directory.

Build, port, and verify Single Player Tarkov (SPT) 5.0 mods on EFT `1.3.5.1` (Unity 6 `6000.5.7f1`, IL2CPP, BepInXDX / BepInEx 6, `.NET 10`).

## Hard Rules

1. **Always validate with the bundled script before declaring a mod ready:**
   ```bash
   node "${CLAUDE_SKILL_DIR}/scripts/check-spt-mod.mjs" --path <mod-project-dir>
   ```
2. **Never patch with raw Harmony:** Always subclass `SPTushonka.Reflection.Patching.ModulePatch`. SPT disables mods calling `[HarmonyPatch]`, `Harmony.PatchAll`, or `harmony.Patch` (`SPT0014`).
3. **Never write IL transpilers on client mods:** EFT 1.3.5.1 is native IL2CPP; `[PatchTranspiler]` and `[PatchILManipulator]` do not exist (`SPT0005`). Use prefix/postfix/finalizer or patch called methods instead.
4. **Never guess game type or method names:** Inspect the restored `EscapeFromTushonka.GameLibs` assemblies (or `[game]/BepInEx/interop/Assembly-CSharp.dll`) before writing patches.
5. **Never ship game, BepInEx, or SPT DLLs:** Keep `IncludeAssets="compile" PrivateAssets="all"` on client package references.

## Mode Router

Read only the L3 reference matching the task:

| Mode | When to Use | Read First (L3) |
|---|---|---|
| **`setup`** | Configure `nuget.config`, `.csproj`, local references, build/deploy paths | `references/nuget-and-build.md` |
| **`client`** | Write or debug a BepInXDX IL2CPP plugin (`BasePlugin`, `ModulePatch`, `MonoBehaviour`) | `references/client-il2cpp-bepinxdx.md` |
| **`server`** | Write or port a `.NET 10` ASP.NET Core SPT 5.0 server mod (`SptVersion ~5.0.0`) | `references/server-dotnet10.md` |
| **`fika`** | Make a client mod safe with Project Fika 3.0 (solo-only guards, host/client checks) | `references/fika-3-interop.md` |

## Standard Workflow

### 1. Scaffold Project
1. Read `references/nuget-and-build.md`.
2. Create `nuget.config` with `<packageSourceMapping>` pinning `BepInEx.*`, `Il2CppInterop.*`, `UnityEngine.Modules*`, `EscapeFromTushonka.*`, and `SPTushonka.*` to `https://nuget.sp-tushonka.com/v3/index.json`.
3. Target `net10.0` with `<AllowUnsafeBlocks>true</AllowUnsafeBlocks>` for client mods, or `Sdk="Microsoft.NET.Sdk.Web"` for server mods.
4. Run `dotnet restore` to pull `EscapeFromTushonka.GameLibs` and `SPTushonka.Analyzers.IL2CPP`.

### 2. Inspect Real Game Signatures
1. Query the hollowed `Assembly-CSharp.dll` from the NuGet cache (`~/.nuget/packages/escapefromtushonka.gamelibs/`) or `[SPT]/BepInEx/interop/Assembly-CSharp.dll` using `ilspycmd`, `monodis`, or `System.Reflection.Metadata`.
2. Verify exact class names, method signatures, overloads, and `[CallerCount]` before writing any `ModulePatch`.

### 3. Implement Mod
1. **Client (`references/client-il2cpp-bepinxdx.md`):**
   - Subclass `BasePlugin` (never `BaseUnityPlugin`) with `[BepInDependency("com.sptushonka.core")]`.
   - Put frame loops (`Update`, `OnGUI`) in a `MonoBehaviour` with `public MyComp(IntPtr ptr) : base(ptr) {}`.
   - Enable patches in `Load()` and call `ModulePatch.Summarise("ModName")`.
   - Use `TryCast<T>()` for generic IL2CPP classes/arrays, `TryUnbox<T>()` for boxed structs/enums, `.AsManaged()` for IL2CPP `Task`, and `MainThread.Post(...)` / `using var _ = MainThread.AttachToIl2Cpp()` off-thread.
2. **Server (`references/server-dotnet10.md`):**
   - Set `SptVersion = new("~5.0.0")` in mod metadata.
   - Use `itemHelper.IsOfBaseclass(...)`, `Roles.PmcUsec`/`Roles.PmcBear`, and `ItemLocationOrIndex`.
3. **Fika 3.0 safety (`references/fika-3-interop.md`):**
   - Detect Fika via `IL2CPPChainloader.Instance.Plugins` (not `Chainloader.PluginInfos`).
   - Guard solo-only mechanics (such as pausing `Time.timeScale`) when remote peers are present.

### 4. Build, Validate, and Deploy
1. Run `node "${CLAUDE_SKILL_DIR}/scripts/check-spt-mod.mjs" --path <mod-project-dir>` and fix all errors.
2. Run `dotnet build -c Release` and resolve all `SPT0001`-`SPT0404` analyzer warnings.
3. Run unit tests (`dotnet test`) for pure logic (config parsing, loot/math helpers).
4. Deploy:
   - Client: copy `<Mod>.dll` + `<Mod>.pdb` to `<SPT>/BepInEx/plugins/<Mod>/`.
   - Server: copy `<Mod>.dll` + `<Mod>.pdb` to `<SPT>/SPT_Runtime/user/mods/<mod-name>/`.
5. Check logs after launch: `<SPT>/BepInEx/LogOutput.log`, `<SPT>/tushonka.log`, and `<SPT>/SPT_Runtime/user/logs/`.

## Verification Before Finishing

Never declare an SPT 5.0 mod complete until:
1. `check-spt-mod.mjs --path <mod-dir>` exits `0` with zero errors.
2. `dotnet build -c Release` succeeds with zero errors and zero unresolved `SPT*` IL2CPP warnings.
3. All unit tests pass (`dotnet test`).
4. **Escape hatch:** If `.NET 10 SDK` is missing or a target method is inlined/shared (`SPT0001`-`SPT0003`) with no verified caller, stop and list `### Blockers` instead of guessing.
