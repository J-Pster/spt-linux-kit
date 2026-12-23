# Client Modding on IL2CPP + BepInXDX (SPT 5.0)

## Table of Contents
- [1. Plugin Entrypoint and Lifecycle](#1-plugin-entrypoint-and-lifecycle)
- [2. Patching with ModulePatch](#2-patching-with-modulepatch)
- [3. MonoBehaviour and Custom IL2CPP Classes](#3-monobehaviour-and-custom-il2cpp-classes)
- [4. IL2CPP Interop Rules](#4-il2cpp-interop-rules)
- [5. Key Roslyn Analyzer Codes](#5-key-roslyn-analyzer-codes)

## 1. Plugin Entrypoint and Lifecycle

SPT 5.0 ships **BepInXDX** (BepInEx 6 on `.NET 10`). `BaseUnityPlugin` is gone; subclass `BasePlugin`:

```csharp
using BepInEx;
using BepInEx.Configuration;
using BepInEx.Logging;
using BepInEx.Unity.IL2CPP;
using SPTushonka.Reflection.Patching;

namespace MyMod;

[BepInPlugin("com.author.mymod", "My Mod", "1.0.0")]
[BepInDependency("com.sptushonka.core")]
public class Plugin : BasePlugin
{
    internal static ManualLogSource LogSource;

    public override void Load()
    {
        LogSource = Log;
        new RaidStartPatch().Enable();
        ModulePatch.Summarise("My Mod");
    }
}
```

- `[BepInDependency("com.sptushonka.core")]` ensures SPT's core module loads first and installs the Unity main-thread dispatcher for `await`.
- Check other installed mods via `IL2CPPChainloader.Instance.Plugins.TryGetValue("guid", out var info)` (not `Chainloader.PluginInfos`).
- `AddComponent<T>()` in `Load()` runs until game exit; `__instance.gameObject.AddComponent<T>()` inside `GameWorld.OnGameStarted` lives for a single raid and cleans up automatically when `GameWorld` is destroyed.

## 2. Patching with ModulePatch

Always use `SPTushonka.Reflection.Patching.ModulePatch` (`[PatchPrefix]`, `[PatchPostfix]`, `[PatchFinalizer]`, `[PatchReverse]`):

```csharp
using System.Reflection;
using EFT;
using HarmonyLib;
using SPTushonka.Reflection.Patching;

namespace MyMod;

public class RaidStartPatch : ModulePatch
{
    protected override MethodBase GetTargetMethod()
        => AccessTools.Method(typeof(GameWorld), nameof(GameWorld.OnGameStarted));

    [PatchPostfix]
    public static void Postfix(GameWorld __instance)
    {
        __instance.gameObject.AddComponent<RaidController>();
    }
}
```

- Patch methods must be `static` (`SPT0012`) and enabled with `.Enable()` (`SPT0013`).
- Pass parameter types to `AccessTools.Method` when overloads exist (`SPT0006`).
- No `[PatchTranspiler]` or `[PatchILManipulator]` (`SPT0005`): replace with prefix (`return false`) or patch called methods.
- Avoid patching inlined methods (`SPT0001`/`SPT0002`), shared empty/trivial getters (`SPT0003`), or game fields (`SPT0010`).

## 3. MonoBehaviour and Custom IL2CPP Classes

Every class inheriting from `MonoBehaviour` or any game/Unity type requires a public `IntPtr` constructor (`SPT0301`):

```csharp
using System;
using UnityEngine;

public class RaidController : MonoBehaviour
{
    public RaidController(IntPtr pointer) : base(pointer) { }

    private void Update() { }
    private void OnDestroy() { }
}
```

- `AddComponent<T>()` auto-registers the type in IL2CPP on first use. For types instantiated first by game code (prefabs/JSON), call `Il2CppInjection.RegisterAll(typeof(Plugin).Assembly, Log)` in `Load()`.
- For custom subclasses of plain game classes instantiated via `new` or JSON fields, use `[GameClass]` + `[GameField]` / `[GameComponent]` from `SPTushonka.GameClasses` on `partial` classes/properties.

## 4. IL2CPP Interop Rules

- **Visibility:** All game members (including private fields/methods) are public in interop. Game fields are properties, so `AccessTools.Field` returns null (`SPT0008`) and fields cannot be passed by `ref`.
- **Casting:** Standard `is`/`as` works on regular game types (`player is LocalPlayer lp`). Use `TryCast<T>()` for generic classes/arrays (`SPT0101`) and `TryUnbox<T>(out var v)` for boxed structs/enums (`SPT0102`).
- **Collections:** `foreach` and LINQ work on `Il2CppSystem.Collections.Generic.List<T>`, but copy hot loops once with `.ToManagedList()` (from `SPTushonka.Reflection.Il2Cpp`). Convert back with `.ToIl2CppList()`.
- **Reference-holding structs:** `MongoID`, `DamageInfo`, etc. are interop classes whose default is `null` (`SPT0103`/`SPT0104`). Initialize before use.
- **Delegates & Async:** Wrap lambdas in `new Action(...)` when assigning to `Il2CppSystem.Action`. Await game tasks via `await task.AsManaged()`. Replace async methods in a prefix via `MyAsync().ToIl2Cpp()`.
- **Threads:** Unity APIs require the main thread (`MainThread.Post(action)`). Background threads touching game objects must use `using var scope = MainThread.AttachToIl2Cpp();` or the game hangs on exit (`SPT0201`).
- **Unity 6 (`6000.5.7f1`):** Rebuild all AssetBundles with Unity `6000.5.7f1`; Unity 2022.3 bundles fail or misrender.

## 5. Key Roslyn Analyzer Codes

| Code | Meaning | Fix |
|---|---|---|
| `SPT0001`/`SPT0002` | Patch target is inlined by IL2CPP | Patch the caller methods named in the warning |
| `SPT0003` | Patch target shares native code | Patch a method with distinct logic |
| `SPT0005` | Transpiler/IL manipulator used | Rewrite as prefix/postfix or patch callees |
| `SPT0013` | `ModulePatch` never enabled | Call `.Enable()` in `Plugin.Load()` |
| `SPT0014` | Direct Harmony usage | Subclass `ModulePatch` |
| `SPT0101`/`SPT0102` | Unsafe cast on generic/boxed IL2CPP type | Use `TryCast<T>()` / `TryUnbox<T>()` |
| `SPT0201`/`SPT0202` | Thread not detached / off main thread | Use `MainThread.AttachToIl2Cpp()` / `MainThread.Post` |
| `SPT0301` | Missing `IntPtr` constructor | Add `public T(IntPtr ptr) : base(ptr) {}` |
| `SPT0304` | Inheriting `BaseUnityPlugin` | Inherit `BasePlugin` |
