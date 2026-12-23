import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { validateModDir } from './check-spt-mod.mjs';

function makeTempProject(files) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'spt-mod-test-'));
  for (const [rel, content] of Object.entries(files)) {
    const full = path.join(dir, rel);
    fs.mkdirSync(path.dirname(full), { recursive: true });
    fs.writeFileSync(full, content, 'utf8');
  }
  return dir;
}

describe('check-spt-mod', () => {
  it('passes a valid SPT 5.0 client mod', () => {
    const dir = makeTempProject({
      'nuget.config': `
        <configuration>
          <packageSources>
            <add key="SP-Tushonka" value="https://nuget.sp-tushonka.com/v3/index.json" />
          </packageSources>
          <packageSourceMapping></packageSourceMapping>
        </configuration>`,
      'GoodMod.csproj': `
        <Project Sdk="Microsoft.NET.Sdk">
          <PropertyGroup>
            <TargetFramework>net10.0</TargetFramework>
            <AllowUnsafeBlocks>true</AllowUnsafeBlocks>
          </PropertyGroup>
          <ItemGroup>
            <PackageReference Include="BepInEx.Unity.IL2CPP" Version="6.0.0-be.*" IncludeAssets="compile" PrivateAssets="all" />
            <PackageReference Include="EscapeFromTushonka.GameLibs" Version="1.3.5.1-*" PrivateAssets="all" />
            <PackageReference Include="SPTushonka.Modules" Version="5.0.0-pre.*" IncludeAssets="compile" PrivateAssets="all" />
          </ItemGroup>
        </Project>`,
      'Plugin.cs': `
        using System;
        using BepInEx;
        using BepInEx.Unity.IL2CPP;
        using UnityEngine;

        [BepInPlugin("com.test.good", "Good", "1.0.0")]
        [BepInDependency("com.sptushonka.core")]
        public class Plugin : BasePlugin
        {
            public override void Load() { }
        }

        public class Tracker : MonoBehaviour
        {
            public Tracker(IntPtr ptr) : base(ptr) { }
        }`,
    });
    const findings = validateModDir(dir);
    assert.equal(findings.length, 0, JSON.stringify(findings));
  });

  it('flags legacy 4.1 client mistakes and missing IntPtr ctor', () => {
    const dir = makeTempProject({
      'BadMod.csproj': `
        <Project Sdk="Microsoft.NET.Sdk">
          <PropertyGroup><TargetFramework>netstandard2.1</TargetFramework></PropertyGroup>
          <ItemGroup>
            <PackageReference Include="BepInEx.Core" Version="5.4.21" />
            <PackageReference Include="EscapeFromTushonka.GameLibs" Version="1.3.5.1-*" />
          </ItemGroup>
        </Project>`,
      'Plugin.cs': `
        [BepInDependency("com.SPT.core")]
        public class Plugin : BaseUnityPlugin { }
        [HarmonyPatch(typeof(object))]
        public class BadPatch { [PatchTranspiler] public static void T() {} }
        public class BrokenComp : MonoBehaviour { void Update() {} }`,
    });
    const codes = new Set(validateModDir(dir).map((f) => f.code));
    assert.ok(codes.has('SPT_TFM'));
    assert.ok(codes.has('SPT_PRIVATE_ASSETS'));
    assert.ok(codes.has('SPT_LEGACY_BEPINEX5'));
    assert.ok(codes.has('SPT_NO_NUGET_CONFIG'));
    assert.ok(codes.has('SPT0304'));
    assert.ok(codes.has('SPT_LEGACY_GUID'));
    assert.ok(codes.has('SPT0014'));
    assert.ok(codes.has('SPT0005'));
    assert.ok(codes.has('SPT0301'));
  });

  it('flags server mod still targeting ~4.1.0', () => {
    const dir = makeTempProject({
      'Srv.csproj': `
        <Project Sdk="Microsoft.NET.Sdk.Web">
          <PropertyGroup><TargetFramework>net10.0</TargetFramework></PropertyGroup>
          <ItemGroup><PackageReference Include="SPTushonka.Server.Core" Version="5.0.0-pre.*" /></ItemGroup>
        </Project>`,
      'Meta.cs': `public record M { public Range SptVersion { get; init; } = new("~4.1.0"); }`,
    });
    const codes = new Set(validateModDir(dir).map((f) => f.code));
    assert.ok(codes.has('SPT_SERVER_VER'));
  });
});
