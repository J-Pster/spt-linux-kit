using System;
using System.Collections.Generic;
using System.Linq;

namespace ShiftBreak.Core;

public enum LootContainerKind
{
    Backpack,
    TacticalVest,
    Pockets,
    SecuredContainer,
    EquippedGear
}

public sealed record LootCandidate(
    string ItemId,
    LootContainerKind Container,
    bool SpawnedInSession,
    bool IsQuestItem,
    bool HasChildren);

public static class LootTaxCalculator
{
    /// <summary>
    /// Selects a deterministic subset of Found-in-Raid leaf items from backpack, rig, or pockets
    /// to forfeit as an emergency extraction tax. Never touches equipped gear, secure containers,
    /// quest items, or non-empty parent containers.
    /// </summary>
    public static IReadOnlyList<string> SelectTaxedItemIds(
        IReadOnlyList<LootCandidate> candidates,
        int forfeitPercent,
        int seed)
    {
        if (candidates == null || candidates.Count == 0)
        {
            return Array.Empty<string>();
        }

        int clampedPercent = Math.Clamp(forfeitPercent, 0, 100);
        if (clampedPercent == 0)
        {
            return Array.Empty<string>();
        }

        var eligible = candidates
            .Where(IsTaxable)
            .OrderBy(c => c.ItemId, StringComparer.Ordinal)
            .ToList();

        if (eligible.Count == 0)
        {
            return Array.Empty<string>();
        }

        int targetCount = (int)Math.Ceiling(eligible.Count * (clampedPercent / 100.0));
        targetCount = Math.Clamp(targetCount, 1, eligible.Count);

        var rng = new Random(seed);
        for (int i = eligible.Count - 1; i > 0; i--)
        {
            int j = rng.Next(i + 1);
            (eligible[i], eligible[j]) = (eligible[j], eligible[i]);
        }

        return eligible.Take(targetCount).Select(c => c.ItemId).ToList();
    }

    public static bool IsTaxable(LootCandidate candidate)
    {
        if (!candidate.SpawnedInSession || candidate.IsQuestItem || candidate.HasChildren)
        {
            return false;
        }

        return candidate.Container is LootContainerKind.Backpack
            or LootContainerKind.TacticalVest
            or LootContainerKind.Pockets;
    }
}

public enum DoubleTapResult
{
    Armed,
    Confirmed
}

public sealed class DoubleTapArmState
{
    private double _armedUntil = double.NegativeInfinity;

    public bool IsArmed(double nowSeconds) => nowSeconds <= _armedUntil;

    public double RemainingSeconds(double nowSeconds)
    {
        double remaining = _armedUntil - nowSeconds;
        return remaining > 0 ? remaining : 0;
    }

    public DoubleTapResult Press(double nowSeconds, double windowSeconds)
    {
        double clampedWindow = Math.Clamp(windowSeconds, 0.5, 30.0);
        if (nowSeconds <= _armedUntil)
        {
            _armedUntil = double.NegativeInfinity;
            return DoubleTapResult.Confirmed;
        }

        _armedUntil = nowSeconds + clampedWindow;
        return DoubleTapResult.Armed;
    }

    public void Reset()
    {
        _armedUntil = double.NegativeInfinity;
    }
}
