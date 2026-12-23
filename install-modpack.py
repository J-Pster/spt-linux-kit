#!/usr/bin/env python3
"""
Install the curated SPT 5.0.0 Vanilla+ PvE modpack from official sources
(sp-mod.com API and Project Fika GitHub releases).
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HEADERS = {"User-Agent": "spt-linux-kit/1.0"}


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def download_file(url: str, out_base: Path) -> Path:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read()
    if data[:2] == b"7z":
        out_path = out_base.with_suffix(".7z")
    elif data[:4] == b"Rar!":
        out_path = out_base.with_suffix(".rar")
    else:
        out_path = out_base.with_suffix(".zip")
    out_path.write_bytes(data)
    return out_path


def merge_tree(src: Path, dst: Path) -> None:
    for root, _, fnames in os.walk(src):
        rel = os.path.relpath(root, src)
        target_dir = dst if rel == "." else dst / rel
        target_dir.mkdir(parents=True, exist_ok=True)
        for fn in fnames:
            shutil.copy2(Path(root) / fn, target_dir / fn)


def extract_mod(archive: Path, spt_root: Path, label: str) -> list[str]:
    tmp = Path(tempfile.mkdtemp(prefix="spt-mod-"))
    try:
        res = subprocess.run(["7z", "x", "-y", str(archive), f"-o{tmp}"], capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"7z failed for {label}: {res.stderr[:200]}")

        cur = tmp
        while True:
            entries = [e for e in os.listdir(cur) if e != "__MACOSX"]
            if (
                len(entries) == 1
                and (cur / entries[0]).is_dir()
                and entries[0] not in ("BepInEx", "SPT_Runtime", "user", "plugins", "patchers")
            ):
                cur = cur / entries[0]
            else:
                break

        entries = os.listdir(cur)
        placed: list[str] = []
        if "BepInEx" in entries:
            merge_tree(cur / "BepInEx", spt_root / "BepInEx")
            placed.append("BepInEx")
        if "SPT_Runtime" in entries:
            merge_tree(cur / "SPT_Runtime", spt_root / "SPT_Runtime")
            placed.append("SPT_Runtime")
        if "user" in entries and "SPT_Runtime" not in entries:
            merge_tree(cur / "user", spt_root / "SPT_Runtime" / "user")
            placed.append("SPT_Runtime/user")
        if "plugins" in entries and "BepInEx" not in entries:
            merge_tree(cur / "plugins", spt_root / "BepInEx" / "plugins")
            placed.append("BepInEx/plugins")
        if not placed:
            raise RuntimeError(f"Unrecognized mod layout for {label}: {entries}")
        return placed
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Install the SPT 5.0.0 Vanilla+ modpack.")
    parser.add_argument("--spt-dir", required=True, help="Path to your SPT 5.0.0 installation folder")
    parser.add_argument("--manifest", default=str(Path(__file__).parent / "modpack.json"))
    parser.add_argument("--cache-dir", default=str(Path.home() / ".cache" / "spt-linux-kit"))
    parser.add_argument("--skip-fika", action="store_true", help="Skip Project Fika co-op mod")
    args = parser.parse_args()

    if not shutil.which("7z"):
        sys.exit("7z is required. Install p7zip-full / 7zip first.")

    spt_root = Path(args.spt_dir).expanduser().resolve()
    if not (spt_root / "SPT_Runtime").exists():
        sys.exit(f"SPT_Runtime not found inside {spt_root}. Point --spt-dir to your SPT 5.0.0 folder.")

    cache_dir = Path(args.cache_dir).expanduser().resolve()
    cache_dir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(Path(args.manifest).read_text())
    spt_ver = manifest["spt_version"]

    jobs: list[tuple[str, str, Path]] = []

    if not args.skip_fika:
        for gh in manifest.get("github_releases", []):
            url = f"https://github.com/{gh['repo']}/releases/download/{gh['tag']}/{gh['asset']}"
            jobs.append((gh["name"], url, cache_dir / f"gh-{gh['asset']}"))

    print(f"Resolving {len(manifest['forge_mods'])} mods for SPT {spt_ver} from sp-mod.com...")
    for m in manifest["forge_mods"]:
        vdata = fetch_json(f"https://sp-mod.com/api/v0/mod/{m['id']}/versions?filter%5Bspt_version%5D={spt_ver}&per_page=3")
        versions = vdata.get("data", [])
        if not versions:
            print(f"[SKIP] {m['name']} (no {spt_ver} release found)")
            continue
        link = versions[0].get("link") or versions[0].get("download_url")
        jobs.append((f"{m['name']} v{versions[0].get('version')}", link, cache_dir / f"forge-{m['id']}"))

    print(f"Downloading {len(jobs)} archives...")
    def _dl(job):
        label, url, base = job
        return (label, download_file(url, base))

    with ThreadPoolExecutor(max_workers=6) as ex:
        downloaded = list(ex.map(_dl, jobs))

    for label, archive in downloaded:
        placed = extract_mod(archive, spt_root, label)
        print(f"[OK] {label:42s} -> {', '.join(placed)}")

    print(f"\nDone. Installed {len(downloaded)} packages into {spt_root}.")


if __name__ == "__main__":
    main()
