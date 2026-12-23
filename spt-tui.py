#!/usr/bin/env python3
"""
Unified TUI Pre-Launcher for Single Player Tarkov (SPT 5.x) on Linux.
Starts SPT.Server.Linux, waits for port 6969, opens SPT.Launcher.Linux,
and gracefully shuts down the server when you finish playing.
"""

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import termios
import time
import tty
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

DEFAULT_BASE = Path(os.environ.get("SPT_BASE_DIR", "/mnt/storage/Games/Tarkov"))
SPT_DIR = Path(os.environ.get("SPT_DIR", DEFAULT_BASE / "SPT"))
RUNTIME_DIR = SPT_DIR / "SPT_Runtime"
SERVER_BIN = RUNTIME_DIR / "SPT.Server.Linux"
LAUNCHER_BIN = RUNTIME_DIR / "SPT.Launcher.Linux"
BSG_SCRIPT = Path(os.environ.get("BSG_LAUNCHER_SCRIPT", DEFAULT_BASE / "run-bsg-launcher.sh"))
MODPACK_SCRIPT = Path(os.environ.get("SPT_MODPACK_SCRIPT", DEFAULT_BASE / "install-modpack.py"))
SERVER_PORT = int(os.environ.get("SPT_PORT", "6969"))

console = Console()
server_proc: subprocess.Popen | None = None


def read_key() -> str:
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = sys.stdin.read(1)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
    return ch


def is_port_open(host: str = "127.0.0.1", port: int = SERVER_PORT) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def is_bsg_running() -> bool:
    r = subprocess.run(["pgrep", "-f", "[B]sgLauncher.exe"], capture_output=True)
    return r.returncode == 0


def list_installed_mods() -> tuple[list[str], list[str]]:
    server_mods_dir = RUNTIME_DIR / "user" / "mods"
    client_mods_dir = SPT_DIR / "BepInEx" / "plugins"
    server_mods = sorted(
        p.name for p in server_mods_dir.iterdir() if p.is_dir()
    ) if server_mods_dir.exists() else []
    client_mods = sorted(
        p.name for p in client_mods_dir.iterdir()
        if p.name != "sptushonka" and not p.name.endswith(".txt")
    ) if client_mods_dir.exists() else []
    return server_mods, client_mods


def stop_server_gracefully() -> None:
    global server_proc
    if server_proc is not None and server_proc.poll() is None:
        console.print("[yellow]Stopping SPT Server gracefully (saving profile)...[/yellow]")
        try:
            server_proc.send_signal(signal.SIGINT)
            server_proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server_proc.kill()
        server_proc = None
        console.print("[green]SPT Server stopped cleanly.[/green]")


def start_server() -> bool:
    global server_proc
    if is_bsg_running():
        console.print("[bold red]ERROR: BSG Launcher is running! Close it first to protect your live account.[/bold red]")
        return False
    if is_port_open():
        console.print(f"[green]SPT Server is already listening on port {SERVER_PORT}.[/green]")
        return True
    if not SERVER_BIN.exists():
        console.print(f"[bold red]Server binary not found: {SERVER_BIN}[/bold red]")
        return False

    log_path = RUNTIME_DIR / "user" / "logs" / "tui-server.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_file = open(log_path, "w")

    server_proc = subprocess.Popen(
        [str(SERVER_BIN)],
        cwd=str(RUNTIME_DIR),
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )

    with console.status("[cyan]Starting SPT.Server.Linux and loading mods...[/cyan]", spinner="dots"):
        deadline = time.time() + 60
        while time.time() < deadline:
            if server_proc.poll() is not None:
                console.print("[bold red]SPT Server exited unexpectedly! Check logs.[/bold red]")
                return False
            if is_port_open():
                console.print(f"[bold green]SPT Server ready on https://127.0.0.1:{SERVER_PORT}[/bold green]")
                return True
            time.sleep(0.4)

    console.print("[bold red]Timed out waiting for SPT Server on port 6969.[/bold red]")
    stop_server_gracefully()
    return False


def play_spt() -> None:
    console.clear()
    console.print(Panel.fit("[bold cyan]Launching SPT 5.0.0[/bold cyan]", border_style="cyan"))
    if not start_server():
        console.print("\nPress any key to return to menu...")
        read_key()
        return

    if not LAUNCHER_BIN.exists():
        console.print(f"[bold red]Launcher binary not found: {LAUNCHER_BIN}[/bold red]")
        stop_server_gracefully()
        read_key()
        return

    console.print("[cyan]Opening SPT Launcher... (keep this window open while playing)[/cyan]")
    console.print("[dim]When you close SPT Launcher after playing, the server will shut down automatically.[/dim]\n")
    try:
        subprocess.run([str(LAUNCHER_BIN)], cwd=str(RUNTIME_DIR))
    except KeyboardInterrupt:
        pass
    finally:
        stop_server_gracefully()
    console.print("\n[green]Session ended cleanly.[/green] Press any key to return to menu...")
    read_key()


def host_server_only() -> None:
    console.clear()
    if is_bsg_running():
        console.print("[bold red]BSG Launcher is running. Close it first.[/bold red]")
        read_key()
        return
    console.print(Panel.fit("[bold cyan]SPT Server (Fika Co-op Host Mode)[/bold cyan]\nPress Ctrl+C to stop server and return to menu.", border_style="cyan"))
    try:
        subprocess.run([str(SERVER_BIN)], cwd=str(RUNTIME_DIR))
    except KeyboardInterrupt:
        pass
    console.print("\nPress any key to return to menu...")
    read_key()


def show_mods() -> None:
    console.clear()
    server_mods, client_mods = list_installed_mods()

    t1 = Table(title=f"Server Mods ({len(server_mods)})", border_style="green")
    t1.add_column("#", style="dim", width=4)
    t1.add_column("Folder", style="bold")
    for i, m in enumerate(server_mods, 1):
        t1.add_row(str(i), m)

    t2 = Table(title=f"BepInEx Client Plugins ({len(client_mods)})", border_style="cyan")
    t2.add_column("#", style="dim", width=4)
    t2.add_column("Plugin", style="bold")
    for i, m in enumerate(client_mods, 1):
        t2.add_row(str(i), m)

    console.print(t1)
    console.print(t2)
    console.print("\nPress any key to return to menu...")
    read_key()


def view_latest_log() -> None:
    console.clear()
    logs_dir = RUNTIME_DIR / "user" / "logs" / "spt"
    logs = sorted(logs_dir.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True) if logs_dir.exists() else []
    if not logs:
        console.print("[yellow]No SPT server logs found yet.[/yellow]")
    else:
        latest = logs[0]
        lines = latest.read_text(errors="replace").splitlines()[-40:]
        console.print(Panel("\n".join(lines), title=f"Latest Log: {latest.name}", border_style="blue"))
    console.print("\nPress any key to return to menu...")
    read_key()


def open_bsg_launcher() -> None:
    console.clear()
    if is_port_open() or (server_proc is not None and server_proc.poll() is None):
        console.print("[bold red]SPT Server is running! Stop SPT first before opening BSG Launcher.[/bold red]")
        read_key()
        return
    if not BSG_SCRIPT.exists():
        console.print(f"[red]BSG Launcher script not found: {BSG_SCRIPT}[/red]")
        read_key()
        return
    console.print("[yellow]Opening BSG Launcher (close it completely before starting SPT again)...[/yellow]")
    try:
        subprocess.run([str(BSG_SCRIPT)])
    except KeyboardInterrupt:
        pass
    console.print("\nPress any key to return to menu...")
    read_key()


def render_menu() -> None:
    console.clear()
    server_mods, client_mods = list_installed_mods()
    srv_up = is_port_open()
    srv_status = "[bold green]RUNNING (:6969)[/bold green]" if srv_up else "[dim]STOPPED[/dim]"
    disk = shutil.disk_usage(SPT_DIR if SPT_DIR.exists() else Path("/"))
    free_gb = disk.free / (1024 ** 3)

    info = Table.grid(padding=(0, 2))
    info.add_column(style="bold cyan")
    info.add_column()
    info.add_row("SPT Path:", str(SPT_DIR))
    info.add_row("Server:", srv_status)
    info.add_row("Mods:", f"{len(server_mods)} server / {len(client_mods)} client plugins")
    info.add_row("Free Space:", f"{free_gb:.1f} GB")

    console.print(Panel(info, title="[bold white]SPT 5.0.0 — Linux Pre-Launcher[/bold white]", border_style="bright_blue"))

    menu = Table(show_header=False, box=None, padding=(0, 2))
    menu.add_column(style="bold yellow", width=12)
    menu.add_column()
    menu.add_row("[1 / Enter]", "Play SPT (auto-start server -> launch -> clean shutdown)")
    menu.add_row("[2]", "Host Server Only (Fika co-op host / live console)")
    menu.add_row("[3]", f"List Installed Mods ({len(server_mods)} server + {len(client_mods)} client)")
    menu.add_row("[4]", "View Latest Server Log")
    menu.add_row("[5]", "Open BSG Launcher (for live EFT updates only)")
    menu.add_row("[q]", "Quit")

    console.print(Panel(menu, title="Actions", border_style="dim"))
    console.print("[dim]Press a key (1-5, Enter, or q)...[/dim]")


def main() -> None:
    if "--check" in sys.argv:
        s, c = list_installed_mods()
        print(f"OK server_bin={SERVER_BIN.exists()} launcher_bin={LAUNCHER_BIN.exists()} mods={len(s)}+{len(c)}")
        return

    try:
        while True:
            render_menu()
            key = read_key().lower()
            if key in ("1", "\r", "\n"):
                play_spt()
            elif key == "2":
                host_server_only()
            elif key == "3":
                show_mods()
            elif key == "4":
                view_latest_log()
            elif key == "5":
                open_bsg_launcher()
            elif key in ("q", "\x03", "\x1b"):
                break
    finally:
        stop_server_gracefully()
        console.clear()


if __name__ == "__main__":
    main()
