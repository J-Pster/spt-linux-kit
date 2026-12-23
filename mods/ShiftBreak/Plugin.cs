using BepInEx;
using BepInEx.Configuration;
using BepInEx.Logging;
using BepInEx.Unity.IL2CPP;
using SPTushonka.Reflection.Patching;
using UnityEngine;

namespace ShiftBreak;

[BepInPlugin(PluginGuid, PluginName, PluginVersion)]
[BepInDependency("com.sptushonka.core")]
public class Plugin : BasePlugin
{
    public const string PluginGuid = "com.jpster.shiftbreak";
    public const string PluginName = "ShiftBreak";
    public const string PluginVersion = "1.0.0";

    internal static ManualLogSource LogSource;

    internal static ConfigEntry<KeyCode> PauseHotkey;
    internal static ConfigEntry<KeyCode> EmergencyExtractHotkey;
    internal static ConfigEntry<float> DoubleTapWindowSeconds;
    internal static ConfigEntry<int> LootForfeitPercent;
    internal static ConfigEntry<bool> AutoPauseOnEscMenu;
    internal static ConfigEntry<bool> MuteAudioOnPause;
    internal static ConfigEntry<bool> ShowPauseOverlay;

    public override void Load()
    {
        LogSource = Log;

        PauseHotkey = Config.Bind(
            "1. Pause",
            "Pause Hotkey",
            KeyCode.F9,
            "Toggle in-raid pause (solo raids only; disabled automatically in Fika multiplayer).");

        AutoPauseOnEscMenu = Config.Bind(
            "1. Pause",
            "Auto-Pause On ESC Menu",
            true,
            "Automatically pause solo raids when opening the ESC pause menu and resume when closing it.");

        MuteAudioOnPause = Config.Bind(
            "1. Pause",
            "Mute Audio On Pause",
            true,
            "Pause game audio while the raid is paused.");

        ShowPauseOverlay = Config.Bind(
            "1. Pause",
            "Show Pause Overlay",
            true,
            "Display an on-screen banner while the raid is paused via hotkey.");

        EmergencyExtractHotkey = Config.Bind(
            "2. Emergency Extract",
            "Emergency Extract Hotkey",
            KeyCode.F10,
            "Press twice within the confirmation window to extract immediately (solo raids only).");

        DoubleTapWindowSeconds = Config.Bind(
            "2. Emergency Extract",
            "Double-Tap Window (Seconds)",
            3.0f,
            new ConfigDescription(
                "Time window in seconds to confirm Emergency Extract with a second keypress or click.",
                new AcceptableValueRange<float>(1.0f, 10.0f)));

        LootForfeitPercent = Config.Bind(
            "2. Emergency Extract",
            "Found-in-Raid Loot Tax (%)",
            40,
            new ConfigDescription(
                "Percentage of Found-in-Raid items in backpack, rig, and pockets forfeited on emergency extract. Equipped gear and secure container are never touched.",
                new AcceptableValueRange<int>(0, 100)));

        new RaidStartPatch().Enable();
        new MenuScreenPatch().Enable();
        new MenuScreenShowPatch().Enable();
        ModulePatch.Summarise(PluginName);
        LogSource.LogInfo($"{PluginName} {PluginVersion} loaded.");
    }
}
