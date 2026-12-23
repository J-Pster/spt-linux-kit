using System;
using System.Reflection;
using EFT.UI;
using HarmonyLib;
using SPTushonka.Reflection.Patching;
using UnityEngine;

namespace ShiftBreak;

public class MenuScreenPatch : ModulePatch
{
    protected override MethodBase GetTargetMethod()
    {
        return AccessTools.Method(typeof(MenuScreen), nameof(MenuScreen.Awake));
    }

    [PatchPostfix]
    public static void Postfix(MenuScreen __instance)
    {
        if (__instance == null)
        {
            return;
        }

        var buttons = __instance.gameObject.GetComponent<MenuScreenButtons>()
                      ?? __instance.gameObject.AddComponent<MenuScreenButtons>();
        buttons.AttachTo(__instance);
    }
}

public class MenuScreenShowPatch : ModulePatch
{
    protected override MethodBase GetTargetMethod()
    {
        return AccessTools.Method(typeof(MenuScreen), nameof(MenuScreen.ChangeScreenInGameStatus));
    }

    [PatchPostfix]
    public static void Postfix(MenuScreen __instance)
    {
        if (__instance == null)
        {
            return;
        }

        var buttons = __instance.gameObject.GetComponent<MenuScreenButtons>()
                      ?? __instance.gameObject.AddComponent<MenuScreenButtons>();
        buttons.AttachTo(__instance);
        buttons.RefreshInRaidState();
    }
}

/// <summary>
/// Clones Tarkov's native DefaultUIButton inside the in-raid ESC MenuScreen so Pause / Resume
/// and Emergency Extract match Tarkov's typography, hover animations, sound, and tooltips.
/// </summary>
public class MenuScreenButtons : MonoBehaviour
{
    public MenuScreenButtons(IntPtr pointer) : base(pointer)
    {
    }

    private MenuScreen _menuScreen;
    private DefaultUIButton _pauseButton;
    private DefaultUIButton _extractButton;
    private string _lastPauseLabel;
    private string _lastExtractLabel;
    private bool _buttonsCreated;

    internal void AttachTo(MenuScreen menuScreen)
    {
        _menuScreen = menuScreen;
        EnsureButtonsCreated();
    }

    internal void RefreshInRaidState()
    {
        bool inRaid = RaidController.Active != null;
        SetButtonsVisible(inRaid);
        if (inRaid)
        {
            RaidController.Active.OnEscMenuOpened();
            UpdateButtonStates(force: true);
        }
    }

    private void OnEnable()
    {
        if (_menuScreen == null)
        {
            _menuScreen = GetComponent<MenuScreen>();
        }

        EnsureButtonsCreated();
        RefreshInRaidState();
    }

    private void OnDisable()
    {
        RaidController.Active?.OnEscMenuClosed();
    }

    private void Update()
    {
        if (!_buttonsCreated || RaidController.Active == null)
        {
            return;
        }

        UpdateButtonStates(force: false);
    }

    private void EnsureButtonsCreated()
    {
        if (_buttonsCreated || _menuScreen == null)
        {
            return;
        }

        var template = _menuScreen._disconnectButton ?? _menuScreen._playButton;
        if (template == null)
        {
            Plugin.LogSource.LogWarning("ShiftBreak: Could not locate MenuScreen button template.");
            return;
        }

        var parent = template.transform.parent;
        int insertIndex = template.transform.GetSiblingIndex();

        _pauseButton = CloneButton(template, parent, "ShiftBreak_PauseButton", insertIndex);
        _extractButton = CloneButton(template, parent, "ShiftBreak_ExtractButton", insertIndex + 1);

        if (_pauseButton != null)
        {
            _pauseButton.OnClick.RemoveAllListeners();
            _pauseButton.OnClick.AddListener(new Action(OnPauseButtonClicked));
        }

        if (_extractButton != null)
        {
            _extractButton.OnClick.RemoveAllListeners();
            _extractButton.OnClick.AddListener(new Action(OnExtractButtonClicked));
        }

        _buttonsCreated = _pauseButton != null && _extractButton != null;
        if (_buttonsCreated)
        {
            Plugin.LogSource.LogInfo("ShiftBreak: Native ESC menu buttons initialized.");
        }
    }

    private static DefaultUIButton CloneButton(
        DefaultUIButton template,
        Transform parent,
        string objectName,
        int siblingIndex)
    {
        var clone = Instantiate(template, parent);
        clone.name = objectName;
        clone.transform.SetSiblingIndex(siblingIndex);
        clone.gameObject.SetActive(false);
        return clone;
    }

    private void SetButtonsVisible(bool visible)
    {
        if (_pauseButton != null)
        {
            _pauseButton.gameObject.SetActive(visible);
        }

        if (_extractButton != null)
        {
            _extractButton.gameObject.SetActive(visible);
        }
    }

    private void UpdateButtonStates(bool force)
    {
        var raid = RaidController.Active;
        if (raid == null || !_buttonsCreated)
        {
            return;
        }

        bool solo = FikaGuard.IsSoloSession();
        int fontSize = _menuScreen._disconnectButton != null ? _menuScreen._disconnectButton.HeaderSize : 24;

        // Pause / Resume button
        string pauseLabel = raid.IsPaused
            ? $"RESUME RAID [{Plugin.PauseHotkey.Value}]"
            : $"PAUSE RAID [{Plugin.PauseHotkey.Value}]";

        if (force || pauseLabel != _lastPauseLabel)
        {
            _lastPauseLabel = pauseLabel;
            _pauseButton.SetRawText(pauseLabel, fontSize);
            _pauseButton.Interactable = solo;
            _pauseButton.SetTooltips(
                "Freeze raid time, AI, and audio (solo raids only).",
                "Disabled during Project Fika multiplayer raids.");
        }

        // Emergency Extract button with live confirmation countdown
        string extractLabel;
        if (raid.IsExtracting)
        {
            extractLabel = "EXTRACTING...";
        }
        else if (raid.IsExtractArmed)
        {
            double remaining = raid.ExtractConfirmRemaining;
            int tax = Plugin.LootForfeitPercent.Value;
            extractLabel = $"CONFIRM EXTRACT? (-{tax}% FiR, {remaining:0.0}s)";
        }
        else
        {
            extractLabel = $"EMERGENCY EXTRACT [{Plugin.EmergencyExtractHotkey.Value}]";
        }

        if (force || extractLabel != _lastExtractLabel)
        {
            _lastExtractLabel = extractLabel;
            _extractButton.SetRawText(extractLabel, fontSize);
            _extractButton.Interactable = solo && !raid.IsExtracting;
            _extractButton.SetTooltips(
                $"Click twice to extract immediately (forfeits {Plugin.LootForfeitPercent.Value}% FiR bag/rig/pocket loot; keeps equipped gear & secure container).",
                "Disabled during Project Fika multiplayer raids.");
        }
    }

    private void OnPauseButtonClicked()
    {
        var raid = RaidController.Active;
        if (raid == null)
        {
            return;
        }

        raid.TogglePause(fromMenuButton: true);
        UpdateButtonStates(force: true);
    }

    private void OnExtractButtonClicked()
    {
        var raid = RaidController.Active;
        if (raid == null)
        {
            return;
        }

        raid.HandleEmergencyExtractPress(fromMenuButton: true);
        UpdateButtonStates(force: true);
    }
}
