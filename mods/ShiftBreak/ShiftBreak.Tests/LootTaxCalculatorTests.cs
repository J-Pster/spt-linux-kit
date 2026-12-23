using System.Collections.Generic;
using System.Linq;
using ShiftBreak.Core;
using Xunit;

namespace ShiftBreak.Tests;

public class LootTaxCalculatorTests
{
    [Fact]
    public void NeverTouchesEquippedGearSecureContainerQuestItemsOrNonEmptyContainers()
    {
        var items = new List<LootCandidate>
        {
            new("weapon-1", LootContainerKind.EquippedGear, true, false, false),
            new("gpu-secure", LootContainerKind.SecuredContainer, true, false, false),
            new("quest-watch", LootContainerKind.Pockets, true, true, false),
            new("rig-nested", LootContainerKind.Backpack, true, false, true),
            new("non-fir-ammo", LootContainerKind.TacticalVest, false, false, false),
            new("fir-bolts", LootContainerKind.Backpack, true, false, false),
        };

        var taxed = LootTaxCalculator.SelectTaxedItemIds(items, forfeitPercent: 100, seed: 42);

        Assert.Single(taxed);
        Assert.Equal("fir-bolts", taxed[0]);
    }

    [Fact]
    public void AppliesCeilingPercentageDeterministically()
    {
        var items = Enumerable.Range(1, 5)
            .Select(i => new LootCandidate($"item-{i}", LootContainerKind.Backpack, true, false, false))
            .ToList();

        // 40% of 5 = 2 items
        var first = LootTaxCalculator.SelectTaxedItemIds(items, forfeitPercent: 40, seed: 123);
        var second = LootTaxCalculator.SelectTaxedItemIds(items, forfeitPercent: 40, seed: 123);

        Assert.Equal(2, first.Count);
        Assert.Equal(first, second);
    }

    [Fact]
    public void ZeroPercentForfeitsNothing()
    {
        var items = new List<LootCandidate>
        {
            new("fir-1", LootContainerKind.Backpack, true, false, false),
            new("fir-2", LootContainerKind.Pockets, true, false, false),
        };

        var taxed = LootTaxCalculator.SelectTaxedItemIds(items, forfeitPercent: 0, seed: 7);

        Assert.Empty(taxed);
    }

    [Fact]
    public void ClampsOutOfRangePercentages()
    {
        var items = new List<LootCandidate>
        {
            new("fir-1", LootContainerKind.Backpack, true, false, false),
            new("fir-2", LootContainerKind.TacticalVest, true, false, false),
        };

        Assert.Empty(LootTaxCalculator.SelectTaxedItemIds(items, forfeitPercent: -50, seed: 1));
        Assert.Equal(2, LootTaxCalculator.SelectTaxedItemIds(items, forfeitPercent: 250, seed: 1).Count);
    }
}

public class DoubleTapArmStateTests
{
    [Fact]
    public void RequiresSecondPressWithinWindowToConfirm()
    {
        var arm = new DoubleTapArmState();

        Assert.False(arm.IsArmed(10.0));
        Assert.Equal(0.0, arm.RemainingSeconds(10.0));
        Assert.Equal(DoubleTapResult.Armed, arm.Press(10.0, 3.0));
        Assert.True(arm.IsArmed(12.5));
        Assert.Equal(0.5, arm.RemainingSeconds(12.5), precision: 3);
        Assert.Equal(DoubleTapResult.Confirmed, arm.Press(12.5, 3.0));
        Assert.False(arm.IsArmed(12.6));
        Assert.Equal(0.0, arm.RemainingSeconds(12.6));
    }

    [Fact]
    public void ExpiredWindowRearmsInsteadOfConfirming()
    {
        var arm = new DoubleTapArmState();

        Assert.Equal(DoubleTapResult.Armed, arm.Press(10.0, 3.0));
        Assert.False(arm.IsArmed(13.1));
        Assert.Equal(DoubleTapResult.Armed, arm.Press(13.1, 3.0));
        Assert.Equal(DoubleTapResult.Confirmed, arm.Press(15.0, 3.0));
    }
}
