use serde::{Deserialize, Serialize};
use std::fs;
use std::io::{BufRead, BufReader};
use std::net::{SocketAddr, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};
use sysinfo::{Disks, ProcessRefreshKind, ProcessesToUpdate, System, UpdateKind};
use tauri::{AppHandle, Emitter, Manager, State, WindowEvent};

const SERVER_PORT: u16 = 6969;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AppConfig {
    pub spt_dir: String,
    pub base_dir: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct ModEntry {
    pub name: String,
    pub kind: String,
    pub path: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct AppStatus {
    pub os: String,
    pub spt_dir: String,
    pub base_dir: String,
    pub server_bin_exists: bool,
    pub launcher_bin_exists: bool,
    pub server_online: bool,
    pub server_starting: bool,
    pub bsg_running: bool,
    pub client_running: bool,
    pub client_paused: bool,
    pub fika_installed: bool,
    pub shiftbreak_installed: bool,
    pub server_mods: Vec<ModEntry>,
    pub client_mods: Vec<ModEntry>,
    pub free_gb: f64,
    pub proton_version: String,
    pub has_tcf: bool,
    pub has_bsg_runner: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LauncherSettingsDto {
    pub exists: bool,
    pub prefix_path: String,
    pub umu_path: String,
    pub launch_settings: String,
    pub proton_version: String,
    pub available_protons: Vec<String>,
    pub game_mode: bool,
    pub clear_cache_on_launch: bool,
    pub minimize_on_launch: bool,
    pub close_on_game_start: bool,
    pub auto_connect_last_profile: bool,
}

#[derive(Debug, Clone, Serialize)]
pub struct LogLine {
    pub ts: String,
    pub level: String,
    pub text: String,
}

struct CachedDiskMeta {
    refreshed_at: Option<Instant>,
    server_mods: Vec<ModEntry>,
    client_mods: Vec<ModEntry>,
    fika_installed: bool,
    shiftbreak_installed: bool,
    free_gb: f64,
    proton_version: String,
    server_bin_exists: bool,
    launcher_bin_exists: bool,
    has_tcf: bool,
    has_bsg_runner: bool,
}

impl Default for CachedDiskMeta {
    fn default() -> Self {
        Self {
            refreshed_at: None,
            server_mods: Vec::new(),
            client_mods: Vec::new(),
            fika_installed: false,
            shiftbreak_installed: false,
            free_gb: 0.0,
            proton_version: String::new(),
            server_bin_exists: false,
            launcher_bin_exists: false,
            has_tcf: false,
            has_bsg_runner: false,
        }
    }
}

struct AppState {
    config: Mutex<AppConfig>,
    server_child: Arc<Mutex<Option<Child>>>,
    server_starting: Arc<AtomicBool>,
    launcher_launching: Arc<AtomicBool>,
    client_paused: Arc<Mutex<bool>>,
    sys: Mutex<System>,
    disk_cache: Mutex<CachedDiskMeta>,
}

fn now_hms() -> String {
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    // Approximate local wall time via libc-free UTC offset fallback or chrono-free HH:MM:SS
    // Use local offset from TZ or simple mod 86400; frontend formats local timestamp accurately.
    let s = secs % 60;
    let m = (secs / 60) % 60;
    let h = (secs / 3600) % 24;
    format!("{:02}:{:02}:{:02}", h, m, s)
}

fn emit_log(app: &AppHandle, level: &str, text: impl Into<String>) {
    let line = LogLine {
        ts: now_hms(),
        level: level.to_string(),
        text: strip_ansi(&text.into()),
    };
    let _ = app.emit("server-log", line);
}

fn strip_ansi(input: &str) -> String {
    let mut out = String::with_capacity(input.len());
    let mut chars = input.chars().peekable();
    while let Some(c) = chars.next() {
        if c == '\x1b' {
            if matches!(chars.peek(), Some('[')) {
                chars.next();
                for nc in chars.by_ref() {
                    if ('@'..='~').contains(&nc) {
                        break;
                    }
                }
                continue;
            }
        }
        out.push(c);
    }
    out
}

fn classify_log_level(line: &str) -> &'static str {
    let lower = line.to_lowercase();
    if lower.contains("error") || lower.contains("exception") || lower.contains("fatal") || lower.contains("fail") {
        "error"
    } else if lower.contains("warn") {
        "warn"
    } else if lower.contains("started") || lower.contains("happy playing") || lower.contains("loaded") {
        "ok"
    } else if lower.contains("[client request]") {
        "req"
    } else {
        "info"
    }
}

fn config_file_path() -> PathBuf {
    dirs::config_dir()
        .unwrap_or_else(|| PathBuf::from("."))
        .join("spt-control-panel")
        .join("config.json")
}

fn default_config() -> AppConfig {
    let env_spt = std::env::var("SPT_DIR").ok();
    let env_base = std::env::var("SPT_BASE_DIR").ok();

    let candidates: Vec<&str> = if cfg!(target_os = "windows") {
        vec!["C:\\SPT", "D:\\SPT", "C:\\Games\\SPT"]
    } else {
        vec![
            "/mnt/storage/Games/Tarkov/SPT",
            "/home/jpster/Games/SPT",
            "./SPT",
        ]
    };

    let spt_dir = env_spt.unwrap_or_else(|| {
        for c in &candidates {
            if Path::new(c).exists() {
                return (*c).to_string();
            }
        }
        candidates[0].to_string()
    });

    let base_dir = env_base.unwrap_or_else(|| {
        Path::new(&spt_dir)
            .parent()
            .map(|p| p.to_string_lossy().to_string())
            .unwrap_or_else(|| spt_dir.clone())
    });

    AppConfig { spt_dir, base_dir }
}

fn load_config() -> AppConfig {
    let path = config_file_path();
    if let Ok(raw) = fs::read_to_string(&path) {
        if let Ok(cfg) = serde_json::from_str::<AppConfig>(&raw) {
            if !cfg.spt_dir.is_empty() {
                return cfg;
            }
        }
    }
    default_config()
}

fn save_config(cfg: &AppConfig) -> Result<(), String> {
    let path = config_file_path();
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }
    let json = serde_json::to_string_pretty(cfg).map_err(|e| e.to_string())?;
    fs::write(path, json).map_err(|e| e.to_string())
}

fn server_binary(spt_dir: &Path) -> PathBuf {
    if cfg!(target_os = "windows") {
        let rt = spt_dir.join("SPT_Runtime").join("SPT.Server.exe");
        if rt.exists() {
            rt
        } else {
            spt_dir.join("SPT.Server.exe")
        }
    } else {
        let rt = spt_dir.join("SPT_Runtime").join("SPT.Server.Linux");
        if rt.exists() {
            rt
        } else {
            spt_dir.join("SPT.Server.Linux")
        }
    }
}

fn launcher_binary(spt_dir: &Path) -> PathBuf {
    if cfg!(target_os = "windows") {
        let rt = spt_dir.join("SPT_Runtime").join("SPT.Launcher.exe");
        if rt.exists() {
            rt
        } else {
            spt_dir.join("SPT.Launcher.exe")
        }
    } else {
        let rt = spt_dir.join("SPT_Runtime").join("SPT.Launcher.Linux");
        if rt.exists() {
            rt
        } else {
            spt_dir.join("SPT.Launcher.Linux")
        }
    }
}

fn is_port_open(port: u16) -> bool {
    let addr: SocketAddr = ([127, 0, 0, 1], port).into();
    TcpStream::connect_timeout(&addr, Duration::from_millis(120)).is_ok()
}

fn scan_mods(spt_dir: &Path) -> (Vec<ModEntry>, Vec<ModEntry>, bool, bool) {
    let mut server_mods = Vec::new();
    let mut client_mods = Vec::new();
    let mut fika = false;
    let mut shiftbreak = false;

    let srv_dir = spt_dir.join("SPT_Runtime").join("user").join("mods");
    if let Ok(entries) = fs::read_dir(&srv_dir) {
        for entry in entries.flatten() {
            let p = entry.path();
            if p.is_dir() {
                let name = entry.file_name().to_string_lossy().to_string();
                if name.to_lowercase().contains("fika") {
                    fika = true;
                }
                server_mods.push(ModEntry {
                    name,
                    kind: "server".to_string(),
                    path: p.to_string_lossy().to_string(),
                });
            }
        }
    }

    let cli_dir = spt_dir.join("BepInEx").join("plugins");
    if let Ok(entries) = fs::read_dir(&cli_dir) {
        for entry in entries.flatten() {
            let p = entry.path();
            let name = entry.file_name().to_string_lossy().to_string();
            let lower = name.to_lowercase();
            if lower == "sptushonka" || lower == "spt" {
                continue;
            }
            if p.is_dir() || lower.ends_with(".dll") {
                if lower.contains("fika") {
                    fika = true;
                }
                if lower.contains("shiftbreak") {
                    shiftbreak = true;
                }
                client_mods.push(ModEntry {
                    name: name.trim_end_matches(".dll").to_string(),
                    kind: "client".to_string(),
                    path: p.to_string_lossy().to_string(),
                });
            }
        }
    }

    server_mods.sort_by(|a, b| a.name.to_lowercase().cmp(&b.name.to_lowercase()));
    client_mods.sort_by(|a, b| a.name.to_lowercase().cmp(&b.name.to_lowercase()));
    (server_mods, client_mods, fika, shiftbreak)
}

fn read_proton_version(spt_dir: &Path) -> String {
    if !cfg!(target_os = "linux") {
        return "Native".to_string();
    }
    let cfg_path = spt_dir
        .join("SPT_Runtime")
        .join("user")
        .join("Launcher")
        .join("LauncherSettings.json");
    if let Ok(raw) = fs::read_to_string(cfg_path) {
        if let Ok(val) = serde_json::from_str::<serde_json::Value>(&raw) {
            if let Some(pv) = val["LinuxSettings"]["ProtonVersion"].as_str() {
                if !pv.is_empty() {
                    return Path::new(pv)
                        .file_name()
                        .map(|n| n.to_string_lossy().to_string())
                        .unwrap_or_else(|| pv.to_string());
                }
            }
        }
    }
    "GE-Proton11-19".to_string()
}

fn free_space_gb(target: &Path) -> f64 {
    let disks = Disks::new_with_refreshed_list();
    let mut best_len = 0usize;
    let mut best_gb = 0.0;
    for disk in disks.list() {
        let mp = disk.mount_point();
        if target.starts_with(mp) {
            let len = mp.as_os_str().len();
            if len >= best_len {
                best_len = len;
                best_gb = disk.available_space() as f64 / (1024.0 * 1024.0 * 1024.0);
            }
        }
    }
    (best_gb * 10.0).round() / 10.0
}

struct ProcessSnapshot {
    bsg_running: bool,
    client_running: bool,
    server_pids: Vec<u32>,
    launcher_pids: Vec<u32>,
    client_pids: Vec<u32>,
}

fn scan_processes_fast(sys: &mut System) -> ProcessSnapshot {
    let refresh_kind = ProcessRefreshKind::nothing().with_cmd(UpdateKind::OnlyIfNotSet);
    sys.refresh_processes_specifics(ProcessesToUpdate::All, true, refresh_kind);

    let mut snap = ProcessSnapshot {
        bsg_running: false,
        client_running: false,
        server_pids: Vec::new(),
        launcher_pids: Vec::new(),
        client_pids: Vec::new(),
    };

    for (pid, proc_) in sys.processes() {
        let name = proc_.name().to_string_lossy().to_lowercase();
        let cmd: String = proc_
            .cmd()
            .iter()
            .map(|s| s.to_string_lossy())
            .collect::<Vec<_>>()
            .join(" ")
            .to_lowercase();

        if name.contains("bsglauncher") || cmd.contains("bsglauncher.exe") {
            snap.bsg_running = true;
        }
        if name.contains("escapefromtarkov") || cmd.contains("escapefromtarkov.exe") {
            snap.client_running = true;
            snap.client_pids.push(pid.as_u32());
        }
        if name.contains("spt.server") || cmd.contains("spt.server") {
            snap.server_pids.push(pid.as_u32());
        }
        if name.contains("spt.launcher") || cmd.contains("spt.launcher") {
            snap.launcher_pids.push(pid.as_u32());
        }
    }
    snap
}

fn collect_status(state: &AppState, force_disk_refresh: bool) -> AppStatus {
    let cfg = state.config.lock().unwrap().clone();
    let spt_path = PathBuf::from(&cfg.spt_dir);
    let base_path = PathBuf::from(&cfg.base_dir);

    let snap = {
        let mut sys = state.sys.lock().unwrap();
        scan_processes_fast(&mut sys)
    };

    if !snap.client_running {
        *state.client_paused.lock().unwrap() = false;
    }

    // Reap finished server child handle cleanly if it exited
    {
        let mut child_guard = state.server_child.lock().unwrap();
        if let Some(child) = child_guard.as_mut() {
            if let Ok(Some(_)) = child.try_wait() {
                *child_guard = None;
                state.server_starting.store(false, Ordering::SeqCst);
            }
        }
    }

    let mut cache = state.disk_cache.lock().unwrap();
    let stale = force_disk_refresh
        || cache
            .refreshed_at
            .map(|t| t.elapsed() >= Duration::from_secs(15))
            .unwrap_or(true);
    if stale {
        let (server_mods, client_mods, fika_installed, shiftbreak_installed) = scan_mods(&spt_path);
        cache.server_mods = server_mods;
        cache.client_mods = client_mods;
        cache.fika_installed = fika_installed;
        cache.shiftbreak_installed = shiftbreak_installed;
        cache.free_gb = free_space_gb(&spt_path);
        cache.proton_version = read_proton_version(&spt_path);
        cache.server_bin_exists = server_binary(&spt_path).exists();
        cache.launcher_bin_exists = launcher_binary(&spt_path).exists();
        cache.has_tcf = base_path.join("run-tcf-mod-manager.sh").exists()
            || base_path.join("TCF-Mod-Manager").exists();
        cache.has_bsg_runner = base_path.join("run-bsg-launcher.sh").exists();
        cache.refreshed_at = Some(Instant::now());
    }

    let os = if cfg!(target_os = "windows") {
        "Windows".to_string()
    } else if cfg!(target_os = "macos") {
        "macOS".to_string()
    } else {
        "Linux".to_string()
    };

    let port_open = is_port_open(SERVER_PORT);
    if port_open {
        state.server_starting.store(false, Ordering::SeqCst);
    }

    AppStatus {
        os,
        spt_dir: cfg.spt_dir,
        base_dir: cfg.base_dir,
        server_bin_exists: cache.server_bin_exists,
        launcher_bin_exists: cache.launcher_bin_exists,
        server_online: port_open,
        server_starting: state.server_starting.load(Ordering::SeqCst)
            || (!port_open && !snap.server_pids.is_empty()),
        bsg_running: snap.bsg_running,
        client_running: snap.client_running,
        client_paused: *state.client_paused.lock().unwrap(),
        fika_installed: cache.fika_installed,
        shiftbreak_installed: cache.shiftbreak_installed,
        server_mods: cache.server_mods.clone(),
        client_mods: cache.client_mods.clone(),
        free_gb: cache.free_gb,
        proton_version: cache.proton_version.clone(),
        has_tcf: cache.has_tcf,
        has_bsg_runner: cache.has_bsg_runner,
    }
}

#[tauri::command]
fn get_status(force: Option<bool>, state: State<'_, AppState>) -> AppStatus {
    collect_status(&state, force.unwrap_or(false))
}

#[tauri::command]
fn set_spt_dir(spt_dir: String, state: State<'_, AppState>) -> Result<AppStatus, String> {
    let trimmed = spt_dir.trim().to_string();
    let path = PathBuf::from(&trimmed);
    if !path.exists() {
        return Err(format!("Directory does not exist: {}", trimmed));
    }
    let base_dir = path
        .parent()
        .map(|p| p.to_string_lossy().to_string())
        .unwrap_or_else(|| trimmed.clone());
    let new_cfg = AppConfig {
        spt_dir: trimmed,
        base_dir,
    };
    save_config(&new_cfg)?;
    *state.config.lock().unwrap() = new_cfg;
    Ok(collect_status(&state, true))
}

fn spawn_server_inner(app: &AppHandle, state: &AppState) -> Result<(), String> {
    if is_port_open(SERVER_PORT) {
        emit_log(app, "ok", "SPT Server is already listening on :6969.");
        return Ok(());
    }

    let snap = {
        let mut sys = state.sys.lock().unwrap();
        scan_processes_fast(&mut sys)
    };

    if snap.bsg_running {
        let msg = "Blocked: BSG Launcher is running. Close BSG Launcher before starting SPT Server.";
        emit_log(app, "error", msg);
        return Err(msg.to_string());
    }

    // Atomic single-instance guard: never spawn a second SPT.Server in parallel
    let mut child_guard = state.server_child.lock().unwrap();
    if let Some(existing) = child_guard.as_mut() {
        if existing.try_wait().ok().flatten().is_none() {
            emit_log(app, "info", "SPT Server is already starting.");
            return Ok(());
        }
        *child_guard = None;
    }

    if !snap.server_pids.is_empty() {
        state.server_starting.store(true, Ordering::SeqCst);
        emit_log(
            app,
            "info",
            format!("SPT Server process already running (PID {}). Waiting for :6969...", snap.server_pids[0]),
        );
        return Ok(());
    }

    if state.server_starting.swap(true, Ordering::SeqCst) {
        emit_log(app, "info", "SPT Server startup is already in progress.");
        return Ok(());
    }

    let cfg = state.config.lock().unwrap().clone();
    let spt_path = PathBuf::from(&cfg.spt_dir);
    let bin = server_binary(&spt_path);
    if !bin.exists() {
        state.server_starting.store(false, Ordering::SeqCst);
        let msg = format!("SPT Server binary not found at {}", bin.display());
        emit_log(app, "error", &msg);
        return Err(msg);
    }

    let work_dir = bin.parent().unwrap_or(&spt_path).to_path_buf();
    emit_log(app, "info", format!("Starting {}...", bin.file_name().unwrap_or_default().to_string_lossy()));

    let mut child = Command::new(&bin)
        .current_dir(&work_dir)
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| {
            state.server_starting.store(false, Ordering::SeqCst);
            format!("Failed to launch server: {}", e)
        })?;

    if let Some(stdout) = child.stdout.take() {
        let app_clone = app.clone();
        let starting_flag = Arc::clone(&state.server_starting);
        std::thread::spawn(move || {
            let reader = BufReader::new(stdout);
            for line in reader.lines().map_while(Result::ok) {
                let clean = strip_ansi(&line);
                if clean.contains("happy playing") || clean.contains("Started webserver") {
                    starting_flag.store(false, Ordering::SeqCst);
                }
                emit_log(&app_clone, classify_log_level(&clean), clean);
            }
            starting_flag.store(false, Ordering::SeqCst);
            emit_log(&app_clone, "warn", "SPT Server process exited.");
        });
    }

    if let Some(stderr) = child.stderr.take() {
        let app_clone = app.clone();
        std::thread::spawn(move || {
            let reader = BufReader::new(stderr);
            for line in reader.lines().map_while(Result::ok) {
                emit_log(&app_clone, "error", line);
            }
        });
    }

    *child_guard = Some(child);
    Ok(())
}

fn stop_server_inner(app: &AppHandle, state: &AppState) -> Result<(), String> {
    state.server_starting.store(false, Ordering::SeqCst);
    let mut stopped_any = false;

    let mut guard = state.server_child.lock().unwrap();
    if let Some(mut child) = guard.take() {
        let pid = child.id();
        emit_log(app, "warn", format!("Stopping SPT Server (PID {}) gracefully...", pid));
        #[cfg(unix)]
        {
            let _ = Command::new("kill").args(["-INT", &pid.to_string()]).status();
            for _ in 0..25 {
                if let Ok(Some(_)) = child.try_wait() {
                    emit_log(app, "ok", "SPT Server stopped cleanly.");
                    stopped_any = true;
                    break;
                }
                std::thread::sleep(Duration::from_millis(200));
            }
        }
        if !stopped_any {
            let _ = child.kill();
            let _ = child.wait();
            emit_log(app, "ok", "SPT Server terminated.");
            stopped_any = true;
        }
    }

    // Also sweep any externally started or orphaned SPT.Server processes
    let remaining_pids = {
        let mut sys = state.sys.lock().unwrap();
        scan_processes_fast(&mut sys).server_pids
    };

    for pid in &remaining_pids {
        #[cfg(unix)]
        {
            let _ = Command::new("kill").args(["-INT", &pid.to_string()]).status();
        }
        #[cfg(windows)]
        {
            let _ = Command::new("taskkill").args(["/PID", &pid.to_string(), "/F"]).status();
        }
    }

    if !remaining_pids.is_empty() {
        std::thread::sleep(Duration::from_millis(600));
        emit_log(app, "ok", format!("Stopped {} SPT Server process(es).", remaining_pids.len()));
    } else if !stopped_any {
        emit_log(app, "info", "SPT Server is not running.");
    }
    Ok(())
}

#[tauri::command]
fn start_server(app: AppHandle, state: State<'_, AppState>) -> Result<(), String> {
    spawn_server_inner(&app, &state)
}

#[tauri::command]
fn stop_server(app: AppHandle, state: State<'_, AppState>) -> Result<(), String> {
    stop_server_inner(&app, &state)
}

#[tauri::command]
fn play_spt(app: AppHandle, state: State<'_, AppState>) -> Result<(), String> {
    let snap = {
        let mut sys = state.sys.lock().unwrap();
        scan_processes_fast(&mut sys)
    };

    if snap.bsg_running {
        let msg = "Blocked: close BSG Launcher before launching SPT.";
        emit_log(&app, "error", msg);
        return Err(msg.to_string());
    }

    if !snap.launcher_pids.is_empty() {
        emit_log(&app, "info", "SPT Launcher is already running.");
        return Ok(());
    }

    if state.launcher_launching.swap(true, Ordering::SeqCst) {
        emit_log(&app, "info", "SPT launch is already in progress.");
        return Ok(());
    }

    if !is_port_open(SERVER_PORT) {
        if let Err(e) = spawn_server_inner(&app, &state) {
            state.launcher_launching.store(false, Ordering::SeqCst);
            return Err(e);
        }
    }

    let cfg = state.config.lock().unwrap().clone();
    let spt_path = PathBuf::from(&cfg.spt_dir);
    let launcher = launcher_binary(&spt_path);
    if !launcher.exists() {
        state.launcher_launching.store(false, Ordering::SeqCst);
        let msg = format!("SPT Launcher not found at {}", launcher.display());
        emit_log(&app, "error", &msg);
        return Err(msg);
    }

    let app_clone = app.clone();
    let launching_flag = Arc::clone(&state.launcher_launching);
    std::thread::spawn(move || {
        emit_log(&app_clone, "info", "Waiting for SPT Server on :6969...");
        let mut ready = false;
        for _ in 0..80 {
            if is_port_open(SERVER_PORT) {
                ready = true;
                break;
            }
            std::thread::sleep(Duration::from_millis(500));
        }

        if !ready {
            launching_flag.store(false, Ordering::SeqCst);
            emit_log(&app_clone, "error", "Timed out waiting for SPT Server on :6969.");
            return;
        }

        emit_log(&app_clone, "ok", "Server ready. Opening SPT Launcher...");
        let launcher_cwd = launcher.parent().unwrap_or(&spt_path);
        match Command::new(&launcher).current_dir(launcher_cwd).spawn() {
            Ok(mut child) => {
                launching_flag.store(false, Ordering::SeqCst);
                let _ = child.wait();
                emit_log(&app_clone, "info", "SPT Launcher closed.");
            }
            Err(e) => {
                launching_flag.store(false, Ordering::SeqCst);
                emit_log(&app_clone, "error", format!("Failed to start SPT Launcher: {}", e));
            }
        }
    });

    Ok(())
}

#[tauri::command]
fn toggle_pause_raid(app: AppHandle, state: State<'_, AppState>) -> Result<bool, String> {
    #[cfg(unix)]
    {
        let pids = {
            let mut sys = state.sys.lock().unwrap();
            scan_processes_fast(&mut sys).client_pids
        };
        if pids.is_empty() {
            let msg = "EscapeFromTarkov.exe is not running.";
            emit_log(&app, "warn", msg);
            return Err(msg.to_string());
        }
        let mut paused = state.client_paused.lock().unwrap();
        let next = !*paused;
        let sig = if next { "-STOP" } else { "-CONT" };
        for pid in &pids {
            let _ = Command::new("kill").args([sig, &pid.to_string()]).status();
        }
        *paused = next;
        emit_log(
            &app,
            if next { "warn" } else { "ok" },
            if next {
                "Raid process paused (SIGSTOP)."
            } else {
                "Raid process resumed (SIGCONT)."
            },
        );
        Ok(next)
    }

    #[cfg(not(unix))]
    {
        let _ = state;
        let msg = "OS-level process pause is Linux-only. On Windows, use an in-raid pause mod.";
        emit_log(&app, "info", msg);
        Ok(false)
    }
}

#[tauri::command]
fn open_tcf_mod_manager(app: AppHandle, state: State<'_, AppState>) -> Result<(), String> {
    let cfg = state.config.lock().unwrap().clone();
    let script = PathBuf::from(&cfg.base_dir).join("run-tcf-mod-manager.sh");
    if script.exists() {
        Command::new("bash")
            .arg(&script)
            .spawn()
            .map_err(|e| e.to_string())?;
        emit_log(&app, "info", "Launched TCF Mod Manager.");
        Ok(())
    } else {
        let msg = "TCF Mod Manager runner not found in base directory.";
        emit_log(&app, "warn", msg);
        Err(msg.to_string())
    }
}

#[tauri::command]
fn open_bsg_launcher(app: AppHandle, state: State<'_, AppState>) -> Result<(), String> {
    if is_port_open(SERVER_PORT) {
        let msg = "Stop SPT Server before opening BSG Launcher.";
        emit_log(&app, "error", msg);
        return Err(msg.to_string());
    }
    let cfg = state.config.lock().unwrap().clone();
    let script = PathBuf::from(&cfg.base_dir).join("run-bsg-launcher.sh");
    if script.exists() {
        Command::new("bash")
            .arg(&script)
            .spawn()
            .map_err(|e| e.to_string())?;
        emit_log(&app, "warn", "Launched BSG Launcher (keep SPT Server stopped).");
        Ok(())
    } else {
        let msg = "BSG Launcher runner not found in base directory.";
        emit_log(&app, "warn", msg);
        Err(msg.to_string())
    }
}

#[tauri::command]
fn open_spt_folder(state: State<'_, AppState>) -> Result<(), String> {
    let cfg = state.config.lock().unwrap().clone();
    #[cfg(target_os = "linux")]
    let res = Command::new("xdg-open").arg(&cfg.spt_dir).spawn();
    #[cfg(target_os = "macos")]
    let res = Command::new("open").arg(&cfg.spt_dir).spawn();
    #[cfg(target_os = "windows")]
    let res = Command::new("explorer").arg(&cfg.spt_dir).spawn();
    res.map(|_| ()).map_err(|e| e.to_string())
}

fn launcher_settings_path(spt_dir: &Path) -> PathBuf {
    spt_dir
        .join("SPT_Runtime")
        .join("user")
        .join("Launcher")
        .join("LauncherSettings.json")
}

fn discover_protons(extra_dirs: &[String]) -> Vec<String> {
    let mut dirs_to_scan: Vec<PathBuf> = extra_dirs.iter().map(PathBuf::from).collect();
    if let Some(home) = dirs::home_dir() {
        dirs_to_scan.push(home.join(".local/share/Steam/compatibilitytools.d"));
        dirs_to_scan.push(home.join(".steam/root/compatibilitytools.d"));
        dirs_to_scan.push(home.join(".steam/steam/steamapps/common"));
    }

    let mut found: Vec<String> = Vec::new();
    for dir in dirs_to_scan {
        if let Ok(entries) = fs::read_dir(&dir) {
            for entry in entries.flatten() {
                let p = entry.path();
                if p.is_dir() && p.join("proton").exists() {
                    let full = p.to_string_lossy().to_string();
                    if !found.contains(&full) {
                        found.push(full);
                    }
                }
            }
        }
    }
    found.sort();
    found
}

#[tauri::command]
fn get_launcher_settings(state: State<'_, AppState>) -> LauncherSettingsDto {
    let cfg = state.config.lock().unwrap().clone();
    let spt_path = PathBuf::from(&cfg.spt_dir);
    let path = launcher_settings_path(&spt_path);

    let Ok(raw) = fs::read_to_string(&path) else {
        return LauncherSettingsDto {
            exists: false,
            prefix_path: String::new(),
            umu_path: "/usr/bin/umu-run".to_string(),
            launch_settings: String::new(),
            proton_version: String::new(),
            available_protons: discover_protons(&[]),
            game_mode: false,
            clear_cache_on_launch: false,
            minimize_on_launch: true,
            close_on_game_start: false,
            auto_connect_last_profile: false,
        };
    };

    let val: serde_json::Value = serde_json::from_str(&raw).unwrap_or_default();
    let extra_paths: Vec<String> = val["LinuxSettings"]["ProtonPaths"]
        .as_array()
        .map(|arr| {
            arr.iter()
                .filter_map(|v| v.as_str().map(String::from))
                .collect()
        })
        .unwrap_or_default();

    LauncherSettingsDto {
        exists: true,
        prefix_path: val["LinuxSettings"]["PrefixPath"].as_str().unwrap_or("").to_string(),
        umu_path: val["LinuxSettings"]["UmuPath"].as_str().unwrap_or("/usr/bin/umu-run").to_string(),
        launch_settings: val["LinuxSettings"]["LaunchSettings"].as_str().unwrap_or("").to_string(),
        proton_version: val["LinuxSettings"]["ProtonVersion"].as_str().unwrap_or("").to_string(),
        available_protons: discover_protons(&extra_paths),
        game_mode: val["LinuxSettings"]["GameMode"].as_bool().unwrap_or(false),
        clear_cache_on_launch: val["ClearCacheOnLaunch"].as_bool().unwrap_or(false),
        minimize_on_launch: val["MinimizeOnLaunch"].as_bool().unwrap_or(true),
        close_on_game_start: val["CloseOnGameStart"].as_bool().unwrap_or(false),
        auto_connect_last_profile: val["AutoConnectLastProfile"].as_bool().unwrap_or(false),
    }
}

#[tauri::command]
fn save_launcher_settings(
    app: AppHandle,
    settings: LauncherSettingsDto,
    state: State<'_, AppState>,
) -> Result<LauncherSettingsDto, String> {
    let cfg = state.config.lock().unwrap().clone();
    let spt_path = PathBuf::from(&cfg.spt_dir);
    let path = launcher_settings_path(&spt_path);

    let mut val: serde_json::Value = fs::read_to_string(&path)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_else(|| serde_json::json!({}));

    val["ClearCacheOnLaunch"] = serde_json::json!(settings.clear_cache_on_launch);
    val["MinimizeOnLaunch"] = serde_json::json!(settings.minimize_on_launch);
    val["CloseOnGameStart"] = serde_json::json!(settings.close_on_game_start);
    val["AutoConnectLastProfile"] = serde_json::json!(settings.auto_connect_last_profile);

    if cfg!(target_os = "linux") {
        if !val["LinuxSettings"].is_object() {
            val["LinuxSettings"] = serde_json::json!({});
        }
        val["LinuxSettings"]["PrefixPath"] = serde_json::json!(settings.prefix_path.trim());
        val["LinuxSettings"]["UmuPath"] = serde_json::json!(settings.umu_path.trim());
        val["LinuxSettings"]["LaunchSettings"] = serde_json::json!(settings.launch_settings.trim());
        val["LinuxSettings"]["ProtonVersion"] = serde_json::json!(settings.proton_version.trim());
        val["LinuxSettings"]["GameMode"] = serde_json::json!(settings.game_mode);
    }

    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }
    let pretty = serde_json::to_string_pretty(&val).map_err(|e| e.to_string())?;
    fs::write(&path, pretty).map_err(|e| e.to_string())?;

    emit_log(&app, "ok", "Saved SPT Launcher settings.");
    Ok(get_launcher_settings(state))
}

#[tauri::command]
fn open_subpath(kind: String, state: State<'_, AppState>) -> Result<(), String> {
    let cfg = state.config.lock().unwrap().clone();
    let spt = PathBuf::from(&cfg.spt_dir);
    let target = match kind.as_str() {
        "bepinex_config" => spt.join("BepInEx").join("config"),
        "server_logs" => spt.join("SPT_Runtime").join("user").join("logs"),
        "bepinex_log" => spt.join("BepInEx").join("LogOutput.log"),
        "mods_client" => spt.join("BepInEx").join("plugins"),
        "mods_server" => spt.join("SPT_Runtime").join("user").join("mods"),
        _ => spt,
    };
    if !target.exists() {
        return Err(format!("Path not found: {}", target.display()));
    }
    #[cfg(target_os = "linux")]
    let res = Command::new("xdg-open").arg(&target).spawn();
    #[cfg(target_os = "macos")]
    let res = Command::new("open").arg(&target).spawn();
    #[cfg(target_os = "windows")]
    let res = Command::new("explorer").arg(&target).spawn();
    res.map(|_| ()).map_err(|e| e.to_string())
}

#[tauri::command]
fn clear_spt_cache(app: AppHandle, state: State<'_, AppState>) -> Result<usize, String> {
    let cfg = state.config.lock().unwrap().clone();
    let cache_dir = PathBuf::from(&cfg.spt_dir)
        .join("SPT_Runtime")
        .join("user")
        .join("cache");
    if !cache_dir.exists() {
        emit_log(&app, "info", "SPT cache directory is already empty.");
        return Ok(0);
    }
    let mut removed = 0usize;
    if let Ok(entries) = fs::read_dir(&cache_dir) {
        for entry in entries.flatten() {
            let p = entry.path();
            let ok = if p.is_dir() {
                fs::remove_dir_all(&p).is_ok()
            } else {
                fs::remove_file(&p).is_ok()
            };
            if ok {
                removed += 1;
            }
        }
    }
    emit_log(&app, "ok", format!("Cleared {} item(s) from SPT cache.", removed));
    Ok(removed)
}

#[tauri::command]
fn read_latest_log(state: State<'_, AppState>) -> Result<Vec<String>, String> {
    let cfg = state.config.lock().unwrap().clone();
    let log_dir = PathBuf::from(&cfg.spt_dir)
        .join("SPT_Runtime")
        .join("user")
        .join("logs");
    let mut latest: Option<(SystemTime, PathBuf)> = None;
    if let Ok(entries) = fs::read_dir(&log_dir) {
        for entry in entries.flatten() {
            let p = entry.path();
            if p.extension().and_then(|s| s.to_str()) == Some("log") {
                if let Ok(meta) = entry.metadata() {
                    if let Ok(mtime) = meta.modified() {
                        if latest.as_ref().map(|(t, _)| mtime > *t).unwrap_or(true) {
                            latest = Some((mtime, p));
                        }
                    }
                }
            }
        }
    }
    let Some((_, path)) = latest else {
        return Ok(vec!["No server log files found yet.".to_string()]);
    };
    let content = fs::read_to_string(&path).map_err(|e| e.to_string())?;
    let lines: Vec<String> = content.lines().map(strip_ansi).collect();
    let start = lines.len().saturating_sub(180);
    Ok(lines[start..].to_vec())
}

pub fn run() {
    let app_state = AppState {
        config: Mutex::new(load_config()),
        server_child: Arc::new(Mutex::new(None)),
        server_starting: Arc::new(AtomicBool::new(false)),
        launcher_launching: Arc::new(AtomicBool::new(false)),
        client_paused: Arc::new(Mutex::new(false)),
        sys: Mutex::new(System::new()),
        disk_cache: Mutex::new(CachedDiskMeta::default()),
    };

    tauri::Builder::default()
        .manage(app_state)
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { .. } = event {
                let app_handle = window.app_handle();
                let state = app_handle.state::<AppState>();
                let _ = stop_server_inner(app_handle, &state);
            }
        })
        .invoke_handler(tauri::generate_handler![
            get_status,
            set_spt_dir,
            start_server,
            stop_server,
            play_spt,
            toggle_pause_raid,
            open_tcf_mod_manager,
            open_bsg_launcher,
            open_spt_folder,
            open_subpath,
            clear_spt_cache,
            get_launcher_settings,
            save_launcher_settings,
            read_latest_log,
        ])
        .build(tauri::generate_context!())
        .expect("error while building SPT Control Panel")
        .run(|app_handle, event| {
            if let tauri::RunEvent::Exit = event {
                let state = app_handle.state::<AppState>();
                let _ = stop_server_inner(app_handle, &state);
            }
        });
}
