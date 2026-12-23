# NuGet Feed, Project Files, and Deployment (SPT 5.0)

## Table of Contents
- [1. SP-Tushonka NuGet Config](#1-sp-tushonka-nuget-config)
- [2. Client Mod .csproj](#2-client-mod-csproj)
- [3. Server Mod .csproj](#3-server-mod-csproj)
- [4. Local Install Fallback](#4-local-install-fallback)
- [5. Deploy Paths and Logs](#5-deploy-paths-and-logs)

## 1. SP-Tushonka NuGet Config

Place `nuget.config` next to your `.sln` / `.csproj`. Keep `<packageSourceMapping>` so NuGet never pulls mismatched `BepInEx.*` or `Il2CppInterop.*` packages from nuget.org:

```xml
<?xml version="1.0" encoding="utf-8"?>
<configuration>
  <packageSources>
    <add key="NuGet" value="https://api.nuget.org/v3/index.json" />
    <add key="SP-Tushonka" value="https://nuget.sp-tushonka.com/v3/index.json" />
  </packageSources>
  <packageSourceMapping>
    <packageSource key="SP-Tushonka">
      <package pattern="BepInEx.*" />
      <package pattern="Il2CppInterop.*" />
      <package pattern="UnityEngine.Modules" />
      <package pattern="UnityEngine.Modules.IL2CPP" />
      <package pattern="EscapeFromTushonka.*" />
      <package pattern="SPTushonka.*" />
    </packageSource>
    <packageSource key="NuGet">
      <package pattern="*" />
    </packageSource>
  </packageSourceMapping>
</configuration>
```

## 2. Client Mod `.csproj`

Targets `.NET 10` (`net10.0`). `EscapeFromTushonka.GameLibs` automatically pulls in `UnityEngine.Modules.IL2CPP` (Unity `6000.5.7f1`), `Il2CppInterop.*`, and Roslyn analyzers `SPTushonka.Analyzers.IL2CPP`:

```xml
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
    <LangVersion>latest</LangVersion>
    <AllowUnsafeBlocks>true</AllowUnsafeBlocks>
  </PropertyGroup>

  <ItemGroup>
    <PackageReference Include="BepInEx.Unity.IL2CPP" Version="6.0.0-be.*" IncludeAssets="compile" PrivateAssets="all" />
    <PackageReference Include="EscapeFromTushonka.GameLibs" Version="1.3.5.1-*" PrivateAssets="all" />
    <PackageReference Include="SPTushonka.Modules" Version="5.0.0-pre.*" IncludeAssets="compile" PrivateAssets="all" />
  </ItemGroup>
</Project>
```

- Keep `IncludeAssets="compile" PrivateAssets="all"` so none of BepInEx, interop, or SPT assemblies leak into your build output.
- Do not reference the game's old `Newtonsoft.Json`; use `System.Text.Json` from `.NET 10`.

## 3. Server Mod `.csproj`

Server packages live on nuget.org (and on the SP-Tushonka feed). Namespaces still start with `SPTarkov.*`:

```xml
<Project Sdk="Microsoft.NET.Sdk.Web">
  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
    <OutputType>Library</OutputType>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
  </PropertyGroup>

  <ItemGroup>
    <PackageReference Include="SPTushonka.Common" Version="5.0.0-pre.*" />
    <PackageReference Include="SPTushonka.DI" Version="5.0.0-pre.*" />
    <PackageReference Include="SPTushonka.Server.Core" Version="5.0.0-pre.*" />
  </ItemGroup>
</Project>
```

Add `SPTushonka.Reflection` only when patching server methods (`AbstractPatch`) and `SPTushonka.Server.Web` only for server web UI pages.

## 4. Local Install Fallback

When testing against a bleeding-edge build not yet on NuGet, reference `[GameDir]/BepInEx/core/*.dll`, `[GameDir]/BepInEx/interop/*.dll` (excluding `__Generated.dll`), and `[GameDir]/BepInEx/plugins/sptushonka/SPTushonka.*.dll` with `Private="false"`, plus `<PackageReference Include="SPTushonka.Analyzers.IL2CPP" Version="1.3.5.1-*" PrivateAssets="all" />`. Never commit game DLLs.

## 5. Deploy Paths and Logs

| Artifact | Install Path |
|---|---|
| Client plugin | `<SPT>/BepInEx/plugins/<ModName>/<ModName>.dll` (+ `.pdb`) |
| Server mod | `<SPT>/SPT_Runtime/user/mods/<mod-name>/<ModName>.dll` (+ `.pdb`) |
| Plugin config | `<SPT>/BepInEx/config/<plugin-guid>.cfg` (auto-created by `Config.Bind`) |
| BepInEx + Unity log | `<SPT>/BepInEx/LogOutput.log` |
| Early preloader log | `<SPT>/tushonka.log` (read if game exits before `LogOutput.log`) |
| Native crash log | `<SPT>/tushonka.fault.<pid>.log` |
