#!/usr/bin/env node
/**
 * Deterministic validator for SPT 5.0 client (IL2CPP/BepInXDX/.NET 10) and server mods.
 * Exit codes: 0 = pass, 1 = validation error(s), 2 = usage error.
 */
import fs from 'node:fs';
import path from 'node:path';

function parseArgs(argv) {
  const opts = { targetPath: null, json: false };
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === '--path' && argv[i + 1]) {
      opts.targetPath = argv[++i];
    } else if (arg === '--json') {
      opts.json = true;
    } else if (arg === '-h' || arg === '--help') {
      console.log('Usage: check-spt-mod.mjs --path <mod-dir> [--json]');
      process.exit(0);
    } else {
      console.error(`Unknown argument: ${arg}`);
      process.exit(2);
    }
  }
  if (!opts.targetPath) {
    console.error('Missing required --path <mod-dir>');
    process.exit(2);
  }
  return opts;
}

function walkFiles(dir, out = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (['bin', 'obj', '.git', 'node_modules'].includes(entry.name)) continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walkFiles(full, out);
    else out.push(full);
  }
  return out;
}

export function validateModDir(targetDir) {
  const findings = [];
  const add = (severity, code, file, message) => {
    findings.push({ severity, code, file: path.relative(targetDir, file) || '.', message });
  };

  if (!fs.existsSync(targetDir) || !fs.statSync(targetDir).isDirectory()) {
    add('error', 'SPT_PATH', targetDir, 'Target directory does not exist');
    return findings;
  }

  const files = walkFiles(targetDir);
  const isTestPath = (f) => /(^|[/\\])([^/\\]*tests?[^/\\]*)([/\\]|$)/i.test(path.relative(targetDir, f));
  const csprojFiles = files.filter((f) => f.endsWith('.csproj') && !isTestPath(f));
  const csFiles = files.filter((f) => f.endsWith('.cs') && !isTestPath(f));
  const nugetConfigs = files.filter((f) => path.basename(f).toLowerCase() === 'nuget.config');

  if (csprojFiles.length === 0) {
    add('error', 'SPT_NO_CSPROJ', targetDir, 'No non-test .csproj file found');
    return findings;
  }

  let isClientMod = false;
  let isServerMod = false;

  for (const csproj of csprojFiles) {
    const content = fs.readFileSync(csproj, 'utf8');
    if (!/<TargetFramework>\s*net10\.0\s*<\/TargetFramework>/i.test(content)) {
      add('error', 'SPT_TFM', csproj, 'Project must target net10.0 for SPT 5.0');
    }

    if (/BepInEx\.Unity\.IL2CPP|EscapeFromTushonka\.GameLibs|SPTushonka\.Modules/i.test(content)) {
      isClientMod = true;
      if (!/<AllowUnsafeBlocks>\s*true\s*<\/AllowUnsafeBlocks>/i.test(content)) {
        add('warning', 'SPT_UNSAFE', csproj, 'Client mod should set <AllowUnsafeBlocks>true</AllowUnsafeBlocks>');
      }
      const pkgLines = content.match(/<PackageReference[^>]+>/gi) || [];
      for (const line of pkgLines) {
        if (/Include="(BepInEx\.Unity\.IL2CPP|EscapeFromTushonka\.GameLibs|SPTushonka\.Modules)"/i.test(line)) {
          if (!/PrivateAssets="all"/i.test(line)) {
            add('error', 'SPT_PRIVATE_ASSETS', csproj, `Package reference must set PrivateAssets="all": ${line}`);
          }
        }
      }
    }

    if (/SPTushonka\.Server\.Core/i.test(content)) {
      isServerMod = true;
    }

    if (/BepInEx\.Core"[^>]*Version="5\./i.test(content)) {
      add('error', 'SPT_LEGACY_BEPINEX5', csproj, 'Legacy BepInEx 5 reference found; SPT 5.0 requires BepInEx.Unity.IL2CPP 6.0.0-be.*');
    }
  }

  if (isClientMod) {
    if (nugetConfigs.length === 0) {
      add('error', 'SPT_NO_NUGET_CONFIG', targetDir, 'Client mod requires nuget.config with SP-Tushonka packageSourceMapping');
    } else {
      const cfg = fs.readFileSync(nugetConfigs[0], 'utf8');
      if (!cfg.includes('https://nuget.sp-tushonka.com/v3/index.json')) {
        add('error', 'SPT_NUGET_FEED', nugetConfigs[0], 'nuget.config must include https://nuget.sp-tushonka.com/v3/index.json');
      }
      if (!cfg.includes('packageSourceMapping')) {
        add('error', 'SPT_NUGET_MAPPING', nugetConfigs[0], 'nuget.config must define <packageSourceMapping> to avoid BepInEx/Il2CppInterop collisions');
      }
    }
  }

  for (const cs of csFiles) {
    const src = fs.readFileSync(cs, 'utf8');

    if (/\bBaseUnityPlugin\b/.test(src)) {
      add('error', 'SPT0304', cs, 'Legacy BaseUnityPlugin found; SPT 5.0 client plugins must inherit BasePlugin');
    }
    if (/"com\.SPT\.(core|custom|singleplayer|debugging)"/.test(src)) {
      add('error', 'SPT_LEGACY_GUID', cs, 'Legacy com.SPT.* dependency found; use com.sptushonka.* on SPT 5.0');
    }
    if (/\[HarmonyPatch\b|\bHarmony\.PatchAll\b|\.PatchAll\s*\(/.test(src)) {
      add('error', 'SPT0014', cs, 'Direct Harmony patching found; SPT 5.0 disables mods not using ModulePatch');
    }
    if (/\[PatchTranspiler\]|\[PatchILManipulator\]/.test(src)) {
      add('error', 'SPT0005', cs, 'Transpiler/ILManipulator is unsupported on IL2CPP');
    }
    if (/\bChainloader\.PluginInfos\b/.test(src)) {
      add('error', 'SPT_CHAINLOADER', cs, 'Use IL2CPPChainloader.Instance.Plugins instead of Chainloader.PluginInfos');
    }

    // Check every MonoBehaviour subclass for a public IntPtr constructor
    const mbMatches = [...src.matchAll(/class\s+([A-Za-z_][A-Za-z0-9_]*)\s*:\s*[^{]*\bMonoBehaviour\b/g)];
    for (const m of mbMatches) {
      const className = m[1];
      const ctorRe = new RegExp(`public\\s+${className}\\s*\\(\\s*(?:System\\.)?IntPtr\\s+[A-Za-z_][A-Za-z0-9_]*\\s*\\)\\s*:\\s*base\\s*\\(`);
      if (!ctorRe.test(src)) {
        add('error', 'SPT0301', cs, `MonoBehaviour subclass '${className}' is missing 'public ${className}(IntPtr ptr) : base(ptr)'`);
      }
    }

    if (isServerMod && /SptVersion\s*.*new\(\s*"~4\./.test(src)) {
      add('error', 'SPT_SERVER_VER', cs, 'Server mod SptVersion targets 4.x; update to new("~5.0.0")');
    }
  }

  return findings;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const opts = parseArgs(process.argv.slice(2));
  const findings = validateModDir(path.resolve(opts.targetPath));
  const errors = findings.filter((f) => f.severity === 'error');

  if (opts.json) {
    console.log(JSON.stringify({ ok: errors.length === 0, findings }, null, 2));
  } else if (findings.length === 0) {
    console.log('OK: SPT 5.0 mod checks passed (0 errors, 0 warnings)');
  } else {
    for (const f of findings) {
      console.log(`[${f.severity.toUpperCase()}] ${f.code} ${f.file}: ${f.message}`);
    }
  }
  process.exit(errors.length === 0 ? 0 : 1);
}
