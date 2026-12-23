import { invoke } from '@tauri-apps/api/core';
import { listen } from '@tauri-apps/api/event';

interface ModEntry {
  name: string;
  kind: 'server' | 'client';
  path: string;
}

interface AppStatus {
  os: string;
  spt_dir: string;
  base_dir: string;
  server_bin_exists: boolean;
  launcher_bin_exists: boolean;
  server_online: boolean;
  server_starting: boolean;
  bsg_running: boolean;
  client_running: boolean;
  client_paused: boolean;
  fika_installed: boolean;
  shiftbreak_installed: boolean;
  server_mods: ModEntry[];
  client_mods: ModEntry[];
  free_gb: number;
  proton_version: string;
  has_tcf: boolean;
  has_bsg_runner: boolean;
}

interface LauncherSettingsDto {
  exists: boolean;
  prefix_path: string;
  umu_path: string;
  launch_settings: string;
  proton_version: string;
  available_protons: string[];
  game_mode: boolean;
  clear_cache_on_launch: boolean;
  minimize_on_launch: boolean;
  close_on_game_start: boolean;
  auto_connect_last_profile: boolean;
}

interface LogLine {
  ts: string;
  level: string;
  text: string;
}

const MAX_LOG_LINES = 600;
let currentStatus: AppStatus | null = null;
let allLogs: LogLine[] = [];
let activeTab = 'console';
let modFilter: 'all' | 'server' | 'client' = 'all';

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;

function localTimeStr(): string {
  const now = new Date();
  return now.toTimeString().slice(0, 8);
}

function setToast(msg: string) {
  $('toast-msg').textContent = msg;
}

function makeLogRow(line: LogLine): HTMLDivElement {
  const row = document.createElement('div');
  row.className = 'log-line';

  const ts = document.createElement('span');
  ts.className = 'log-ts';
  ts.textContent = line.ts;

  const msg = document.createElement('span');
  msg.className = `log-${line.level || 'info'}`;
  msg.textContent = line.text;

  row.append(ts, msg);
  return row;
}

function appendLog(level: string, text: string) {
  const entry: LogLine = { ts: localTimeStr(), level, text };
  allLogs.push(entry);
  const trimmed = allLogs.length > MAX_LOG_LINES;
  if (trimmed) {
    allLogs.shift();
  }

  const container = $('console-output');
  const query = ($<HTMLInputElement>('log-filter').value || '').trim().toLowerCase();
  if (query && !entry.text.toLowerCase().includes(query)) {
    return;
  }

  // Incremental DOM append (avoids rebuilding 600 nodes per log line during server boot)
  if (container.dataset.empty === '1') {
    container.innerHTML = '';
    container.dataset.empty = '0';
  }
  if (trimmed && container.firstChild) {
    container.removeChild(container.firstChild);
  }
  container.appendChild(makeLogRow(entry));
  container.scrollTop = container.scrollHeight;
}

function renderLogs() {
  const container = $('console-output');
  const query = ($<HTMLInputElement>('log-filter').value || '').trim().toLowerCase();
  const filtered = query
    ? allLogs.filter((l) => l.text.toLowerCase().includes(query))
    : allLogs;

  container.innerHTML = '';
  if (filtered.length === 0) {
    container.dataset.empty = '1';
    const empty = document.createElement('div');
    empty.className = 'log-line';
    empty.innerHTML = '<span class="log-ts">--:--:--</span><span class="log-info">No matching log lines.</span>';
    container.appendChild(empty);
    return;
  }

  container.dataset.empty = '0';
  const frag = document.createDocumentFragment();
  for (const line of filtered) {
    frag.appendChild(makeLogRow(line));
  }
  container.appendChild(frag);
  container.scrollTop = container.scrollHeight;
}

function renderMods() {
  if (!currentStatus) return;
  const tbody = $('mods-tbody');
  const query = ($<HTMLInputElement>('mod-search').value || '').trim().toLowerCase();

  let combined: ModEntry[] = [
    ...currentStatus.server_mods,
    ...currentStatus.client_mods,
  ];
  if (modFilter !== 'all') {
    combined = combined.filter((m) => m.kind === modFilter);
  }
  if (query) {
    combined = combined.filter((m) => m.name.toLowerCase().includes(query));
  }

  tbody.innerHTML = '';
  if (combined.length === 0) {
    const tr = document.createElement('tr');
    tr.innerHTML = '<td colspan="3" style="color: var(--text-muted); padding: 16px;">No mods match the current filter.</td>';
    tbody.appendChild(tr);
    return;
  }

  const frag = document.createDocumentFragment();
  for (const mod of combined) {
    const tr = document.createElement('tr');

    const tdName = document.createElement('td');
    tdName.textContent = mod.name;
    tdName.style.fontWeight = '600';

    const tdLayer = document.createElement('td');
    const tag = document.createElement('span');
    tag.className = `layer-tag layer-tag--${mod.kind}`;
    tag.textContent = mod.kind;
    tdLayer.appendChild(tag);

    const tdPath = document.createElement('td');
    tdPath.className = 'mono';
    tdPath.style.color = 'var(--text-muted)';
    tdPath.style.fontSize = '11px';
    tdPath.textContent = mod.kind === 'server' ? 'SPT_Runtime/user/mods' : 'BepInEx/plugins';

    tr.append(tdName, tdLayer, tdPath);
    frag.appendChild(tr);
  }
  tbody.appendChild(frag);
}

function applyStatus(st: AppStatus) {
  currentStatus = st;

  // Server badge & button
  const srvBadge = $('srv-badge');
  const btnSrv = $('btn-server');
  const btnSrvLabel = $('btn-server-label');

  if (st.server_online) {
    srvBadge.textContent = 'ONLINE :6969';
    srvBadge.className = 'badge badge--ok';
    btnSrv.className = 'btn btn--danger';
    btnSrvLabel.textContent = 'Stop Server';
  } else if (st.server_starting) {
    srvBadge.textContent = 'STARTING';
    srvBadge.className = 'badge badge--warn';
    btnSrv.className = 'btn btn--surface';
    btnSrvLabel.textContent = 'Starting...';
  } else {
    srvBadge.textContent = 'OFFLINE';
    srvBadge.className = 'badge badge--danger';
    btnSrv.className = 'btn btn--surface';
    btnSrvLabel.textContent = 'Start Server';
  }

  // BSG Launcher badge: CLOSED is red (offline), RUNNING is amber warning
  const bsgBadge = $('bsg-badge');
  if (st.bsg_running) {
    bsgBadge.textContent = 'RUNNING';
    bsgBadge.className = 'badge badge--warn';
  } else {
    bsgBadge.textContent = 'CLOSED';
    bsgBadge.className = 'badge badge--danger';
  }

  const totalMods = st.server_mods.length + st.client_mods.length;
  $('kv-mods').textContent = `${st.server_mods.length} srv / ${st.client_mods.length} cli`;
  $('mods-count-badge').textContent = String(totalMods);

  const clientEl = $('kv-client');
  const pauseLabel = $('btn-pause-label');
  if (st.client_paused) {
    clientEl.textContent = 'PAUSED';
    clientEl.style.color = 'var(--accent)';
    pauseLabel.textContent = 'Resume Raid';
  } else if (st.client_running) {
    clientEl.textContent = 'RUNNING';
    clientEl.style.color = 'var(--ok)';
    pauseLabel.textContent = 'Pause Raid';
  } else {
    clientEl.textContent = 'Idle';
    clientEl.style.color = 'var(--text-secondary)';
    pauseLabel.textContent = 'Pause Raid';
  }

  $('kv-proton').textContent = st.proton_version;
  $('kv-disk').textContent = `${st.free_gb.toFixed(1)} GB`;
  const pathEl = $('kv-path');
  pathEl.textContent = st.spt_dir;
  pathEl.title = st.spt_dir;

  const sptInput = $<HTMLInputElement>('input-spt-dir');
  if (document.activeElement !== sptInput && sptInput.value === '') {
    sptInput.value = st.spt_dir;
  }

  if (activeTab === 'mods') {
    renderMods();
  }
}

async function refreshStatus(force = false) {
  try {
    const st = await invoke<AppStatus>('get_status', { force });
    applyStatus(st);
  } catch (err) {
    appendLog('error', `Status check failed: ${err}`);
  }
}

function switchTab(name: string) {
  activeTab = name;
  document.querySelectorAll('.tab').forEach((el) => {
    el.classList.toggle('active', el.getAttribute('data-tab') === name);
  });
  document.querySelectorAll('.tab-panel').forEach((el) => {
    el.classList.toggle('active', el.id === `panel-${name}`);
  });
  $('console-tools').style.display = name === 'console' ? 'flex' : 'none';
  if (name === 'mods') {
    renderMods();
  } else if (name === 'settings') {
    loadLauncherSettings();
  }
}

async function loadLauncherSettings() {
  try {
    const s = await invoke<LauncherSettingsDto>('get_launcher_settings');
    const isLinux = (currentStatus?.os || 'Linux') === 'Linux';
    $('linux-runtime-group').style.display = isLinux ? 'grid' : 'none';
    $('toggle-gamemode-wrap').style.display = isLinux ? 'flex' : 'none';

    const sel = $<HTMLSelectElement>('select-proton');
    sel.innerHTML = '';
    const options = [...s.available_protons];
    if (s.proton_version && !options.includes(s.proton_version)) {
      options.unshift(s.proton_version);
    }
    if (options.length === 0) {
      const opt = document.createElement('option');
      opt.value = '';
      opt.textContent = 'No Proton detected';
      sel.appendChild(opt);
    } else {
      for (const fullPath of options) {
        const opt = document.createElement('option');
        opt.value = fullPath;
        const label = fullPath.split('/').pop() || fullPath;
        opt.textContent = label;
        opt.selected = fullPath === s.proton_version;
        sel.appendChild(opt);
      }
    }

    $<HTMLInputElement>('input-launch-env').value = s.launch_settings;
    $<HTMLInputElement>('input-prefix-path').value = s.prefix_path;
    $<HTMLInputElement>('input-umu-path').value = s.umu_path;
    $<HTMLInputElement>('chk-gamemode').checked = s.game_mode;
    $<HTMLInputElement>('chk-clear-cache').checked = s.clear_cache_on_launch;
    $<HTMLInputElement>('chk-minimize').checked = s.minimize_on_launch;
    $<HTMLInputElement>('chk-close-on-start').checked = s.close_on_game_start;
    $<HTMLInputElement>('chk-auto-connect').checked = s.auto_connect_last_profile;
  } catch (err) {
    appendLog('error', `Failed to load launcher settings: ${err}`);
  }
}

async function handlePlay() {
  setToast('Launching SPT Server and SPT Launcher...');
  try {
    await invoke('play_spt');
    await refreshStatus();
  } catch (err) {
    setToast(String(err));
  }
}

async function handleToggleServer() {
  if (!currentStatus) return;
  try {
    if (currentStatus.server_online || currentStatus.server_starting) {
      setToast('Stopping SPT Server...');
      await invoke('stop_server');
    } else {
      setToast('Starting SPT Server...');
      await invoke('start_server');
    }
    await refreshStatus();
  } catch (err) {
    setToast(String(err));
  }
}

async function handlePauseRaid() {
  try {
    const paused = await invoke<boolean>('toggle_pause_raid');
    setToast(paused ? 'Raid paused (SIGSTOP).' : 'Raid resumed.');
    await refreshStatus();
  } catch (err) {
    setToast(String(err));
  }
}

async function handleOpenTcf() {
  try {
    await invoke('open_tcf_mod_manager');
    setToast('Opened TCF Mod Manager.');
  } catch (err) {
    setToast(String(err));
  }
}

async function handleOpenFolder() {
  try {
    await invoke('open_spt_folder');
    setToast('Opened SPT directory.');
  } catch (err) {
    setToast(String(err));
  }
}

async function handleOpenBsg() {
  try {
    await invoke('open_bsg_launcher');
    setToast('Opened BSG Launcher.');
  } catch (err) {
    setToast(String(err));
  }
}

async function handleLoadLatestLog() {
  try {
    const lines = await invoke<string[]>('read_latest_log');
    allLogs = lines.map((text) => ({ ts: 'FILE', level: 'info', text }));
    renderLogs();
    setToast(`Loaded ${lines.length} lines from latest server log.`);
  } catch (err) {
    setToast(String(err));
  }
}

function wireEvents() {
  $('btn-play').addEventListener('click', handlePlay);
  $('btn-server').addEventListener('click', handleToggleServer);
  $('btn-pause').addEventListener('click', handlePauseRaid);
  $('btn-mods-tab').addEventListener('click', () => switchTab('mods'));
  $('btn-folder').addEventListener('click', handleOpenFolder);
  $('btn-bsg').addEventListener('click', handleOpenBsg);
  $('btn-refresh').addEventListener('click', () => {
    refreshStatus(true);
    setToast('Status refreshed.');
  });

  $('btn-load-log').addEventListener('click', handleLoadLatestLog);
  $('btn-clear-log').addEventListener('click', () => {
    allLogs = [];
    renderLogs();
    setToast('Console cleared.');
  });
  $('btn-copy-log').addEventListener('click', async () => {
    const text = allLogs.map((l) => `[${l.ts}] ${l.text}`).join('\n');
    await navigator.clipboard.writeText(text);
    setToast('Copied console log to clipboard.');
  });

  $('log-filter').addEventListener('input', renderLogs);
  $('mod-search').addEventListener('input', renderMods);

  document.querySelectorAll('.tab').forEach((btn) => {
    btn.addEventListener('click', () => {
      const tab = btn.getAttribute('data-tab');
      if (tab) switchTab(tab);
    });
  });

  document.querySelectorAll('.seg-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      modFilter = (btn.getAttribute('data-mod-filter') as 'all' | 'server' | 'client') || 'all';
      document.querySelectorAll('.seg-btn').forEach((b) => b.classList.remove('active'));
      btn.classList.add('active');
      renderMods();
    });
  });

  $('settings-form').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const input = $<HTMLInputElement>('input-spt-dir');
    const feedback = $('settings-feedback');
    try {
      const st = await invoke<AppStatus>('set_spt_dir', { sptDir: input.value });
      applyStatus(st);
      feedback.textContent = `Saved SPT path: ${st.spt_dir}`;
      feedback.className = 'field-hint field-hint--ok';
      setToast('Saved SPT installation directory.');
    } catch (err) {
      feedback.textContent = String(err);
      feedback.className = 'field-hint field-hint--error';
    }
  });

  $('launcher-settings-form').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const feedback = $('launcher-settings-feedback');
    const payload: LauncherSettingsDto = {
      exists: true,
      prefix_path: $<HTMLInputElement>('input-prefix-path').value,
      umu_path: $<HTMLInputElement>('input-umu-path').value,
      launch_settings: $<HTMLInputElement>('input-launch-env').value,
      proton_version: $<HTMLSelectElement>('select-proton').value,
      available_protons: [],
      game_mode: $<HTMLInputElement>('chk-gamemode').checked,
      clear_cache_on_launch: $<HTMLInputElement>('chk-clear-cache').checked,
      minimize_on_launch: $<HTMLInputElement>('chk-minimize').checked,
      close_on_game_start: $<HTMLInputElement>('chk-close-on-start').checked,
      auto_connect_last_profile: $<HTMLInputElement>('chk-auto-connect').checked,
    };
    try {
      await invoke<LauncherSettingsDto>('save_launcher_settings', { settings: payload });
      await refreshStatus(true);
      feedback.textContent = 'Saved LauncherSettings.json.';
      feedback.className = 'field-hint field-hint--ok';
      setToast('Saved SPT Launcher settings.');
    } catch (err) {
      feedback.textContent = String(err);
      feedback.className = 'field-hint field-hint--error';
    }
  });

  const openSub = (kind: string, label: string) => async () => {
    try {
      await invoke('open_subpath', { kind });
      setToast(`Opened ${label}.`);
    } catch (err) {
      setToast(String(err));
    }
  };

  $('btn-open-bepinex-cfg').addEventListener('click', openSub('bepinex_config', 'BepInEx Configs'));
  $('btn-open-bepinex-log').addEventListener('click', openSub('bepinex_log', 'BepInEx Log'));
  $('btn-open-server-logs').addEventListener('click', openSub('server_logs', 'Server Logs'));
  $('btn-open-client-mods').addEventListener('click', openSub('mods_client', 'Client Plugins'));
  $('btn-open-server-mods').addEventListener('click', openSub('mods_server', 'Server Mods'));

  $('btn-clear-cache').addEventListener('click', async () => {
    try {
      const count = await invoke<number>('clear_spt_cache');
      setToast(`Cleared ${count} item(s) from SPT cache.`);
    } catch (err) {
      setToast(String(err));
    }
  });

  // Global keyboard shortcuts (ignored while typing in an input)
  window.addEventListener('keydown', (e) => {
    const tag = (e.target as HTMLElement | null)?.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA') return;
    if (e.ctrlKey || e.metaKey || e.altKey) return;

    switch (e.key.toLowerCase()) {
      case '1':
        handlePlay();
        break;
      case '2':
        handleToggleServer();
        break;
      case '3':
        switchTab('mods');
        break;
      case '4':
        handleOpenFolder();
        break;
      case '5':
        handleOpenBsg();
        break;
      case 'p':
        handlePauseRaid();
        break;
      case 'r':
        refreshStatus();
        setToast('Status refreshed.');
        break;
      case 'c':
        allLogs = [];
        renderLogs();
        setToast('Console cleared.');
        break;
    }
  });
}

async function bootstrap() {
  wireEvents();
  appendLog('info', 'SPT 5.0 Control Panel ready. Press 1 to start Server and open SPT Launcher.');

  await listen<LogLine>('server-log', (event) => {
    appendLog(event.payload.level, event.payload.text);
  });

  const tickClock = () => {
    $('clock').textContent = localTimeStr();
  };
  tickClock();
  setInterval(tickClock, 1000);

  await refreshStatus();
  setInterval(refreshStatus, 2500);
}

bootstrap();
