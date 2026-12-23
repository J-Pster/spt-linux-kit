using System;
using BepInEx.Unity.IL2CPP;

namespace ShiftBreak;

internal static class FikaGuard
{
    private const string FikaCoreGuid = "com.fika.core";

    /// <summary>
    /// Returns true when safe to pause/extract:
    /// - Fika is not installed, OR
    /// - FikaBackendUtils.IsSinglePlayer == true, OR
    /// - Active Fika network manager has &lt;= 1 human player (solo host raid).
    /// Blocks only when multiple human players share the raid.
    /// </summary>
    public static bool IsSoloSession()
    {
        if (!IL2CPPChainloader.Instance.Plugins.TryGetValue(FikaCoreGuid, out var pluginInfo))
        {
            return true;
        }

        try
        {
            var fikaAsm = pluginInfo?.Instance?.GetType().Assembly;
            if (fikaAsm == null)
            {
                return true;
            }

            var utilsType = fikaAsm.GetType("Fika.Core.Main.Utils.FikaBackendUtils");
            var isSpProp = utilsType?.GetProperty("IsSinglePlayer");
            if (isSpProp?.GetValue(null) is bool isSinglePlayer && isSinglePlayer)
            {
                return true;
            }

            var globalsType = fikaAsm.GetType("Fika.Core.Main.Utils.FikaGlobals");
            var netMgrProp = globalsType?.GetProperty("NetworkManager");
            var netMgr = netMgrProp?.GetValue(null);
            if (netMgr == null)
            {
                return true;
            }

            var playerAmountProp = netMgr.GetType().GetProperty("PlayerAmount");
            if (playerAmountProp?.GetValue(netMgr) is int playerAmount)
            {
                return playerAmount <= 1;
            }
        }
        catch (Exception ex)
        {
            Plugin.LogSource?.LogWarning($"Fika session check failed: {ex.Message}");
        }

        return false;
    }
}
