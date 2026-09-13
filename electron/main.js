/**
 * TerraSentinel Electron Desktop App
 *
 * Boots the bundled Python backend on a loopback port, then loads the
 * FastAPI-served frontend. The renderer is locked down: no Node integration,
 * context isolation + sandbox on, navigation restricted to the local backend,
 * and all external links handed to the OS browser.
 */
const { app, BrowserWindow, ipcMain, shell, session } = require('electron');
const path = require('path');
const fs = require('fs');
const crypto = require('crypto');
const http = require('http');
const { spawn } = require('child_process');

let mainWindow = null;
let backendProcess = null;

const BACKEND_PORT = 8000;
const BACKEND_HOST = '127.0.0.1';
const BACKEND_URL = `http://${BACKEND_HOST}:${BACKEND_PORT}`;

// Origins the app window is allowed to navigate to. Anything else is either
// blocked or opened in the user's default browser.
const ALLOWED_ORIGINS = new Set([
  BACKEND_URL,
  `http://localhost:${BACKEND_PORT}`,
]);

/**
 * The backend refuses to start without JWT_SECRET. A packaged desktop app has
 * no .env, so generate a strong per-installation secret once and persist it in
 * the OS user-data directory (never in the app bundle).
 */
function getOrCreateJwtSecret() {
  const secretFile = path.join(app.getPath('userData'), 'jwt-secret');
  try {
    const existing = fs.readFileSync(secretFile, 'utf8').trim();
    if (existing.length >= 32) return existing;
  } catch {
    /* first run — fall through and create one */
  }
  const secret = crypto.randomBytes(48).toString('hex');
  try {
    fs.writeFileSync(secretFile, secret, { mode: 0o600 });
  } catch (err) {
    console.warn('[TerraSentinel] Could not persist JWT secret:', err.message);
  }
  return secret;
}

/**
 * Keep the SQLite database in the writable user-data directory. The install
 * directory (Program Files / /opt) is read-only for normal users, so a DB next
 * to the bundled backend would fail to open.
 */
function getDatabaseUrl() {
  const dbFile = path.join(app.getPath('userData'), 'geoshield.db');
  return `sqlite:///${dbFile.split(path.sep).join('/')}`;
}

/**
 * Generate and persist per-installation demo passwords.
 *
 * The packaged desktop app ships with demo logins enabled (so it works offline
 * out of the box), but we must NEVER fall back to the well-known defaults
 * (admin123 / field123 / …) that config.py uses when DEMO_*_PASSWORD env vars
 * are absent. Instead, each installation generates strong random passwords on
 * first launch and persists them in the OS user-data directory.
 */
const DEMO_ACCOUNTS = [
  { env: 'DEMO_ADMIN_PASSWORD', email: 'admin@geoshield.gov.in', label: 'Admin' },
  { env: 'DEMO_FIELD_PASSWORD', email: 'field@geoshield.gov.in', label: 'Field Officer' },
  { env: 'DEMO_DISTRICT_PASSWORD', email: 'district@geoshield.gov.in', label: 'District Admin' },
  { env: 'DEMO_CITIZEN_PASSWORD', email: 'citizen@geoshield.gov.in', label: 'Citizen' },
];

function getOrCreateDemoPasswords() {
  const pwFile = path.join(app.getPath('userData'), 'demo-passwords.json');
  const generated = {};
  try {
    if (fs.existsSync(pwFile)) {
      const saved = JSON.parse(fs.readFileSync(pwFile, 'utf8'));
      for (const acct of DEMO_ACCOUNTS) {
        // Accept an env override, otherwise reuse the persisted value.
        if (process.env[acct.env]) {
          generated[acct.env] = process.env[acct.env];
        } else if (saved[acct.env] && saved[acct.env].length >= 12) {
          generated[acct.env] = saved[acct.env];
        }
      }
    }
  } catch {
    /* corrupt/missing file — regenerate below */
  }

  let changed = false;
  for (const acct of DEMO_ACCOUNTS) {
    if (!generated[acct.env]) {
      // 24 random bytes → 48 hex chars, plenty of entropy for a local demo.
      generated[acct.env] = crypto.randomBytes(24).toString('hex');
      changed = true;
    }
  }

  if (changed) {
    try {
      fs.writeFileSync(pwFile, JSON.stringify(generated, null, 2), { mode: 0o600 });
    } catch (err) {
      console.warn('[TerraSentinel] Could not persist demo passwords:', err.message);
    }
  }

  return generated;
}

function hardenSession() {
  // Deny every renderer permission request except desktop notifications.
  session.defaultSession.setPermissionRequestHandler((_wc, permission, callback) => {
    callback(permission === 'notifications');
  });
  session.defaultSession.setPermissionCheckHandler((_wc, permission) => {
    return permission === 'notifications';
  });
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: 1024,
    minHeight: 700,
    backgroundColor: '#0a0f1a',
    title: 'TerraSentinel — Landslide Risk Intelligence & Monitoring',
    icon: path.join(__dirname, '..', 'branding', 'team_logo.ico'),
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      nodeIntegration: false,
      contextIsolation: true,
      sandbox: true,
      webSecurity: true,
      allowRunningInsecureContent: false,
      spellcheck: false,
    },
    titleBarStyle: 'hiddenInset',
    show: false,
  });

  const { webContents } = mainWindow;

  // Never let the renderer spawn popups. External links open in the real browser.
  webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith('http://') || url.startsWith('https://')) {
      shell.openExternal(url);
    }
    return { action: 'deny' };
  });

  // Block in-window navigation away from the local backend.
  webContents.on('will-navigate', (event, url) => {
    let origin;
    try {
      const parsed = new URL(url);
      origin = `${parsed.protocol}//${parsed.host}`;
    } catch {
      event.preventDefault();
      return;
    }
    if (!ALLOWED_ORIGINS.has(origin)) {
      event.preventDefault();
      shell.openExternal(url);
    }
  });

  // The app has no legitimate use for <webview>.
  webContents.on('will-attach-webview', (event) => {
    event.preventDefault();
  });

  webContents.on('render-process-gone', (_event, details) => {
    console.error('[TerraSentinel] Renderer process gone:', details.reason);
  });

  // Wait for backend to start, then load frontend
  mainWindow.loadURL(BACKEND_URL);

  mainWindow.once('ready-to-show', () => {
    mainWindow.show();
  });

  mainWindow.on('closed', () => {
    mainWindow = null;
  });
}

/**
 * Where the Python backend lives.
 *
 * Packaged builds ship it under `resources/` (extraResources) because a child
 * process cannot use a directory inside app.asar as its working directory.
 */
function resolveBackendDir() {
  if (app.isPackaged) {
    return path.join(process.resourcesPath, 'backend');
  }
  return path.join(__dirname, '..', 'backend');
}

function startBackend() {
  const backendDir = resolveBackendDir();
  const pythonCmd = process.platform === 'win32' ? 'python' : 'python3';

  console.log('[TerraSentinel] Starting backend...');
  // Each installation gets unique demo credentials (never the well-known
  // defaults). If the user explicitly sets ENABLE_DEMO_USERS=false we respect it.
  const demoPasswords = getOrCreateDemoPasswords();
  backendProcess = spawn(pythonCmd, [
    '-m', 'uvicorn', 'app.main:app',
    '--host', BACKEND_HOST,
    '--port', String(BACKEND_PORT),
  ], {
    cwd: backendDir,
    stdio: 'pipe',
    env: {
      ...process.env,
      JWT_SECRET: process.env.JWT_SECRET || getOrCreateJwtSecret(),
      DATABASE_URL: process.env.DATABASE_URL || getDatabaseUrl(),
      // Desktop builds ship the offline demo dataset, so demo logins are on.
      // Pass per-install strong passwords so config.py never falls back to
      // the insecure well-known defaults.
      ENABLE_DEMO_USERS: process.env.ENABLE_DEMO_USERS || 'true',
      ...demoPasswords,
    },
  });

  backendProcess.stdout.on('data', (data) => {
    console.log(`[Backend] ${data.toString().trim()}`);
  });

  backendProcess.stderr.on('data', (data) => {
    console.log(`[Backend] ${data.toString().trim()}`);
  });

  backendProcess.on('error', (err) => {
    console.error('[TerraSentinel] Failed to spawn backend:', err.message);
  });

  backendProcess.on('close', (code) => {
    console.log(`[TerraSentinel] Backend exited with code ${code}`);
  });
}

function stopBackend() {
  if (backendProcess) {
    console.log('[TerraSentinel] Stopping backend...');
    backendProcess.kill();
    backendProcess = null;
  }
}

// Wait for backend to be ready
function waitForBackend(retries = 30, delay = 1000) {
  return new Promise((resolve, reject) => {
    let attempts = 0;

    const check = () => {
      attempts++;
      const req = http.get(`${BACKEND_URL}/api/health`, (res) => {
        res.resume();
        if (res.statusCode === 200) {
          console.log('[TerraSentinel] Backend ready!');
          resolve();
        } else {
          retry();
        }
      });

      req.on('error', () => retry());
      req.setTimeout(500, () => { req.destroy(); retry(); });
    };

    const retry = () => {
      if (attempts >= retries) {
        reject(new Error('Backend failed to start'));
      } else {
        setTimeout(check, delay);
      }
    };

    check();
  });
}

/**
 * IPC handlers. The preload script exposes these to the renderer, so they must
 * exist here or the window controls silently do nothing.
 */
function registerIpcHandlers() {
  ipcMain.handle('get-app-version', () => app.getVersion());

  // Expose the per-installation demo credentials so the login screen can show
  // them (only when ENABLE_DEMO_USERS is effectively on). Never expose the
  // JWT secret or any other secrets.
  ipcMain.handle('get-demo-credentials', () => {
    if (process.env.ENABLE_DEMO_USERS === 'false') return { enabled: false };
    const passwords = getOrCreateDemoPasswords();
    return {
      enabled: true,
      credentials: DEMO_ACCOUNTS.map((acct) => ({
        email: acct.email,
        label: acct.label,
        password: passwords[acct.env] || '',
      })),
    };
  });

  ipcMain.on('window-minimize', (event) => {
    BrowserWindow.fromWebContents(event.sender)?.minimize();
  });

  ipcMain.on('window-maximize', (event) => {
    const win = BrowserWindow.fromWebContents(event.sender);
    if (!win) return;
    if (win.isMaximized()) win.unmaximize();
    else win.maximize();
  });

  ipcMain.on('window-close', (event) => {
    BrowserWindow.fromWebContents(event.sender)?.close();
  });
}

// Only one instance may own the backend port.
const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.focus();
    }
  });

  app.whenReady().then(async () => {
    hardenSession();
    registerIpcHandlers();
    startBackend();

    try {
      await waitForBackend();
    } catch (err) {
      console.error('[TerraSentinel] Backend failed to start:', err.message);
    }

    createWindow();
  });

  app.on('window-all-closed', () => {
    stopBackend();
    if (process.platform !== 'darwin') {
      app.quit();
    }
  });

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });

  app.on('before-quit', () => {
    stopBackend();
  });
}
