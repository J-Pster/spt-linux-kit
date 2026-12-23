using System;
using System.Collections.Generic;
using Comfort.Common;
using EFT;
using EFT.Communications;
using EFT.InventoryLogic;
using ShiftBreak.Core;
using UnityEngine;

namespace ShiftBreak;

public class RaidController : MonoBehaviour
{
    public RaidController(IntPtr pointer) : base(pointer)
    {
    }

    internal static RaidController Active { get; private set; }

    private GameWorld _gameWorld;
    private bool _isPaused;
    private bool _pausedByMenu;
    private bool _menuOpen;
    private bool _extracting;
    private float _previousTimeScale = 1f;
    private CursorLockMode _previousLockState = CursorLockMode.Locked;
    private bool _previousCursorVisible;
    private readonly DoubleTapArmState _extractArm = new();
    private GUIStyle _boxStyle;
    private GUIStyle _titleStyle;
    private GUIStyle _subStyle;

    internal bool IsPaused => _isPaused;
    internal bool IsExtracting => _extracting;
    internal bool IsExtractArmed => _extractArm.IsArmed(Time.unscaledTimeAsDouble);
    internal double ExtractConfirmRemaining => _extractArm.RemainingSeconds(Time.unscaledTimeAsDouble);

    internal void Init(GameWorld gameWorld)
    {
        _gameWorld = gameWorld;
        Active = this;
        Plugin.LogSource.LogInfo(
            $"ShiftBreak active on {gameWorld.LocationId} " +
            $"(Pause={Plugin.PauseHotkey.Value}, Extract={Plugin.EmergencyExtractHotkey.Value}).");
    }

    internal void OnEscMenuOpened()
    {
        _menuOpen = true;
        if (Plugin.AutoPauseOnEscMenu.Value && !_isPaused && FikaGuard.IsSoloSession())
        {
            PauseRaid(unlockCursor: false, fromMenu: true);
        }
    }

    internal void OnEscMenuClosed()
    {
        _menuOpen = false;
        _extractArm.Reset();
        if (_pausedByMenu && _isPaused)
        {
            ResumeRaid(restoreCursor: false);
        }
    }

    private void Update()
    {
        if (_extracting || _gameWorld == null)
        {
            return;
        }

        if (Input.GetKeyDown(Plugin.PauseHotkey.Value))
        {
            TogglePause(fromMenuButton: false);
        }

        if (Input.GetKeyDown(Plugin.EmergencyExtractHotkey.Value))
        {
            HandleEmergencyExtractPress(fromMenuButton: false);
        }
    }

    internal void TogglePause(bool fromMenuButton)
    {
        if (!_isPaused && !FikaGuard.IsSoloSession())
        {
            NotificationManager.DisplayWarningNotification(
                "ShiftBreak: Pause is disabled during Fika multiplayer raids.");
            return;
        }

        if (_isPaused)
        {
            ResumeRaid(restoreCursor: !fromMenuButton && !_menuOpen);
        }
        else
        {
            PauseRaid(unlockCursor: !fromMenuButton && !_menuOpen, fromMenu: false);
        }
    }

    private void PauseRaid(bool unlockCursor, bool fromMenu)
    {
        _previousTimeScale = Time.timeScale > 0.01f ? Time.timeScale : 1f;
        _previousLockState = Cursor.lockState;
        _previousCursorVisible = Cursor.visible;

        Time.timeScale = 0f;
        if (Plugin.MuteAudioOnPause.Value)
        {
            AudioListener.pause = true;
        }

        if (unlockCursor)
        {
            Cursor.lockState = CursorLockMode.None;
            Cursor.visible = true;
        }

        _isPaused = true;
        _pausedByMenu = fromMenu;

        Plugin.LogSource.LogInfo(fromMenu ? "Raid auto-paused (ESC menu)." : "Raid paused.");
    }

    private void ResumeRaid(bool restoreCursor)
    {
        Time.timeScale = _previousTimeScale > 0.01f ? _previousTimeScale : 1f;
        AudioListener.pause = false;
        if (restoreCursor)
        {
            Cursor.lockState = _previousLockState;
            Cursor.visible = _previousCursorVisible;
        }
        _isPaused = false;
        _pausedByMenu = false;

        Plugin.LogSource.LogInfo("Raid resumed.");
    }

    internal void HandleEmergencyExtractPress(bool fromMenuButton)
    {
        if (_extracting)
        {
            return;
        }

        if (!FikaGuard.IsSoloSession())
        {
            NotificationManager.DisplayWarningNotification(
                "ShiftBreak: Emergency Extract is disabled during Fika multiplayer raids.");
            return;
        }

        double window = Plugin.DoubleTapWindowSeconds.Value;
        var result = _extractArm.Press(Time.unscaledTimeAsDouble, window);

        if (result == DoubleTapResult.Armed)
        {
            int tax = Plugin.LootForfeitPercent.Value;
            string prompt = fromMenuButton
                ? $"ShiftBreak: Click Emergency Extract again within {window:0.#}s to confirm (forfeits {tax}% FiR bag/rig/pocket loot)."
                : $"ShiftBreak: Press {Plugin.EmergencyExtractHotkey.Value} again within {window:0.#}s for Emergency Extract (forfeits {tax}% FiR bag/rig/pocket loot).";
            NotificationManager.DisplayWarningNotification(prompt);
            return;
        }

        ExecuteEmergencyExtract();
    }

    private void ExecuteEmergencyExtract()
    {
        _extracting = true;
        if (_isPaused)
        {
            ResumeRaid(restoreCursor: false);
        }

        try
        {
            var player = _gameWorld.MainPlayer;
            if (player == null)
            {
                Plugin.LogSource.LogWarning("Emergency Extract aborted: MainPlayer is null.");
                _extracting = false;
                return;
            }

            int removed = ApplyLootTax(player, Plugin.LootForfeitPercent.Value);
            string exitName = ResolveExitName(player);

            var localGame = ResolveLocalGame();
            if (localGame == null)
            {
                Plugin.LogSource.LogError("Emergency Extract failed: could not locate active LocalGame.");
                NotificationManager.DisplayWarningNotification(
                    "ShiftBreak: Could not locate active LocalGame to extract.");
                _extracting = false;
                return;
            }

            NotificationManager.DisplayMessageNotification(
                $"ShiftBreak: Emergency Extract triggered ({removed} FiR item(s) forfeited).");
            Plugin.LogSource.LogInfo(
                $"Triggering Emergency Extract (exit='{exitName}', forfeited={removed}).");

            localGame.Stop(player.ProfileId, ExitStatus.Survived, exitName, 0f);
        }
        catch (Exception ex)
        {
            Plugin.LogSource.LogError($"Emergency Extract error: {ex}");
            _extracting = false;
        }
    }

    private int ApplyLootTax(Player player, int forfeitPercent)
    {
        if (forfeitPercent <= 0)
        {
            return 0;
        }

        var invController = player.InventoryController;
        var equipment = invController?.Inventory?.Equipment;
        if (invController == null || equipment == null)
        {
            return 0;
        }

        var candidates = new List<LootCandidate>();
        var itemsById = new Dictionary<string, Item>(StringComparer.Ordinal);

        CollectSlotItems(equipment, EquipmentSlot.Backpack, LootContainerKind.Backpack, candidates, itemsById);
        CollectSlotItems(equipment, EquipmentSlot.TacticalVest, LootContainerKind.TacticalVest, candidates, itemsById);
        CollectSlotItems(equipment, EquipmentSlot.Pockets, LootContainerKind.Pockets, candidates, itemsById);

        int seed = Environment.TickCount ^ (player.ProfileId?.GetHashCode() ?? 0);
        var taxedIds = LootTaxCalculator.SelectTaxedItemIds(candidates, forfeitPercent, seed);

        int removedCount = 0;
        foreach (string id in taxedIds)
        {
            if (itemsById.TryGetValue(id, out var item))
            {
                invController.RemoveItem(item, null);
                removedCount++;
            }
        }

        return removedCount;
    }

    private static void CollectSlotItems(
        InventoryEquipment equipment,
        EquipmentSlot slotType,
        LootContainerKind containerKind,
        List<LootCandidate> candidates,
        Dictionary<string, Item> itemsById)
    {
        var slot = equipment.GetSlot(slotType);
        if (slot?.ContainedItem is not CompoundItem rootContainer)
        {
            return;
        }

        CollectFromCompound(rootContainer, containerKind, candidates, itemsById);
    }

    private static void CollectFromCompound(
        CompoundItem compound,
        LootContainerKind containerKind,
        List<LootCandidate> candidates,
        Dictionary<string, Item> itemsById)
    {
        var grids = compound.Grids;
        if (grids == null)
        {
            return;
        }

        foreach (var grid in grids)
        {
            if (grid?.Items == null)
            {
                continue;
            }

            foreach (var item in grid.Items)
            {
                if (item == null || string.IsNullOrEmpty(item.Id))
                {
                    continue;
                }

                bool hasChildren = false;
                if (item is CompoundItem nested)
                {
                    hasChildren = !nested.IsEmpty;
                    CollectFromCompound(nested, containerKind, candidates, itemsById);
                }

                if (!itemsById.ContainsKey(item.Id))
                {
                    itemsById[item.Id] = item;
                    candidates.Add(new LootCandidate(
                        ItemId: item.Id,
                        Container: containerKind,
                        SpawnedInSession: item.SpawnedInSession,
                        IsQuestItem: item.QuestItem,
                        HasChildren: hasChildren));
                }
            }
        }
    }

    private string ResolveExitName(Player player)
    {
        try
        {
            var points = _gameWorld.ExfiltrationController?.EligiblePoints(player.Profile);
            if (points != null)
            {
                foreach (var point in points)
                {
                    if (!string.IsNullOrEmpty(point?.Settings?.Name))
                    {
                        return point.Settings.Name;
                    }
                }
            }
        }
        catch (Exception ex)
        {
            Plugin.LogSource.LogWarning($"Could not resolve eligible exit name: {ex.Message}");
        }

        return "Emergency Evac";
    }

    private static LocalGame ResolveLocalGame()
    {
        if (Singleton<AbstractGame>.Instantiated && Singleton<AbstractGame>.Instance is LocalGame game)
        {
            return game;
        }

        return FindObjectOfType<LocalGame>();
    }

    private void OnGUI()
    {
        // Avoid overlapping the native ESC MenuScreen; show the HUD banner only when paused via hotkey.
        if (!_isPaused || _menuOpen || !Plugin.ShowPauseOverlay.Value)
        {
            return;
        }

        EnsureGuiStyles();

        const float width = 460f;
        const float height = 110f;
        float x = (Screen.width - width) * 0.5f;
        float y = Screen.height * 0.14f;

        GUI.Box(new Rect(x, y, width, height), GUIContent.none, _boxStyle);
        GUI.Label(new Rect(x, y + 18f, width, 34f), "SHIFT BREAK  —  RAID PAUSED", _titleStyle);
        GUI.Label(
            new Rect(x, y + 58f, width, 30f),
            $"[{Plugin.PauseHotkey.Value}] Resume   |   [{Plugin.EmergencyExtractHotkey.Value} x2] Emergency Extract",
            _subStyle);
    }

    private void EnsureGuiStyles()
    {
        if (_boxStyle != null)
        {
            return;
        }

        var tex = new Texture2D(1, 1);
        tex.SetPixel(0, 0, new Color(0.06f, 0.08f, 0.11f, 0.88f));
        tex.Apply();

        _boxStyle = new GUIStyle(GUI.skin.box);
        _boxStyle.normal.background = tex;

        _titleStyle = new GUIStyle(GUI.skin.label)
        {
            alignment = TextAnchor.MiddleCenter,
            fontSize = 20,
            fontStyle = FontStyle.Bold
        };
        _titleStyle.normal.textColor = new Color(0.95f, 0.78f, 0.30f, 1f);

        _subStyle = new GUIStyle(GUI.skin.label)
        {
            alignment = TextAnchor.MiddleCenter,
            fontSize = 13
        };
        _subStyle.normal.textColor = new Color(0.86f, 0.90f, 0.94f, 1f);
    }

    private void OnDestroy()
    {
        if (Active == this)
        {
            Active = null;
        }

        if (_isPaused || Time.timeScale == 0f)
        {
            Time.timeScale = 1f;
            AudioListener.pause = false;
            _isPaused = false;
            _pausedByMenu = false;
        }
        _extractArm.Reset();
    }
}
