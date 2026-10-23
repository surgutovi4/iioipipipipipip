/**
 * Eternity Driver Station 2.0 // Modern Minimalist Client & Camera Controller
 * Clean operator UI with Live Robot Camera Feed, Web Audio API, and Gamepad API.
 */

(function () {
  'use strict';

  // State
  const state = {
    connected: false,
    pingMs: 0,
    phase: 0, // 0: IDLE, 1: AUTO_READY, 2: AUTO_RUN, 3: TELEOP_READY, 4: TELEOP_RUN
    timerSeconds: 0,
    timerMaxSeconds: 30,
    timerInterval: null,
    robotIp: '10.42.0.1',
    robotPort: 65432,
    cameraUrl: 'http://10.42.0.1:8080/?action=stream',
    activeView: 'camera', // 'camera' | 'telemetry' | 'split'
    crosshairVisible: true,
    cameraOnline: false,
    soundEnabled: true,
    autoscroll: true,
    logOffset: 0,
    logFilter: 'all',
    rawLogs: [],
    isStandaloneMode: false,
    controllers: {
      driver1: null,
      driver2: null
    }
  };

  // DOM Elements
  const el = {
    connPill: document.getElementById('conn-pill'),
    connText: document.getElementById('conn-text'),
    connPing: document.getElementById('conn-ping'),
    modeBadge: document.getElementById('mode-badge'),
    phaseSteps: document.querySelectorAll('.phase-step'),
    
    // Master Button & E-STOP
    masterBtn: document.getElementById('master-action-btn'),
    masterIcon: document.getElementById('master-btn-icon'),
    masterLabel: document.getElementById('master-btn-label'),
    masterHint: document.getElementById('master-btn-hint'),
    btnEstop: document.getElementById('btn-estop'),
    matchStatusBadge: document.getElementById('match-status-badge'),

    // Selectors
    selectAuto: document.getElementById('select-auto'),
    selectTeleop: document.getElementById('select-teleop'),
    progSourceBadge: document.getElementById('prog-source-badge'),

    // Controllers
    d1Card: document.getElementById('driver1-card'),
    d1Name: document.getElementById('d1-name'),
    d1StatusBadge: document.getElementById('d1-status-badge'),
    d2Card: document.getElementById('driver2-card'),
    d2Name: document.getElementById('d2-name'),
    d2StatusBadge: document.getElementById('d2-status-badge'),
    controllersCountBadge: document.getElementById('controllers-count-badge'),

    // View Navigation Tabs & Panes
    viewerTabs: document.querySelectorAll('.viewer-tab'),
    viewerPanesWrap: document.getElementById('viewer-panes-wrap'),
    paneCamera: document.getElementById('pane-camera'),
    paneTelemetry: document.getElementById('pane-telemetry'),
    btnCameraViewToggle: document.getElementById('btn-camera-view-toggle'),

    // Camera Stream Elements
    cameraStreamImg: document.getElementById('camera-stream-img'),
    cameraPlaceholder: document.getElementById('camera-placeholder'),
    camCurrentUrlDisplay: document.getElementById('cam-current-url-display'),
    btnCamRetryStream: document.getElementById('btn-cam-retry-stream'),
    btnCamOpenSettings: document.getElementById('btn-cam-open-settings'),
    cameraCrosshairs: document.getElementById('camera-crosshairs'),
    camLiveIndicator: document.getElementById('cam-live-indicator'),
    camStatusDot: document.getElementById('cam-status-dot'),
    btnToggleCrosshair: document.getElementById('btn-toggle-crosshair'),
    btnCamFullscreen: document.getElementById('btn-cam-fullscreen'),
    btnCamRefresh: document.getElementById('btn-cam-refresh'),
    btnCamSnapshot: document.getElementById('btn-cam-snapshot'),
    btnCamUrlToggle: document.getElementById('btn-cam-url-toggle'),
    camUrlPopover: document.getElementById('cam-url-popover'),
    camUrlInput: document.getElementById('cam-url-input'),
    btnSaveCamUrl: document.getElementById('btn-save-cam-url'),
    presetPills: document.querySelectorAll('.preset-pill'),

    // Terminal Elements
    terminalContent: document.getElementById('terminal-content'),
    terminalViewport: document.getElementById('terminal-viewport'),
    logCountBadge: document.getElementById('log-count-badge'),
    btnAutoscroll: document.getElementById('btn-autoscroll'),
    btnCopyLogs: document.getElementById('btn-copy-logs'),
    btnClearLogs: document.getElementById('btn-clear-logs'),
    filterPills: document.querySelectorAll('.filter-pill'),
    commandForm: document.getElementById('command-form'),
    commandInput: document.getElementById('command-input'),
    cmdPills: document.querySelectorAll('.cmd-pill'),

    // Header Tools
    btnSoundToggle: document.getElementById('btn-sound-toggle'),
    soundIconPath: document.getElementById('sound-icon-path'),
    btnRefresh: document.getElementById('btn-refresh'),
    btnNetworkModal: document.getElementById('btn-network-modal'),
    btnBluetoothModal: document.getElementById('btn-bluetooth-modal'),
    btnFullscreen: document.getElementById('btn-fullscreen'),

    // Modals
    modalNetwork: document.getElementById('modal-network'),
    cfgRobotIp: document.getElementById('cfg-robot-ip'),
    cfgRobotPort: document.getElementById('cfg-robot-port'),
    cfgCameraUrl: document.getElementById('cfg-camera-url'),
    btnSaveNetwork: document.getElementById('btn-save-network'),
    btnTestConnection: document.getElementById('btn-test-connection'),
    netTestResult: document.getElementById('net-test-result'),

    modalBluetooth: document.getElementById('modal-bluetooth'),
    btMacInput: document.getElementById('bt-mac-input'),
    btnBtPairMac: document.getElementById('btn-bt-pair-mac'),
    btnBtScan: document.getElementById('btn-bt-scan'),
    btDevicesList: document.getElementById('bt-devices-list'),
    btStatusBar: document.getElementById('bt-status-bar'),
    btnCalibrateHelper: document.getElementById('btn-calibrate-helper'),

    // Status bar
    barTargetIp: document.getElementById('bar-target-ip'),
    barMatchPhase: document.getElementById('bar-match-phase')
  };

  /* ==========================================================================
     AUDIO SYNTHESIZER (Web Audio API)
     ========================================================================== */
  let audioCtx = null;

  function initAudio() {
    if (!audioCtx) {
      const AudioContext = window.AudioContext || window.webkitAudioContext;
      if (AudioContext) {
        audioCtx = new AudioContext();
      }
    }
    if (audioCtx && audioCtx.state === 'suspended') {
      audioCtx.resume();
    }
  }

  function playTone(freq, durationMs, type = 'sine', volume = 0.12) {
    if (!state.soundEnabled) return;
    try {
      initAudio();
      if (!audioCtx) return;
      const osc = audioCtx.createOscillator();
      const gain = audioCtx.createGain();

      osc.type = type;
      osc.frequency.setValueAtTime(freq, audioCtx.currentTime);

      gain.gain.setValueAtTime(volume, audioCtx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.0001, audioCtx.currentTime + (durationMs / 1000));

      osc.connect(gain);
      gain.connect(audioCtx.destination);

      osc.start();
      osc.stop(audioCtx.currentTime + (durationMs / 1000));
    } catch (e) {
      console.warn('Audio error:', e);
    }
  }

  const sfx = {
    click: () => playTone(600, 30, 'triangle', 0.08),
    ready: () => {
      playTone(880, 100, 'sine', 0.12);
      setTimeout(() => playTone(1320, 150, 'sine', 0.12), 90);
    },
    start: () => playTone(1400, 250, 'square', 0.15),
    warn: () => playTone(1500, 500, 'sawtooth', 0.18),
    timeOver: () => playTone(600, 700, 'square', 0.2),
    estop: () => playTone(450, 450, 'sawtooth', 0.25)
  };

  /* ==========================================================================
     CAMERA ENGINE & STREAM CONTROLLER
     ========================================================================== */
  function initCamera() {
    const savedUrl = localStorage.getItem('eternity_camera_url');
    if (savedUrl) {
      state.cameraUrl = savedUrl;
    }
    el.camUrlInput.value = state.cameraUrl;
    el.cfgCameraUrl.value = state.cameraUrl;
    el.camCurrentUrlDisplay.textContent = state.cameraUrl;

    reloadCameraStream();
  }

  function reloadCameraStream() {
    const url = state.cameraUrl.trim();
    el.camCurrentUrlDisplay.textContent = url;

    // Reset view to placeholder while checking
    el.cameraStreamImg.classList.add('hidden');
    el.cameraStreamImg.src = '';
    el.cameraPlaceholder.classList.remove('hidden');
    el.cameraCrosshairs.classList.add('hidden');
    setCameraOnlineState(false);

    if (!url) return;

    // Create non-visible tester to verify stream works before displaying img
    const testImg = new Image();
    const cacheBuster = url.includes('?') ? `&_t=${Date.now()}` : `?_t=${Date.now()}`;
    testImg.src = url + cacheBuster;

    testImg.onload = () => {
      // Live stream is answering!
      el.cameraStreamImg.src = testImg.src;
      el.cameraStreamImg.classList.remove('hidden');
      el.cameraPlaceholder.classList.add('hidden');
      if (state.crosshairVisible) {
        el.cameraCrosshairs.classList.remove('hidden');
      }
      setCameraOnlineState(true);
    };

    testImg.onerror = () => {
      // Stream failed or offline -> keep clean placeholder
      el.cameraStreamImg.classList.add('hidden');
      el.cameraPlaceholder.classList.remove('hidden');
      el.cameraCrosshairs.classList.add('hidden');
      setCameraOnlineState(false);
    };
  }

  function setCameraOnlineState(online) {
    state.cameraOnline = online;
    if (online) {
      el.camLiveIndicator.className = 'cam-badge live';
      el.camLiveIndicator.textContent = '● LIVE';
      el.camStatusDot.className = 'tab-status-dot live';
    } else {
      el.camLiveIndicator.className = 'cam-badge offline';
      el.camLiveIndicator.textContent = '○ ОФФЛАЙН';
      el.camStatusDot.className = 'tab-status-dot offline';
    }
  }

  function takeSnapshot() {
    sfx.click();
    if (el.cameraStreamImg.classList.contains('hidden') || !el.cameraStreamImg.naturalWidth) {
      appendLog('> Камера не подключена для снимка.', 'warn');
      return;
    }

    try {
      const canvas = document.createElement('canvas');
      canvas.width = el.cameraStreamImg.naturalWidth;
      canvas.height = el.cameraStreamImg.naturalHeight;
      const ctx = canvas.getContext('2d');
      ctx.drawImage(el.cameraStreamImg, 0, 0);

      const link = document.createElement('a');
      link.download = `robot_cam_${Date.now()}.png`;
      link.href = canvas.toDataURL('image/png');
      link.click();
      appendLog('> Снимок с камеры сохранен в Загрузки.', 'sys');
    } catch (e) {
      appendLog(`> Ошибка сохранения снимка (CORS): ${e.message}`, 'error');
    }
  }

  /* ==========================================================================
     VIEW NAVIGATION (TABS: CAMERA / TELEMETRY / SPLIT)
     ========================================================================== */
  function switchView(viewName) {
    state.activeView = viewName;

    el.viewerTabs.forEach(tab => {
      tab.classList.toggle('active', tab.getAttribute('data-view') === viewName);
    });

    if (viewName === 'camera') {
      el.viewerPanesWrap.className = 'viewer-panes-wrap mode-camera';
      el.paneCamera.classList.add('active');
      el.paneTelemetry.classList.remove('active');
      el.logCountBadge.classList.add('hidden');
    } else if (viewName === 'telemetry') {
      el.viewerPanesWrap.className = 'viewer-panes-wrap mode-telemetry';
      el.paneCamera.classList.remove('active');
      el.paneTelemetry.classList.add('active');
      el.logCountBadge.classList.remove('hidden');
    } else if (viewName === 'split') {
      el.viewerPanesWrap.className = 'viewer-panes-wrap mode-split';
      el.paneCamera.classList.add('active');
      el.paneTelemetry.classList.add('active');
      el.logCountBadge.classList.remove('hidden');
    }
  }

  /* ==========================================================================
     TERMINAL / LOGGING SYSTEM
     ========================================================================== */
  function getTimestamp() {
    const now = new Date();
    return `[${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}:${String(now.getSeconds()).padStart(2, '0')}]`;
  }

  function appendLog(text, level = 'info') {
    if (!text) return;
    const lines = text.split('\n');
    lines.forEach(line => {
      if (!line.trim() && lines.length > 1) return;
      
      let parsedLevel = level;
      if (line.includes('[ERROR]') || line.includes('ERR_') || line.includes('Ошибка')) {
        parsedLevel = 'error';
      } else if (line.includes('[WARN]') || line.includes('ВНИМАНИЕ')) {
        parsedLevel = 'warn';
      } else if (line.includes('[INIT]') || line.includes('[START]') || line.includes('🏁')) {
        parsedLevel = 'sys';
      } else if (line.includes('Ответ робота') || line.includes('ROBOT')) {
        parsedLevel = 'robot';
      }

      state.rawLogs.push({
        time: getTimestamp(),
        text: line,
        level: parsedLevel
      });
    });

    renderLogs();
  }

  function renderLogs() {
    const filter = state.logFilter;
    const filtered = state.rawLogs.filter(item => {
      if (filter === 'all') return true;
      if (filter === 'robot') return item.level === 'robot' || item.level === 'sys';
      if (filter === 'error') return item.level === 'error' || item.level === 'warn';
      return true;
    });

    let html = '';
    filtered.forEach(item => {
      const cls = `log-${item.level}`;
      html += `<span class="log-line ${cls}"><span class="log-time">${item.time}</span> ${escapeHtml(item.text)}</span>\n`;
    });

    el.terminalContent.innerHTML = html;
    el.logCountBadge.textContent = `${state.rawLogs.length} строк`;

    if (state.autoscroll) {
      el.terminalViewport.scrollTop = el.terminalViewport.scrollHeight;
    }
  }

  function escapeHtml(str) {
    return str.replace(/&/g, '&amp;')
              .replace(/</g, '&lt;')
              .replace(/>/g, '&gt;');
  }

  function clearLogs() {
    state.rawLogs = [];
    renderLogs();
    if (!state.isStandaloneMode) {
      fetch('/api/clear_logs', { method: 'POST' }).catch(() => {});
    }
  }

  /* ==========================================================================
     PHASE & BUTTON CONTROLLER
     ========================================================================== */
  const PHASES = {
    0: {
      name: 'IDLE',
      label: 'ГОТОВ?',
      hint: 'ИНИЦИАЛИЗАЦИЯ',
      cls: 'phase-idle',
      timerText: '00:00',
      phaseText: 'РЕЖИМ ОЖИДАНИЯ',
      iconSvg: `<svg class="svg-master-icon" viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>`
    },
    1: {
      name: 'AUTO_READY',
      label: 'СТАРТ АВТОНОМ',
      hint: 'ПЕРИОД 30 СЕК',
      cls: 'phase-auto-ready',
      timerText: '00:30',
      phaseText: 'АВТОНОМ ГОТОВ',
      iconSvg: `<svg class="svg-master-icon" viewBox="0 0 24 24"><polygon points="6 3 20 12 6 21 6 3" fill="currentColor"/></svg>`
    },
    2: {
      name: 'AUTO_RUN',
      label: 'СТОП АВТОНОМ',
      hint: 'ОСТАНОВИТЬ',
      cls: 'phase-running',
      phaseText: 'АВТОНОМНЫЙ ПЕРИОД',
      iconSvg: `<svg class="svg-master-icon" viewBox="0 0 24 24"><rect x="5" y="5" width="14" height="14" rx="2" fill="currentColor"/></svg>`
    },
    3: {
      name: 'TELEOP_READY',
      label: 'СТАРТ TELEOP',
      hint: 'ПЕРИОД 120 СЕК',
      cls: 'phase-teleop-ready',
      timerText: '02:00',
      phaseText: 'TELEOP ГОТОВ',
      iconSvg: `<svg class="svg-master-icon" viewBox="0 0 24 24"><polygon points="6 3 20 12 6 21 6 3" fill="currentColor"/></svg>`
    },
    4: {
      name: 'TELEOP_RUN',
      label: 'СТОП МАТЧ',
      hint: 'ОСТАНОВИТЬ МАТЧ',
      cls: 'phase-running',
      phaseText: 'УПРАВЛЯЕМЫЙ ПЕРИОД',
      iconSvg: `<svg class="svg-master-icon" viewBox="0 0 24 24"><rect x="5" y="5" width="14" height="14" rx="2" fill="currentColor"/></svg>`
    }
  };

  function setPhase(p) {
    state.phase = p;
    const cfg = PHASES[p] || PHASES[0];

    el.masterBtn.className = `master-circular-btn ${cfg.cls}`;
    el.masterIcon.innerHTML = cfg.iconSvg;
    el.masterLabel.textContent = cfg.label;
    el.masterHint.textContent = cfg.hint;
    if (el.matchStatusBadge) {
      el.matchStatusBadge.textContent = cfg.name;
    }
    el.barMatchPhase.textContent = `${cfg.name} (${p})`;

    el.phaseSteps.forEach(step => {
      const stepPhase = parseInt(step.getAttribute('data-phase'), 10);
      if (p === 0 && stepPhase === 0) {
        step.classList.add('active');
      } else if (p >= 1 && p <= 2 && stepPhase === 1) {
        step.classList.add('active');
      } else if (p >= 3 && stepPhase === 3) {
        step.classList.add('active');
      } else {
        step.classList.remove('active');
      }
    });
  }

  function handleMasterButtonClick() {
    initAudio();
    sfx.click();

    const autoFile = el.selectAuto.value;
    const teleopFile = el.selectTeleop.value;
    const hasAuto = autoFile && autoFile !== '[Нет]';

    if (state.phase === 0) {
      const target = hasAuto ? autoFile : teleopFile;
      if (!target || target === '[Нет]') {
        alert('Выберите программу для запуска!');
        return;
      }

      sfx.ready();
      appendLog(`> [INIT] Подготовка программы: ${target}...`, 'sys');

      sendApiAction('INIT', { auto_file: autoFile, teleop_file: teleopFile }, () => {
        if (state.isStandaloneMode) {
          setPhase(hasAuto ? 1 : 3);
          appendLog(`> Ответ робота: OK (Программа ${target} инициализирована)`, 'robot');
        }
      });

    } else if (state.phase === 1) {
      sfx.start();
      appendLog('> [START] СТАРТ АВТОНОМНОГО ПЕРИОДА (30 сек)!', 'sys');
      sendApiAction('START_AUTO', {}, () => {
        setPhase(2);
        startTimer(30);
      });

    } else if (state.phase === 2) {
      sfx.click();
      appendLog('> [STOP] Автоном остановлен оператором.', 'sys');
      sendApiAction('STOP_AUTO', {}, () => {
        transitionToTeleop();
      });

    } else if (state.phase === 3) {
      sfx.start();
      appendLog('> [START] СТАРТ TELEOP ПЕРИОДА (120 сек)!', 'sys');
      sendApiAction('START_TELEOP', {}, () => {
        setPhase(4);
        startTimer(120);
      });

    } else if (state.phase === 4) {
      emergencyStop();
    }
  }

  function transitionToTeleop() {
    sfx.ready();
    const teleopFile = el.selectTeleop.value;
    if (teleopFile && teleopFile !== '[Нет]') {
      appendLog(`\n> 🏁 АВТОНОМ ЗАВЕРШЕН! Подготовка TeleOp (${teleopFile})...\n`, 'sys');
      setPhase(3);
      startTimer(120, false);
    } else {
      appendLog(`\n> 🏁 АВТОНОМ ЗАВЕРШЕН!\n`, 'sys');
      setPhase(0);
    }
  }

  function emergencyStop() {
    initAudio();
    sfx.estop();
    stopTimer();
    appendLog('> 🛑 [STOP] ПОЛНАЯ АВАРИЙНАЯ ОСТАНОВКА РОБОТА!', 'error');
    setPhase(0);

    sendApiAction('ESTOP', {}, () => {
      if (state.isStandaloneMode) {
        appendLog('> Ответ робота: OK (Все моторы обесточены)', 'robot');
      }
    });
  }

  /* ==========================================================================
     MATCH TIMER ENGINE
     ========================================================================== */
  function updateTimerDisplay(sec) {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    const formatted = `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;

    if (el.matchStatusBadge) {
      if (sec > 0 && (state.phase === 2 || state.phase === 4)) {
        el.matchStatusBadge.textContent = `${PHASES[state.phase]?.name} (${formatted})`;
      } else {
        el.matchStatusBadge.textContent = PHASES[state.phase]?.name || 'IDLE';
      }
    }
    el.barMatchPhase.textContent = `${PHASES[state.phase]?.name} (${formatted})`;
  }

  function startTimer(seconds, running = true) {
    stopTimer();
    state.timerSeconds = seconds;
    state.timerMaxSeconds = seconds;
    updateTimerDisplay(seconds);

    if (!running) return;

    state.timerInterval = setInterval(() => {
      if (state.timerSeconds > 0) {
        state.timerSeconds--;
        updateTimerDisplay(state.timerSeconds);

        if (state.timerSeconds === 30 && state.phase === 2) {
          sfx.warn();
        } else if (state.timerSeconds === 20 && state.phase === 4) {
          sfx.warn();
          appendLog('> 🔔 ВНИМАНИЕ: ЭНДШПИЛЬ (Осталось 20 секунд)!', 'warn');
        }
      } else {
        stopTimer();
        sfx.timeOver();
        appendLog('> 🛑 ВРЕМЯ МАТЧА ИСТЕКЛО!', 'sys');

        if (state.phase === 2) {
          transitionToTeleop();
        } else if (state.phase === 4) {
          setPhase(0);
        }
      }
    }, 1000);
  }

  function stopTimer() {
    if (state.timerInterval) {
      clearInterval(state.timerInterval);
      state.timerInterval = null;
    }
  }

  /* ==========================================================================
     BACKEND & HTTP API BRIDGE
     ========================================================================== */
  function sendApiAction(action, data = {}, callback) {
    if (state.isStandaloneMode) {
      if (callback) callback({ status: 'ok' });
      return;
    }

    fetch('/api/action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action, ...data })
    })
    .then(r => r.json())
    .then(res => {
      if (callback) callback(res);
    })
    .catch(() => {
      if (callback) callback({ status: 'error' });
    });
  }

  function checkServerConnection() {
    fetch('/api/status')
      .then(r => r.json())
      .then(data => {
        state.isStandaloneMode = false;
        el.modeBadge.innerHTML = '<span class="mode-tag">LIVE</span>';

        updateConnectionUI(data.connected, data.ping_ms, data.robot_ip, data.port);

        if (data.camera_url && data.camera_url !== state.cameraUrl) {
          state.cameraUrl = data.camera_url;
          el.camUrlInput.value = state.cameraUrl;
          el.cfgCameraUrl.value = state.cameraUrl;
        }

        if (data.phase !== undefined && data.phase !== state.phase) {
          setPhase(data.phase);
        }

        if (data.timer_running && !state.timerInterval) {
          startTimer(data.timer_seconds, true);
        }
      })
      .catch(() => {
        enableStandaloneMode();
      });
  }

  function enableStandaloneMode() {
    state.isStandaloneMode = true;
    el.modeBadge.innerHTML = '<span class="mode-tag" style="color: #a855f7;">ДЕМО</span>';
    updateConnectionUI(true, 3, '10.42.0.1 (SIM)', 65432);
  }

  function updateConnectionUI(connected, ping, ip, port) {
    state.connected = connected;
    state.pingMs = ping;
    state.robotIp = ip || state.robotIp;
    state.robotPort = port || state.robotPort;

    el.barTargetIp.textContent = `${state.robotIp}:${state.robotPort}`;

    if (connected) {
      el.connPill.className = 'status-pill status-connected';
      el.connText.textContent = `СВЯЗЬ АКТИВНА | ${state.robotIp}`;
      el.connPing.textContent = `${ping} ms`;
    } else {
      el.connPill.className = 'status-pill status-disconnected';
      el.connText.textContent = `НЕТ СВЯЗИ | ${state.robotIp}`;
      el.connPing.textContent = 'Ожидание...';
    }
  }

  function fetchServerLogs() {
    if (state.isStandaloneMode) return;
    fetch(`/api/logs?offset=${state.logOffset}`)
      .then(r => r.json())
      .then(data => {
        if (data.logs && data.logs.length > 0) {
          appendLog(data.logs);
        }
        state.logOffset = data.offset;
      })
      .catch(() => {});
  }

  function loadProgramsList() {
    if (state.isStandaloneMode) return;
    fetch('/api/programs')
      .then(r => r.json())
      .then(data => {
        if (data.auto_programs && data.auto_programs.length) {
          el.selectAuto.innerHTML = data.auto_programs.map(p => `<option value="${p}">${p}</option>`).join('');
        }
        if (data.teleop_programs && data.teleop_programs.length) {
          el.selectTeleop.innerHTML = data.teleop_programs.map(p => `<option value="${p}">${p}</option>`).join('');
        }
        el.progSourceBadge.textContent = data.source === 'robot' ? 'С РОБОТА' : 'ЛОКАЛЬНО';
      })
      .catch(() => {});
  }

  /* ==========================================================================
     GAMEPAD API INTEGRATION
     ========================================================================== */
  function pollGamepads() {
    if (!navigator.getGamepads) return;
    const gamepads = navigator.getGamepads();
    let connectedCount = 0;

    let gp1 = null;
    let gp2 = null;

    for (let i = 0; i < gamepads.length; i++) {
      const gp = gamepads[i];
      if (gp && gp.connected) {
        connectedCount++;
        // Start (9) + A (0)
        if (gp.buttons[9]?.pressed && gp.buttons[0]?.pressed) {
          state.controllers.driver1 = gp.index;
          sfx.ready();
          appendLog(`> 🎮 Driver 1 назначен на [${gp.id}]`, 'sys');
        }
        // Start (9) + B (1)
        if (gp.buttons[9]?.pressed && gp.buttons[1]?.pressed) {
          state.controllers.driver2 = gp.index;
          sfx.ready();
          appendLog(`> 🎮 Driver 2 назначен на [${gp.id}]`, 'sys');
        }

        if (state.controllers.driver1 === gp.index) gp1 = gp;
        if (state.controllers.driver2 === gp.index) gp2 = gp;
      }
    }

    if (!gp1 && gamepads[0] && gamepads[0].connected) gp1 = gamepads[0];
    if (!gp2 && gamepads[1] && gamepads[1].connected) gp2 = gamepads[1];

    el.controllersCountBadge.textContent = `${connectedCount} ПОДКЛЮЧЕНО`;

    if (gp1) {
      el.d1Card.classList.add('connected');
      el.d1Name.textContent = gp1.id.substring(0, 22);
      el.d1StatusBadge.className = 'slot-status online';
      el.d1StatusBadge.textContent = 'ONLINE';
    } else {
      el.d1Card.classList.remove('connected');
      el.d1Name.textContent = 'Ожидание геймпада...';
      el.d1StatusBadge.className = 'slot-status offline';
      el.d1StatusBadge.textContent = 'НЕТ СВЯЗИ';
    }

    if (gp2) {
      el.d2Card.classList.add('connected');
      el.d2Name.textContent = gp2.id.substring(0, 22);
      el.d2StatusBadge.className = 'slot-status online';
      el.d2StatusBadge.textContent = 'ONLINE';
    } else {
      el.d2Card.classList.remove('connected');
      el.d2Name.textContent = 'Ожидание геймпада...';
      el.d2StatusBadge.className = 'slot-status offline';
      el.d2StatusBadge.textContent = 'НЕТ СВЯЗИ';
    }
  }

  /* ==========================================================================
     MODALS & UTILITIES
     ========================================================================== */
  function openModal(modal) {
    initAudio();
    sfx.click();
    modal.classList.remove('hidden');
  }

  function closeModal(modal) {
    sfx.click();
    modal.classList.add('hidden');
  }

  function toggleFullscreen() {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen().catch(() => {});
    } else {
      document.exitFullscreen().catch(() => {});
    }
  }

  function toggleSound() {
    state.soundEnabled = !state.soundEnabled;
    if (state.soundEnabled) {
      sfx.click();
      el.btnSoundToggle.classList.add('active');
      el.soundIconPath.setAttribute('d', 'M11 5L6 9H2v6h4l5 4V5zM15.54 8.46a5 5 0 0 1 0 7.07M19.07 4.93a10 10 0 0 1 0 14.14');
    } else {
      el.btnSoundToggle.classList.remove('active');
      el.soundIconPath.setAttribute('d', 'M11 5L6 9H2v6h4l5 4V5zM23 9l-6 6M17 9l6 6');
    }
  }

  function sendCustomCommand(cmd) {
    if (!cmd) return;
    appendLog(`> [CMD] ${cmd}`, 'sys');

    if (state.isStandaloneMode) {
      setTimeout(() => {
        appendLog(`> Ответ робота: OK (${cmd} выполнен в демо-режиме)`, 'robot');
      }, 60);
      return;
    }

    fetch('/api/command', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ command: cmd })
    })
    .then(r => r.json())
    .then(data => {
      appendLog(`> Ответ робота: ${data.response}`, 'robot');
    })
    .catch(err => {
      appendLog(`> Ошибка отправки команды: ${err}`, 'error');
    });
  }

  /* ==========================================================================
     EVENT LISTENERS & BINDINGS
     ========================================================================== */
  function initEvents() {
    // Master Button
    el.masterBtn.addEventListener('click', handleMasterButtonClick);
    el.btnEstop.addEventListener('click', emergencyStop);

    // View Navigation Tabs
    el.viewerTabs.forEach(tab => {
      tab.addEventListener('click', () => {
        sfx.click();
        const v = tab.getAttribute('data-view');
        if (v) switchView(v);
      });
    });

    // Header Quick Camera Toggle
    el.btnCameraViewToggle.addEventListener('click', () => {
      sfx.click();
      if (state.activeView === 'camera') {
        switchView('telemetry');
      } else {
        switchView('camera');
      }
    });

    // Camera Controls
    el.btnToggleCrosshair.addEventListener('click', () => {
      sfx.click();
      state.crosshairVisible = !state.crosshairVisible;
      el.cameraCrosshairs.classList.toggle('hidden', !state.crosshairVisible);
      el.btnToggleCrosshair.classList.toggle('active', state.crosshairVisible);
    });

    el.btnCamFullscreen.addEventListener('click', () => {
      sfx.click();
      const container = document.querySelector('.camera-stream-container');
      if (container) {
        if (!document.fullscreenElement) {
          container.requestFullscreen().catch(() => {});
        } else {
          document.exitFullscreen().catch(() => {});
        }
      }
    });

    el.btnCamRefresh.addEventListener('click', () => {
      sfx.click();
      appendLog('> Переподключение видеопотока камеры...', 'sys');
      reloadCameraStream();
    });

    if (el.btnCamRetryStream) {
      el.btnCamRetryStream.addEventListener('click', () => {
        sfx.click();
        appendLog('> Повторная попытка подключения к камере...', 'sys');
        reloadCameraStream();
      });
    }

    if (el.btnCamOpenSettings) {
      el.btnCamOpenSettings.addEventListener('click', () => {
        sfx.click();
        el.camUrlPopover.classList.remove('hidden');
      });
    }

    el.btnCamSnapshot.addEventListener('click', takeSnapshot);

    el.btnCamUrlToggle.addEventListener('click', () => {
      sfx.click();
      el.camUrlPopover.classList.toggle('hidden');
    });

    el.btnSaveCamUrl.addEventListener('click', () => {
      const url = el.camUrlInput.value.trim();
      if (url) {
        state.cameraUrl = url;
        localStorage.setItem('eternity_camera_url', url);
        el.cfgCameraUrl.value = url;
        el.camUrlPopover.classList.add('hidden');
        appendLog(`> URL камеры обновлен: ${url}`, 'sys');
        reloadCameraStream();

        if (!state.isStandaloneMode) {
          fetch('/api/config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ camera_url: url })
          }).catch(() => {});
        }
      }
    });

    el.presetPills.forEach(pill => {
      pill.addEventListener('click', () => {
        const u = pill.getAttribute('data-url');
        if (u) {
          el.camUrlInput.value = u;
          el.btnSaveCamUrl.click();
        }
      });
    });

    // Header Actions
    el.btnRefresh.addEventListener('click', () => {
      sfx.click();
      appendLog('> Обновление программ с робота...', 'sys');
      loadProgramsList();
    });

    el.btnFullscreen.addEventListener('click', toggleFullscreen);
    el.btnSoundToggle.addEventListener('click', toggleSound);

    // Modals
    el.btnNetworkModal.addEventListener('click', () => {
      el.cfgRobotIp.value = state.robotIp;
      el.cfgRobotPort.value = state.robotPort;
      el.cfgCameraUrl.value = state.cameraUrl;
      el.netTestResult.className = 'net-test-badge hidden';
      openModal(el.modalNetwork);
    });

    el.btnBluetoothModal.addEventListener('click', () => {
      openModal(el.modalBluetooth);
    });

    document.querySelectorAll('.modal-close-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const modalId = btn.getAttribute('data-close');
        if (modalId) closeModal(document.getElementById(modalId));
      });
    });

    // Network Modal Actions
    el.btnTestConnection.addEventListener('click', () => {
      sfx.click();
      el.netTestResult.className = 'net-test-badge';
      el.netTestResult.innerHTML = '<span class="net-test-icon">⏳</span><span>Проверка связи...</span>';

      if (state.isStandaloneMode) {
        setTimeout(() => {
          el.netTestResult.className = 'net-test-badge success';
          el.netTestResult.innerHTML = '<span class="net-test-icon">●</span><span>Связь отличная (3 ms). Демо-режим.</span>';
        }, 200);
        return;
      }

      fetch('/api/status')
        .then(r => r.json())
        .then(data => {
          if (data.connected) {
            el.netTestResult.className = 'net-test-badge success';
            el.netTestResult.innerHTML = `<span class="net-test-icon">●</span><span>Связь установлена! Пинг: ${data.ping_ms} ms</span>`;
          } else {
            el.netTestResult.className = 'net-test-badge error';
            el.netTestResult.innerHTML = `<span class="net-test-icon">○</span><span>Робот не отвечает на ${state.robotIp}:${state.robotPort}</span>`;
          }
        })
        .catch(() => {
          el.netTestResult.className = 'net-test-badge error';
          el.netTestResult.innerHTML = '<span>Сервер Driver Station недоступен</span>';
        });
    });

    el.btnSaveNetwork.addEventListener('click', () => {
      const ip = el.cfgRobotIp.value.trim();
      const port = parseInt(el.cfgRobotPort.value.trim(), 10);
      const camUrl = el.cfgCameraUrl.value.trim();

      if (!ip || isNaN(port)) {
        alert('Введите корректный IP и порт!');
        return;
      }

      sfx.click();
      state.cameraUrl = camUrl || state.cameraUrl;
      localStorage.setItem('eternity_camera_url', state.cameraUrl);
      el.camUrlInput.value = state.cameraUrl;

      if (!state.isStandaloneMode) {
        fetch('/api/config', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ robot_ip: ip, port, camera_url: state.cameraUrl })
        });
      }

      updateConnectionUI(state.connected, state.pingMs, ip, port);
      appendLog(`> Конфигурация сохранена: ${ip}:${port}, Камера: ${state.cameraUrl}`, 'sys');
      closeModal(el.modalNetwork);
      reloadCameraStream();
    });

    // Bluetooth Modal Actions
    el.btnBtScan.addEventListener('click', () => {
      sfx.click();
      el.btStatusBar.textContent = 'Сканирование Bluetooth эфира на роботе...';
      el.btDevicesList.innerHTML = '<tr><td colspan="4" class="table-empty">⏳ Сканирование Bluetooth эфира (4 сек)...</td></tr>';

      if (state.isStandaloneMode) {
        setTimeout(() => {
          el.btDevicesList.innerHTML = `
            <tr>
              <td class="font-mono">E4:17:D8:1A:92:4F</td>
              <td><strong>Xbox Wireless Controller</strong></td>
              <td><span class="slot-status online">Доступен</span></td>
              <td><button class="pill-btn pill-btn-primary pill-btn-sm btn-pair-item" data-mac="E4:17:D8:1A:92:4F">Подключить</button></td>
            </tr>
          `;
          el.btStatusBar.textContent = 'Сканирование завершено.';
          attachPairListeners();
        }, 1000);
        return;
      }

      fetch('/api/command', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ command: 'BT_SCAN', timeout: 8.0 })
      })
      .then(r => r.json())
      .then(data => {
        const res = data.response || '';
        if (res && res !== 'ERR_CONN' && res !== 'EMPTY') {
          let rows = '';
          res.trim().split('\n').forEach(line => {
            if (line.includes('|')) {
              const [mac, name] = line.split('|');
              rows += `
                <tr>
                  <td class="font-mono">${mac}</td>
                  <td><strong>${name}</strong></td>
                  <td><span class="slot-status online">В сети</span></td>
                  <td><button class="pill-btn pill-btn-primary pill-btn-sm btn-pair-item" data-mac="${mac}">Подключить</button></td>
                </tr>
              `;
            }
          });
          el.btDevicesList.innerHTML = rows || '<tr><td colspan="4" class="table-empty">Устройства не обнаружены</td></tr>';
          el.btStatusBar.textContent = 'Сканирование завершено.';
          attachPairListeners();
        } else {
          el.btDevicesList.innerHTML = '<tr><td colspan="4" class="table-empty">Устройства не обнаружены</td></tr>';
          el.btStatusBar.textContent = 'Устройства не обнаружены.';
        }
      });
    });

    function attachPairListeners() {
      document.querySelectorAll('.btn-pair-item').forEach(b => {
        b.addEventListener('click', () => {
          const mac = b.getAttribute('data-mac');
          if (mac) {
            el.btMacInput.value = mac;
            el.btnBtPairMac.click();
          }
        });
      });
    }

    el.btnBtPairMac.addEventListener('click', () => {
      const mac = el.btMacInput.value.trim();
      if (!mac || mac === 'AA:BB:CC:DD:EE:FF') {
        alert('Укажите корректный MAC-адрес геймпада!');
        return;
      }
      sfx.click();
      el.btStatusBar.textContent = `Сопряжение с ${mac}...`;

      if (state.isStandaloneMode) {
        setTimeout(() => {
          el.btStatusBar.textContent = `Успешно сопряжен: ${mac}`;
          appendLog(`> Bluetooth геймпад ${mac} успешно сопряжен!`, 'sys');
        }, 600);
        return;
      }

      fetch('/api/command', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ command: `BT_PAIR:${mac}`, timeout: 30.0 })
      })
      .then(r => r.json())
      .then(data => {
        if (data.response && data.response.includes('OK')) {
          el.btStatusBar.textContent = `Успешно сопряжен: ${mac}`;
          appendLog(`> Bluetooth геймпад ${mac} успешно сопряжен!`, 'sys');
        } else {
          el.btStatusBar.textContent = `Ошибка подключения: ${data.response}`;
        }
      });
    });

    el.btnCalibrateHelper.addEventListener('click', () => {
      sfx.click();
      appendLog('> Запуск калибровки контроллеров (lib/calibrate.py)...', 'sys');
      sendCustomCommand('CALIBRATE');
    });

    // Terminal Tools
    el.btnAutoscroll.addEventListener('click', () => {
      state.autoscroll = !state.autoscroll;
      el.btnAutoscroll.classList.toggle('active', state.autoscroll);
    });

    el.btnClearLogs.addEventListener('click', () => {
      sfx.click();
      clearLogs();
    });

    el.btnCopyLogs.addEventListener('click', () => {
      sfx.click();
      const text = state.rawLogs.map(l => `${l.time} ${l.text}`).join('\n');
      navigator.clipboard.writeText(text).then(() => {
        appendLog('> Логи скопированы в буфер.', 'sys');
      });
    });

    el.filterPills.forEach(pill => {
      pill.addEventListener('click', () => {
        el.filterPills.forEach(p => p.classList.remove('active'));
        pill.classList.add('active');
        state.logFilter = pill.getAttribute('data-filter') || 'all';
        renderLogs();
      });
    });

    // Command Form
    el.commandForm.addEventListener('submit', (e) => {
      e.preventDefault();
      const val = el.commandInput.value.trim();
      if (val) {
        sendCustomCommand(val);
        el.commandInput.value = '';
      }
    });

    el.cmdPills.forEach(pill => {
      pill.addEventListener('click', () => {
        const cmd = pill.getAttribute('data-cmd');
        if (cmd) sendCustomCommand(cmd);
      });
    });

    // Hotkeys
    window.addEventListener('keydown', (e) => {
      if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') return;

      if (e.code === 'Space') {
        e.preventDefault();
        handleMasterButtonClick();
      } else if (e.code === 'Escape') {
        e.preventDefault();
        emergencyStop();
      } else if (e.code === 'KeyC') {
        // Toggle view
        e.preventDefault();
        if (state.activeView === 'camera') switchView('telemetry');
        else if (state.activeView === 'telemetry') switchView('split');
        else switchView('camera');
      } else if (e.code === 'KeyX') {
        // Toggle crosshair
        e.preventDefault();
        el.btnToggleCrosshair.click();
      } else if (e.code === 'F11') {
        e.preventDefault();
        toggleFullscreen();
      }
    });
  }

  /* ==========================================================================
     STARTUP
     ========================================================================== */
  function init() {
    setPhase(0);
    initEvents();
    initCamera();

    checkServerConnection();
    loadProgramsList();

    setInterval(checkServerConnection, 1500);
    setInterval(fetchServerLogs, 250);
    setInterval(pollGamepads, 120);

    appendLog('> Eternity Driver Station 2.0 готова.', 'sys');
    appendLog('> Нажмите круглую кнопку "ГОТОВ?" или Space для старта.', 'info');
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

})();
