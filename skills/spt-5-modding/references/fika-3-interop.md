# Project Fika 3.0 Interop (SPT 5.0)

## 1. Soft-Detecting Fika Without a Hard Reference

Check `IL2CPPChainloader.Instance.Plugins` (not BepInEx 5's `Chainloader.PluginInfos`) so your mod works cleanly both with and without Fika installed:

```csharp
using BepInEx.Unity.IL2CPP;

public static bool IsFikaInstalled()
    => IL2CPPChainloader.Instance.Plugins.ContainsKey("com.fika.core");
```

## 2. Checking Solo vs. Multiplayer Session

In Fika 3.0.0, **do not** use `Singleton<IFikaNetworkManager>`. Use `Fika.Core.Main.FikaGlobals` and `Fika.Core.Main.Utils.FikaBackendUtils`:

| Check | Fika 3.0 API | Meaning |
|---|---|---|
| Network active | `FikaGlobals.NetworkManager != null` | A Fika network manager instance exists |
| Singleplayer | `FikaBackendUtils.IsSinglePlayer` | Running in offline solo mode |
| Host / Server | `FikaBackendUtils.IsServer` | Hosting a Fika raid |
| Remote Client | `FikaBackendUtils.IsClient` | Connected to another host |
| Headless | `FikaBackendUtils.IsHeadless` | Dedicated headless client |

### Reflection-Based Solo Guard (Zero Compile Dependency on Fika)

When your mod performs solo-only actions (such as freezing `Time.timeScale = 0f`), query `FikaBackendUtils.IsSinglePlayer` via reflection when `com.fika.core` is loaded:

```csharp
using System;
using BepInEx.Unity.IL2CPP;

public static bool CanPauseSafely()
{
    if (!IL2CPPChainloader.Instance.Plugins.ContainsKey("com.fika.core"))
    {
        return true;
    }

    var utilsType = Type.GetType("Fika.Core.Main.Utils.FikaBackendUtils, Fika.Core");
    var prop = utilsType?.GetProperty("IsSinglePlayer");
    if (prop?.GetValue(null) is bool isSinglePlayer)
    {
        return isSinglePlayer;
    }

    // Fail closed if Fika is installed but session state cannot be confirmed.
    return false;
}
```

## 3. Hard Dependency Rules (When Referencing Fika Directly)

- Add `[BepInDependency("com.fika.core", BepInDependency.DependencyFlags.SoftDependency)]` (or `HardDependency`).
- Never send packets or mutate `FikaPlayer` state off Unity's main thread.
- Always clean up `Time.timeScale` and UI overlays on `OnDestroy()` / raid end so co-op transitions never stay frozen.
