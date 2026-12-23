# Server Modding on .NET 10 (SPT 5.0)

## Table of Contents
- [1. Metadata and Target Version](#1-metadata-and-target-version)
- [2. Breaking Changes from SPT 4.1](#2-breaking-changes-from-spt-41)
- [3. Quests, Items, and Bots](#3-quests-items-and-bots)
- [4. Routes and Services](#4-routes-and-services)

## 1. Metadata and Target Version

SPT 5.0 refuses to load any server mod if even one installed mod targets `4.1`. Update `SptVersion` in your `AbstractModMetadata` subclass:

```csharp
public record ModMetadata : AbstractModMetadata
{
    public override string ModGuid { get; init; } = "com.author.mymod";
    public override string Name { get; init; } = "My Mod";
    public override string Author { get; init; } = "Author";
    public override SemanticVersioning.Version Version { get; init; } = new("1.0.0");
    public override SemanticVersioning.Range SptVersion { get; init; } = new("~5.0.0");
    public override string License { get; init; } = "MIT";
}
```

Namespaces remain `SPTarkov.Server.Core.*` and `SPTarkov.DI.*`.

## 2. Breaking Changes from SPT 4.1

- **237 properties are no longer nullable:** `TemplateItemProperties` (`Weight`, `Width`, `Height`, `StackMaxSize`, `QuestItem`, `CanSellOnRagfair`, +33 more), `Slot`, `TraderLoyaltyLevel`, `HideoutProduction`, `LocationBase`, `SpawnpointTemplate`. Remove `.Value`, `.HasValue`, `??`, and `.GetValueOrDefault()`.
- **Item locations:** `Item.Location` is now `ItemLocationOrIndex`:
  ```csharp
  item.Location = new ItemLocationOrIndex(new ItemLocation { X = 1, Y = 2, R = ItemRotation.Horizontal });
  if (item.Location?.Value is ItemLocation loc) { }
  ```
- **Type changes:** `QuestStatus.StartTime` / `AvailableAfter`, `TraderInfo.SalesSum` / `NextResupply` changed `double` -> `long`; `TaskConditionCounter.Value`, `Production.ProductionTime` changed `double` -> `int`; `Quest.Status` is `QuestStatusEnum`; `IChatMessageHandler.Process` returns `ValueTask` (`ValueTask.CompletedTask`).

## 3. Quests, Items, and Bots

- **Item categories:** 777 items moved to finer parents (e.g., `HEADWEAR` -> `HELMET`/`HAT`). Never compare `item.Parent == BaseClasses.X`; always use `itemHelper.IsOfBaseclass(item.Id, BaseClasses.HEADWEAR)`. Check `BaseClasses.QUEST_ITEM` and `BaseClasses.DOGTAGS` explicitly.
- **Renamed `ItemTpl` / shifted `QuestTpl`:** 550 `ItemTpl` names changed prefix (`FACECOVER_` -> `MASK_`, `HEADWEAR_` -> `HELMET_`/`HAT_`, `VEST_` -> `CHESTRIG_`/`PLATECARRIER_`, `KNIFE_` -> `ONEHANDED*MELEE_`). 81 quests were removed; always use `templateTable.Quests.TryGetValue(...)`.
- **Quest localization:** SPT quests carry their own `quest.Localization["en"][$"{quest.Id} description"]` which overrides global locales.
- **Custom quests JSON:** Must include `"status": 0`, `"progressSource": "eft"`, `"rankingModes": []`, `"gameModes": []`, `"arenaLocations": []`, and all message texts.
- **Bots:** `usec` and `bear` are removed; use `Roles.PmcUsec` and `Roles.PmcBear` from `SPTarkov.Server.Core.Constants`.
- **Maps:** New locations include `icebreaker`, `laboratory_dark`, `laboratory_event`, `factory_event`, `sandbox_start`, `lighthouse2`. Use `TryGetValue` with a sensible fallback for per-map configs.

## 4. Routes and Services

- `QuestHelper` split into `QuestAvailabilityHelper`, `QuestMessageHelper`, and `SellToTraderQuestHelper`.
- `/client/quest/list` and `/client/items/prices/` are streamed; do not attempt to read/edit them as plain strings.
- Removed configs: `RagfairConfig.TieredFlea`, `PmcConfig.CustomPmcWaves`, `LocationConfig.ScavRaidTimeSettings`, `InRaidConfig.PlayerScavHostileChancePercent`.
