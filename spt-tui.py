#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "textual>=1.0.0",
# ]
# ///
"""
SPT 5.0.0 Linux Control Panel (Textual TUI)
Unified pre-launcher for Single Player Tarkov on Linux:
starts SPT.Server.Linux, waits for port 6969, opens SPT.Launcher.Linux,
streams live server logs, manages mods/TCF, and shuts down cleanly.
"""
from __future__ import annotations

import asyncio
import datetime
import os
import shutil
import signal
import socket
import subprocess
import sys
from pathlib import Path

from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Grid, Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Footer, Header, Label, RichLog, Static

DEFAULT_BASE = Path(os.environ.get("SPT_BASE_DIR", "/mnt/storage/Games/Tarkov"))
SPT_DIR = Path(os.environ.get("SPT_DIR", DEFAULT_BASE / "SPT"))
RUNTIME_DIR = SPT_DIR / "SPT_Runtime"
SERVER_BIN = RUNTIME_DIR / "SPT.Server.Linux"
LAUNCHER_BIN = RUNTIME_DIR / "SPT.Launcher.Linux"
BSG_SCRIPT = Path(os.environ.get("BSG_LAUNCHER_SCRIPT", DEFAULT_BASE / "run-bsg-launcher.sh"))
TCF_SCRIPT = Path(os.environ.get("TCF_MOD_MANAGER_SCRIPT", DEFAULT_BASE / "run-tcf-mod-manager.sh"))
MODPACK_SCRIPT = Path(os.environ.get("SPT_MODPACK_SCRIPT", DEFAULT_BASE / "spt-linux-kit" / "install-modpack.py"))
SERVER_PORT = int(os.environ.get("SPT_PORT", "6969"))


def is_port_open(host: str = "127.0.0.1", port: int = SERVER_PORT) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.35):
            return True
    except OSError:
        return False


def is_bsg_running() -> bool:
    return subprocess.run(["pgrep", "-f", "[B]sgLauncher.exe"], capture_output=True).returncode == 0


def get_eft_process_state() -> tuple[list[int], bool]:
    """Return (pids, is_paused) for EscapeFromTarkov.exe."""
    res = subprocess.run(["pgrep", "-f", "[E]scapeFromTarkov.exe"], capture_output=True, text=True)
    if res.returncode != 0:
        return [], False
    pids = [int(p) for p in res.stdout.split() if p.isdigit()]
    paused = False
    for pid in pids:
        try:
            stat = Path(f"/proc/{pid}/stat").read_text()
            state_char = stat.rsplit(")", 1)[1].strip().split()[0]
            if state_char in ("T", "t"):
                paused = True
                break
        except OSError:
            pass
    return pids, paused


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


def collect_state() -> dict:
    srv_mods, cli_mods = list_installed_mods()
    server_up = is_port_open()
    bsg_up = is_bsg_running()
    eft_pids, eft_paused = get_eft_process_state()
    fika_installed = (RUNTIME_DIR / "user" / "mods" / "fika-server").exists()
    disk = shutil.disk_usage(SPT_DIR if SPT_DIR.exists() else Path("/"))
    return {
        "server_up": server_up,
        "bsg_up": bsg_up,
        "eft_running": bool(eft_pids),
        "eft_paused": eft_paused,
        "fika_installed": fika_installed,
        "server_mods": srv_mods,
        "client_mods": cli_mods,
        "free_gb": disk.free / (1024 ** 3),
        "updated_at": datetime.datetime.now().strftime("%H:%M:%S"),
    }


class ConfirmQuitModal(ModalScreen[str]):
    CSS = """
    ConfirmQuitModal { align: center middle; }
    #dialog {
        width: 56;
        height: auto;
        border: heavy $warning;
        background: $surface;
        padding: 1 2;
    }
    #title { text-style: bold; color: $warning; margin-bottom: 1; }
    #buttons { height: auto; margin-top: 1; align: right middle; }
    #buttons Button { margin-left: 1; }
    """

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label("SPT SERVER IS STILL RUNNING", id="title")
            yield Static(
                "SPT.Server.Linux is active on port 6969.\n"
                "Stop it gracefully (saves profile) before exiting?"
            )
            with Horizontal(id="buttons"):
                yield Button("Stop & Quit", variant="error", id="stop_quit", compact=True)
                yield Button("Quit Anyway", variant="warning", id="quit_only", compact=True)
                yield Button("Cancel", variant="default", id="cancel", compact=True)

    @on(Button.Pressed)
    def on_btn(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id or "cancel")


class ModsModal(ModalScreen[None]):
    CSS = """
    ModsModal { align: center middle; }
    #dialog {
        width: 96;
        height: 28;
        border: round $accent;
        background: $surface;
        padding: 1 2;
    }
    #title { text-style: bold; color: $accent; margin-bottom: 1; }
    #tables { height: 1fr; layout: horizontal; }
    #srv-table { width: 42%; height: 1fr; margin-right: 1; }
    #cli-table { width: 58%; height: 1fr; }
    #footer-row { height: auto; margin-top: 1; align: right middle; }
    """

    def compose(self) -> ComposeResult:
        srv_mods, cli_mods = list_installed_mods()
        with Vertical(id="dialog"):
            yield Label(
                f"Installed SPT 5.0.0 Mods  ({len(srv_mods)} Server / {len(cli_mods)} BepInEx Client Plugins)",
                id="title",
            )
            with Horizontal(id="tables"):
                t_srv = DataTable(id="srv-table", zebra_stripes=True)
                t_srv.add_columns("#", "Server Mod")
                for i, name in enumerate(srv_mods, 1):
                    t_srv.add_row(str(i), name)
                yield t_srv

                t_cli = DataTable(id="cli-table", zebra_stripes=True)
                t_cli.add_columns("#", "Client Plugin")
                for i, name in enumerate(cli_mods, 1):
                    t_cli.add_row(str(i), name)
                yield t_cli

            with Horizontal(id="footer-row"):
                yield Button("[Esc] Close", variant="primary", id="close", compact=True)

    def on_key(self, event) -> None:
        if event.key in ("escape", "q", "3"):
            event.stop()
            self.dismiss(None)

    @on(Button.Pressed, "#close")
    def on_close(self) -> None:
        self.dismiss(None)


class SptControlPanel(App):
    TITLE = "SPT 5.0.0 Control Panel"
    SUB_TITLE = "Linux Pre-Launcher • Fika 3.0.0 Ready"

    CSS = """
    Screen { layout: vertical; }

    #main {
        height: 1fr;
        layout: horizontal;
        padding: 0 1;
    }

    #left-pane {
        width: 34;
        min-width: 32;
        height: 1fr;
        border: round $primary;
        padding: 0 1;
        margin-right: 1;
    }

    #right-pane {
        width: 1fr;
        height: 1fr;
    }

    #srv-banner, #bsg-banner {
        width: 100%;
        text-align: center;
        text-style: bold;
        padding: 0 1;
        margin-bottom: 0;
    }
    #bsg-banner {
        margin-top: 1;
    }
    #srv-banner.on, #bsg-banner.safe {
        background: $success-darken-2;
        color: $text;
    }
    #srv-banner.off {
        background: $surface-lighten-1;
        color: $text-muted;
    }
    #bsg-banner.closed {
        background: $error;
        color: $text;
    }
    #bsg-banner.danger {
        background: $warning;
        color: $background;
    }

    .kv-row {
        height: 1;
        margin: 0;
    }

    #controls-box {
        height: auto;
        border: round $accent;
        padding: 0 1;
        margin-bottom: 0;
    }

    #controls-grid {
        grid-size: 3 2;
        grid-columns: 1fr 1fr 1fr;
        grid-gutter: 0 1;
        height: auto;
        width: 100%;
    }

    #controls-grid Button {
        width: 100%;
        min-width: 0;
    }

    #log-box {
        height: 1fr;
        border: round $surface-lighten-2;
        padding: 0 1;
    }

    #output-log {
        height: 1fr;
    }
    """

    BINDINGS = [
        Binding("1", "play_spt", "Play SPT", show=True),
        Binding("2", "toggle_server", "Server", show=True),
        Binding("3", "show_mods", "Mods", show=True),
        Binding("4", "open_tcf", "TCF Mgr", show=True),
        Binding("5", "show_latest_log", "Log", show=True),
        Binding("6", "open_bsg", "BSG", show=True),
        Binding("p", "toggle_pause_raid", "Pause Raid", show=True),
        Binding("r", "refresh_state", "Refresh", show=True),
        Binding("c", "clear_log", "Clear", show=True),
        Binding("q", "request_quit", "Quit", show=True),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._server_proc: asyncio.subprocess.Process | None = None
        self._state: dict = collect_state()

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal(id="main"):
            with Vertical(id="left-pane"):
                yield Static("SPT SERVER: STOPPED", id="srv-banner", classes="off")
                yield Static("", id="kv-port", classes="kv-row")
                yield Static("", id="kv-mods", classes="kv-row")
                yield Static("", id="kv-fika", classes="kv-row")
                yield Static("", id="kv-raid", classes="kv-row")
                yield Static("", id="kv-disk", classes="kv-row")
                yield Static("BSG LAUNCHER: CLOSED", id="bsg-banner", classes="closed")
                yield Static("", id="kv-path", classes="kv-row")
                yield Static("", id="kv-proton", classes="kv-row")
                yield Static("", id="kv-updated", classes="kv-row")
            with Vertical(id="right-pane"):
                with Vertical(id="controls-box"):
                    with Grid(id="controls-grid"):
                        yield Button("[1] Play SPT", id="btn-play", variant="success", compact=True)
                        yield Button("[2] Start Server", id="btn-server", variant="primary", compact=True)
                        yield Button("[3] Installed Mods", id="btn-mods", variant="default", compact=True)
                        yield Button("[4] TCF Mod Manager", id="btn-tcf", variant="default", compact=True)
                        yield Button("[5] Latest Server Log", id="btn-log", variant="default", compact=True)
                        yield Button("[6] BSG Launcher", id="btn-bsg", variant="warning", compact=True)
                with Vertical(id="log-box"):
                    yield RichLog(id="output-log", highlight=True, markup=True, wrap=True)
        yield Footer()

    def on_mount(self) -> None:
        self._apply_state(self._state)
        log = self.query_one("#output-log", RichLog)
        log.write("[bold cyan]SPT 5.0.0 Linux Control Panel ready.[/]")
        log.write(f"[dim]Install path: {SPT_DIR}[/]")
        log.write("[dim]Press [1] to auto-start SPT Server, open SPT Launcher, and shut down cleanly on exit.[/]")
        self.set_interval(3.0, self.action_refresh_state)

    def _log(self, msg: str) -> None:
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        self.query_one("#output-log", RichLog).write(f"[dim]{ts}[/] {msg}")

    def _apply_state(self, st: dict) -> None:
        self._state = st
        srv_banner = self.query_one("#srv-banner", Static)
        btn_srv = self.query_one("#btn-server", Button)
        if st["server_up"]:
            srv_banner.update(f"SPT SERVER: ONLINE (:{SERVER_PORT})")
            srv_banner.set_classes("on")
            btn_srv.label = "[2] Stop Server"
            btn_srv.variant = "error"
        else:
            srv_banner.update("SPT SERVER: STOPPED")
            srv_banner.set_classes("off")
            btn_srv.label = "[2] Start Server"
            btn_srv.variant = "primary"

        bsg_banner = self.query_one("#bsg-banner", Static)
        if st["bsg_up"]:
            bsg_banner.update("BSG LAUNCHER: RUNNING!")
            bsg_banner.set_classes("danger")
        else:
            bsg_banner.update("BSG LAUNCHER: CLOSED")
            bsg_banner.set_classes("closed")

        self.query_one("#kv-port", Static).update(f"[bold]Endpoint:[/] 127.0.0.1:{SERVER_PORT}")
        self.query_one("#kv-mods", Static).update(
            f"[bold]Mods:[/] {len(st['server_mods'])} srv / {len(st['client_mods'])} cli"
        )
        fika_txt = "[green]Fika 3.0.0[/]" if st["fika_installed"] else "[dim]Solo only[/]"
        self.query_one("#kv-fika", Static).update(f"[bold]Co-op:[/] {fika_txt}")
        if st["eft_paused"]:
            raid_txt = "[bold yellow]PAUSED (SIGSTOP)[/]"
        elif st["eft_running"]:
            raid_txt = "[green]RUNNING[/]"
        else:
            raid_txt = "[dim]Idle[/]"
        self.query_one("#kv-raid", Static).update(f"[bold]Client:[/] {raid_txt}")
        self.query_one("#kv-disk", Static).update(f"[bold]Free:[/] {st['free_gb']:.1f} GB")
        self.query_one("#kv-path", Static).update(f"[bold]Dir:[/] {SPT_DIR.name}/")
        self.query_one("#kv-proton", Static).update("[bold]Proton:[/] GE-Proton11-19")
        self.query_one("#kv-updated", Static).update(f"[dim]Checked: {st['updated_at']}[/]")

    @work(thread=True, exclusive=True)
    def action_refresh_state(self) -> None:
        st = collect_state()
        self.call_from_thread(self._apply_state, st)

    @on(Button.Pressed, "#btn-play")
    def _on_play(self) -> None:
        self.action_play_spt()

    @on(Button.Pressed, "#btn-server")
    def _on_server(self) -> None:
        self.action_toggle_server()

    @on(Button.Pressed, "#btn-mods")
    def _on_mods(self) -> None:
        self.action_show_mods()

    @on(Button.Pressed, "#btn-tcf")
    def _on_tcf(self) -> None:
        self.action_open_tcf()

    @on(Button.Pressed, "#btn-log")
    def _on_log(self) -> None:
        self.action_show_latest_log()

    @on(Button.Pressed, "#btn-bsg")
    def _on_bsg(self) -> None:
        self.action_open_bsg()

    async def _ensure_server_started(self) -> bool:
        if is_bsg_running():
            self._log("[bold red]Blocked: BSG Launcher is running. Close it first to protect your live account.[/]")
            return False
        if is_port_open():
            self._log(f"[green]SPT Server is already listening on port {SERVER_PORT}.[/]")
            return True
        if not SERVER_BIN.exists():
            self._log(f"[bold red]Server binary not found: {SERVER_BIN}[/]")
            return False

        self._log("[cyan]Starting SPT.Server.Linux...[/]")
        self._server_proc = await asyncio.create_subprocess_exec(
            str(SERVER_BIN),
            cwd=str(RUNTIME_DIR),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        asyncio.create_task(self._stream_server_output(self._server_proc))

        for _ in range(120):
            if self._server_proc.returncode is not None:
                self._log("[bold red]SPT Server exited before becoming ready.[/]")
                return False
            if is_port_open():
                self._log(f"[bold green]SPT Server online on https://127.0.0.1:{SERVER_PORT}[/]")
                self._apply_state(collect_state())
                return True
            await asyncio.sleep(0.5)

        self._log("[bold red]Timed out waiting for SPT Server on port 6969.[/]")
        return False

    async def _stream_server_output(self, proc: asyncio.subprocess.Process) -> None:
        assert proc.stdout is not None
        log = self.query_one("#output-log", RichLog)
        while True:
            line = await proc.stdout.readline()
            if not line:
                break
            txt = line.decode(errors="replace").rstrip()
            if txt:
                log.write(txt)
        self._apply_state(collect_state())

    async def _stop_server_gracefully(self) -> None:
        if self._server_proc is not None and self._server_proc.returncode is None:
            self._log("[yellow]Stopping SPT Server gracefully (SIGINT)...[/]")
            try:
                self._server_proc.send_signal(signal.SIGINT)
                await asyncio.wait_for(self._server_proc.wait(), timeout=15)
            except asyncio.TimeoutError:
                self._server_proc.terminate()
                try:
                    await asyncio.wait_for(self._server_proc.wait(), timeout=5)
                except asyncio.TimeoutError:
                    self._server_proc.kill()
            self._server_proc = None
            self._log("[green]SPT Server stopped cleanly.[/]")
        elif is_port_open():
            subprocess.run(["pkill", "-INT", "-f", "[S]PT.Server.Linux"], capture_output=True)
            await asyncio.sleep(1.5)
            self._log("[green]Sent SIGINT to external SPT.Server.Linux.[/]")
        self._apply_state(collect_state())

    @work(exclusive=False)
    async def action_play_spt(self) -> None:
        ok = await self._ensure_server_started()
        if not ok:
            return
        if not LAUNCHER_BIN.exists():
            self._log(f"[bold red]Launcher not found: {LAUNCHER_BIN}[/]")
            return
        self._log("[cyan]Launching SPT.Launcher.Linux... (server will stop automatically when launcher exits)[/]")
        proc = await asyncio.create_subprocess_exec(
            str(LAUNCHER_BIN),
            cwd=str(RUNTIME_DIR),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await proc.wait()
        self._log("[cyan]SPT Launcher closed.[/]")
        await self._stop_server_gracefully()

    @work(exclusive=False)
    async def action_toggle_server(self) -> None:
        if is_port_open() or (self._server_proc is not None and self._server_proc.returncode is None):
            await self._stop_server_gracefully()
        else:
            await self._ensure_server_started()

    def action_show_mods(self) -> None:
        self.push_screen(ModsModal())

    @work(exclusive=False)
    async def action_open_tcf(self) -> None:
        if not TCF_SCRIPT.exists():
            self._log(f"[red]TCF Mod Manager script not found: {TCF_SCRIPT}[/]")
            return
        self._log("[cyan]Opening TCF Mod Manager...[/]")
        await asyncio.create_subprocess_exec(
            str(TCF_SCRIPT),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )

    def action_show_latest_log(self) -> None:
        logs_dir = RUNTIME_DIR / "user" / "logs" / "spt"
        logs = sorted(logs_dir.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True) if logs_dir.exists() else []
        if not logs:
            self._log("[yellow]No SPT server log files found yet.[/]")
            return
        latest = logs[0]
        log = self.query_one("#output-log", RichLog)
        log.write(f"[bold blue]--- {latest.name} (last 28 lines) ---[/]")
        for line in latest.read_text(errors="replace").splitlines()[-28:]:
            log.write(line)

    @work(exclusive=False)
    async def action_open_bsg(self) -> None:
        if is_port_open() or (self._server_proc is not None and self._server_proc.returncode is None):
            self._log("[bold red]Blocked: Stop SPT Server before opening BSG Launcher![/]")
            return
        if not BSG_SCRIPT.exists():
            self._log(f"[red]BSG Launcher script not found: {BSG_SCRIPT}[/]")
            return
        self._log("[yellow]Opening BSG Launcher (close it completely before starting SPT again)...[/]")
        await asyncio.create_subprocess_exec(
            str(BSG_SCRIPT),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )

    def action_toggle_pause_raid(self) -> None:
        pids, paused = get_eft_process_state()
        if not pids:
            self._log("[dim]EscapeFromTarkov.exe is not running.[/]")
            return
        sig = signal.SIGCONT if paused else signal.SIGSTOP
        for pid in pids:
            try:
                os.kill(pid, sig)
            except OSError as exc:
                self._log(f"[red]Failed to signal PID {pid}: {exc}[/]")
        if paused:
            self._log("[bold green]Resumed EscapeFromTarkov.exe (SIGCONT).[/]")
        else:
            self._log("[bold yellow]Paused EscapeFromTarkov.exe (SIGSTOP). Solo raids only — press [p] again to resume.[/]")
        self._apply_state(collect_state())

    def action_clear_log(self) -> None:
        self.query_one("#output-log", RichLog).clear()

    def action_request_quit(self) -> None:
        if is_port_open() or (self._server_proc is not None and self._server_proc.returncode is None):
            def _handle(choice: str) -> None:
                if choice == "stop_quit":
                    self.run_worker(self._stop_and_exit())
                elif choice == "quit_only":
                    self.exit()
            self.push_screen(ConfirmQuitModal(), _handle)
        else:
            self.exit()

    async def _stop_and_exit(self) -> None:
        await self._stop_server_gracefully()
        self.exit()


def main() -> None:
    if "--check" in sys.argv:
        st = collect_state()
        print(
            f"OK server_bin={SERVER_BIN.exists()} launcher_bin={LAUNCHER_BIN.exists()} "
            f"mods={len(st['server_mods'])}+{len(st['client_mods'])}"
        )
        return
    SptControlPanel().run()


if __name__ == "__main__":
    main()
