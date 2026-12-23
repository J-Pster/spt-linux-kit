using System.Reflection;
using EFT;
using HarmonyLib;
using SPTushonka.Reflection.Patching;

namespace ShiftBreak;

public class RaidStartPatch : ModulePatch
{
    protected override MethodBase GetTargetMethod()
    {
        return AccessTools.Method(typeof(GameWorld), nameof(GameWorld.OnGameStarted));
    }

    [PatchPostfix]
    public static void Postfix(GameWorld __instance)
    {
        if (__instance == null || string.IsNullOrEmpty(__instance.LocationId))
        {
            return;
        }

        if (__instance.gameObject.GetComponent<RaidController>() == null)
        {
            var controller = __instance.gameObject.AddComponent<RaidController>();
            controller.Init(__instance);
        }
    }
}
