using System;
using BepInEx.Unity.IL2CPP;

namespace ShiftBreak;

internal static class FikaGuard
{
    private const string FikaCoreGuid = "com.fika.core";

    /// <summary>
    /// Returns true only when running solo (either Fika is not installed, or Fika reports
    /// FikaBackendUtils.IsSinglePlayer == true). Fails closed if Fika is loaded and state
    /// cannot be confirmed.
    /// </summary>
    public static bool IsSoloSession()
    {
        if (!IL2CPPChainloader.Instance.Plugins.ContainsKey(FikaCoreGuid))
        {
            return true;
        }

        try
        {
            var utilsType = Type.GetType("Fika.Core.Main.Utils.FikaBackendUtils, Fika.Core");
            var prop = utilsType?.GetProperty("IsSinglePlayer");
            if (prop?.GetValue(null) is bool isSinglePlayer)
            {
                return isSinglePlayer;
            }
        }
        catch (Exception ex)
        {
            Plugin.LogSource?.LogWarning($"Fika session check failed: {ex.Message}");
        }

        return false;
    }
}
