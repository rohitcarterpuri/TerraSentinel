import { HashRouter as Router, Routes, Route, NavLink, useNavigate } from 'react-router-dom';
import { useState, useEffect, createContext, useContext, lazy, Suspense } from 'react';
import { t, setLanguage, getCurrentLanguage, Language, languages } from './i18n/translations';
import { loginAPI, setStoredToken, clearStoredToken, getStoredToken, getAlertStats, getServerUrl, setServerUrl, isElectronApp, isMobileApp } from './services/api';
import ErrorBoundary from './components/ErrorBoundary';
import MobileFAB from './components/MobileFAB';

// Route-level code splitting: each page ships in its own chunk, so the initial
// bundle only contains the login screen + shell. Leaflet/Recharts (heavy) load
// on demand only when the user opens the relevant page.
const Dashboard = lazy(() => import('./pages/Dashboard'));
const RiskMap = lazy(() => import('./pages/RiskMap'));
const Alerts = lazy(() => import('./pages/Alerts'));
const Reports = lazy(() => import('./pages/Reports'));
const StationDetail = lazy(() => import('./pages/StationDetail'));
const Simulator = lazy(() => import('./pages/Simulator'));
const SatelliteData = lazy(() => import('./pages/SatelliteData'));
const DemoFlow = lazy(() => import('./pages/DemoFlow'));
const FloodData = lazy(() => import('./pages/FloodData'));
const Stations = lazy(() => import('./pages/Stations'));

import {
  LayoutDashboard, Map, AlertTriangle, FileText, Globe, Shield, Radio,
  ChevronLeft, Clock, LogOut, User, Bell,
  Zap, Satellite, Rocket, Waves,
} from 'lucide-react';

interface AuthContextType {
  isLoggedIn: boolean;
  user: { name: string; role: string } | null;
  login: (name: string, role: string) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextType>({
  isLoggedIn: false,
  user: null,
  login: () => {},
  logout: () => {},
});

export const useAuth = () => useContext(AuthContext);

function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const isNativeApp = isElectronApp() || isMobileApp();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [apiUrl, setApiUrl] = useState('');
  const [serverInput, setServerInput] = useState('');
  const [needsServer, setNeedsServer] = useState(false);
  // Per-installation demo credentials in Electron (never exposed on web builds).
  const [electronCreds, setElectronCreds] = useState<{ email: string; label: string; password: string }[] | null>(null);

  useEffect(() => {
    // Browser deployments are same-origin; only Electron/mobile builds need
    // a manually configured backend URL.
    const defaultUrl = '/api';
    const saved = getServerUrl();
    const currentUrl = saved && isNativeApp ? `${saved}/api` : defaultUrl;
    setApiUrl(currentUrl);
    setServerInput(saved || '');
    setNeedsServer(isNativeApp && (!saved || saved.length < 5));
  }, [isNativeApp]);

  // In Electron desktop builds, fetch the per-installation demo credentials so
  // the user can log in without knowing the random passwords generated at
  // first launch. This IPC call is only available in Electron; the browser
  // never sees these credentials.
  useEffect(() => {
    const fetchElectronCreds = async () => {
      try {
        const api = (window as any).electronAPI;
        if (!api?.getDemoCredentials) return;
        const result = await api.getDemoCredentials();
        if (result?.enabled && Array.isArray(result.credentials)) {
          setElectronCreds(result.credentials);
        }
      } catch {
        // Electron IPC unavailable — silently ignore.
      }
    };
    fetchElectronCreds();
  }, []);

  const saveServerUrl = () => {
    const raw = serverInput.trim();
    if (!raw) return;
    let url = raw.replace(/^https?:\/\//, '').replace(/\/+$/, '');
    // Always ensure port is present — prevents double-port bugs later
    if (!url.includes(':')) url += ':8000';
    localStorage.setItem('geoshield_server_url', url);
    const newApiUrl = `http://${url}/api`;
    setApiUrl(newApiUrl);
    setNeedsServer(false);
    setError('');
  };

  const clearServerUrl = () => {
    if (!isNativeApp) return;
    localStorage.removeItem('geoshield_server_url');
    setServerInput('');
    setApiUrl('/api');
    setNeedsServer(true);
    setError('Server URL cleared. Please enter a new one above.');
  };

  const detectServer = async () => {
    setLoading(true);
    setError('');
    const candidates = [
      'localhost:8000',
      '127.0.0.1:8000',
      '10.0.2.2:8000',
    ];
    
    for (const candidate of candidates) {
      try {
        const testUrl = `http://${candidate}/api/health`;
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), 1500);
        const res = await fetch(testUrl, { signal: controller.signal, mode: 'cors' });
        clearTimeout(timeoutId);
        if (res.ok) {
          setServerInput(candidate);
          saveServerUrl();
          setError(`Connected to server at ${candidate}`);
          setLoading(false);
          return;
        }
      } catch {
        // try next
      }
    }
    
    setError('Auto-detect failed. Please enter server IP manually below.');
    setLoading(false);
  };

  const handleLogin = async (e?: React.FormEvent) => {
    e?.preventDefault();
    setLoading(true);
    setError('');
    if (!email || !password) {
      setError(t('enterCredentials'));
      setLoading(false);
      return;
    }
    try {
      const res = await loginAPI(email, password);
      setStoredToken(res.data.token);
      login(res.data.user.name, res.data.user.role);
      navigate('/');
    } catch (err: any) {
      const status = err.response?.status;
      const detail = err.response?.data?.detail;
      const currentApiUrl = isNativeApp && getServerUrl()
        ? `http://${getServerUrl()}/api`
        : '/api';
      const isNetworkError = !err.response && (
        status === 0 ||
        status === undefined ||
        err.code === 'ECONNREFUSED' ||
        err.code === 'ENOTFOUND' ||
        err.code === 'ERR_NETWORK' ||
        err.code === 'ECONNABORTED'
      );
      if (status === 401) {
        setError(detail || 'Invalid email or password');
      } else if (isNetworkError) {
        setError(isNativeApp
          ? `Cannot reach backend at ${currentApiUrl}. Check network or set Backend URL in Settings.`
          : 'Backend unavailable. Please try again or contact the administrator.');
      } else {
        setError(detail || `Login failed (HTTP ${status || 'error'})`);
      }
      console.error('Login error:', err);
      setLoading(false);
    }
  };

  // "Test Login" runs the exact same flow as submitting the form.
  const testConnection = () => handleLogin();

  // Helper: get clean base URL like http://10.5.66.80:8000
  const getBaseUrl = (): string => {
    if (!isElectronApp() && !isMobileApp()) return '';
    let host = getServerUrl();
    if (!host) return '';
    // Strip any protocol prefix
    host = host.replace(/^https?:\/\//, '').replace(/\/+$/, '');
    // Ensure port present
    if (!host.includes(':')) host += ':8000';
    return `http://${host}`;
  };

  // XMLHttpRequest bypasses WebView CORS restrictions that block fetch()
  const xhrFetch = (url: string, timeoutMs = 5000): Promise<{status: number; contentType: string; body: string}> => {
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => { xhr.abort(); reject(new Error('Timeout')); }, timeoutMs);
      const xhr = new XMLHttpRequest();
      xhr.open('GET', url, true);
      xhr.timeout = timeoutMs;
      xhr.onload = () => {
        clearTimeout(timer);
        resolve({ status: xhr.status, contentType: xhr.getResponseHeader('content-type') || 'unknown', body: xhr.responseText });
      };
      xhr.onerror = () => { clearTimeout(timer); reject(new Error('Network error')); };
      xhr.ontimeout = () => { clearTimeout(timer); reject(new Error('Timeout')); };
      xhr.send();
    });
  };

  const checkHealth = async () => {
    setLoading(true);
    setError('');
    const base = getBaseUrl();
    const endpoints = base
      ? [`${base}/health`, `${base}/api/health`]
      : ['/api/health'];
    if (!base && (isElectronApp() || isMobileApp())) {
      setError('❌ Enter server IP in Settings first (e.g. 192.168.1.5:8000)');
      setLoading(false);
      return;
    }
    for (const url of endpoints) {
      try {
        const result = await xhrFetch(url);
        if (result.status >= 200 && result.status < 300 && result.contentType.includes('application/json')) {
          setError(`✅ Backend reachable at ${url}! HTTP ${result.status}`);
          setLoading(false);
          return;
        }
      } catch {
        continue;
      }
    }
    setError(base
      ? `❌ Cannot reach backend at ${base}. Check phone is on same WiFi, no VPN, no AP isolation.`
      : '❌ Cannot reach the TerraSentinel backend at /api/health. Please try again or contact the administrator.');
    setLoading(false);
  };

  const testRaw = async () => {
    setLoading(true);
    setError('');
    const base = getBaseUrl();
    const endpoints = base
      ? [`${base}/health`, `${base}/api/health`]
      : ['/api/health'];
    if (!base && (isElectronApp() || isMobileApp())) {
      setError('❌ Enter server IP in Settings first (e.g. 192.168.1.5:8000)');
      setLoading(false);
      return;
    }
    const results: string[] = [];
    for (const url of endpoints) {
      try {
        const r = await xhrFetch(url);
        const isJson = r.contentType.includes('json');
        const icon = isJson ? '✅' : '⚠️';
        results.push(`${icon} ${url} → HTTP ${r.status} CT: ${r.contentType}\n   Body: ${r.body.slice(0, 150)}`);
      } catch (e: any) {
        results.push(`❌ ${url} → ${e.message || 'Network error'}`);
      }
    }
    const allJson = results.every(r => r.startsWith('✅'));
    const allFail = results.every(r => r.startsWith('❌'));
    const header = allJson ? '✅ All endpoints returning JSON!' : allFail ? '❌ Cannot reach any endpoint' : '⚠️ Mixed results — see details below';
    setError(`${header}\n\n${results.join('\n\n')}`);
    setLoading(false);
  };

  return (
    <div className="min-h-screen bg-dark-950 flex items-center justify-center p-4 selection:bg-violet-500/30">
      <div className="absolute inset-0 overflow-hidden">
        <div className="absolute top-1/4 left-[15%] w-[30rem] h-[30rem] bg-violet-600/10 rounded-full blur-3xl" />
        <div className="absolute bottom-1/4 right-[15%] w-[28rem] h-[28rem] bg-blue-600/10 rounded-full blur-3xl" />
      </div>
      <div className="relative w-full max-w-md">
        <div className="glass rounded-3xl p-7 sm:p-9 border border-slate-500/20 shadow-2xl shadow-black/30">
          <div className="text-center mb-8">
            <div className="mx-auto mb-4">
              <img src="/northstar-mark.svg" alt="TerraSentinel mark" className="w-20 h-20 mx-auto rounded-2xl shadow-lg shadow-violet-600/20" />
            </div>
            <div className="inline-flex items-center gap-2 text-[10px] font-semibold tracking-[0.18em] text-violet-300 uppercase mb-3"><span className="w-1.5 h-1.5 rounded-full bg-violet-400" /> Early warning platform</div>
            <h1 className="text-3xl font-bold text-white tracking-tight">TerraSentinel</h1>
            <p className="text-dark-400 text-sm mt-1">Intelligent landslide risk monitoring</p>
            <p className="text-dark-500 text-xs mt-0.5">North Eastern Region, India</p>
          </div>
          <form onSubmit={handleLogin} className="space-y-4">
            {isNativeApp && needsServer && (
              <div className="bg-amber-600/10 border border-amber-600/30 rounded-xl p-3">
                <p className="text-xs text-amber-400 font-medium">⚠️ Server URL not configured. Set it below before logging in.</p>
              </div>
            )}
            {error && (
              <p className="text-xs text-red-400 bg-red-600/10 border border-red-600/20 rounded-lg px-3 py-2">{error}</p>
            )}
            {isNativeApp && (
              <div className={`bg-dark-800/50 border rounded-xl p-3 space-y-2 ${needsServer ? 'border-amber-600/50' : 'border-dark-700'}`}>
                <div className="flex items-center justify-between">
                  <span className="text-[10px] text-dark-400 font-medium">🌐 Server Connection</span>
                  <span className="text-[10px] text-dark-500">API: {apiUrl}</span>
                </div>
                <input
                  type="text"
                  value={serverInput}
                  onChange={(e) => setServerInput(e.target.value)}
                  placeholder="e.g. 192.168.1.100:8000 or 10.0.2.2:8000"
                  className="w-full text-xs px-3 py-2 rounded-lg bg-dark-900 border border-dark-600 text-white placeholder-dark-500 focus:outline-none focus:border-green-600/50"
                />
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={saveServerUrl}
                    className="flex-1 py-1.5 rounded-lg bg-green-600/20 text-green-400 text-[11px] font-medium border border-green-600/30 hover:bg-green-600/30"
                  >
                    Save & Connect
                  </button>
                  <button
                    type="button"
                    onClick={detectServer}
                    disabled={loading}
                    className="flex-1 py-1.5 rounded-lg bg-blue-600/20 text-blue-400 text-[11px] font-medium border border-blue-600/30 hover:bg-blue-600/30 disabled:opacity-50"
                  >
                    Auto-detect
                  </button>
                  <button
                    type="button"
                    onClick={clearServerUrl}
                    className="px-3 py-1.5 rounded-lg bg-dark-700 text-dark-400 text-[11px] font-medium border border-dark-600 hover:text-red-400"
                  >
                    Clear
                  </button>
                </div>
                <p className="text-[10px] text-dark-500">
                  Emulator: <span className="text-green-400">10.0.2.2:8000</span> • Physical device: use your PC's LAN IP (e.g. <span className="text-green-400">192.168.1.100:8000</span>)
                </p>
              </div>
            )}
            <div>
              <label className="text-xs text-dark-400 mb-1 block">{t('emailLabel')}</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="admin@geoshield.gov.in"
                className="w-full px-4 py-3 rounded-xl bg-dark-800 border border-dark-700 text-white text-sm placeholder-dark-500 focus:outline-none focus:border-green-600/50 focus:ring-1 focus:ring-green-600/30 transition-all"
              />
            </div>
            <div>
              <label className="text-xs text-dark-400 mb-1 block">{t('passwordLabel')}</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={t('enterPasswordPlaceholder')}
                className="w-full px-4 py-3 rounded-xl bg-dark-800 border border-dark-700 text-white text-sm placeholder-dark-500 focus:outline-none focus:border-green-600/50 focus:ring-1 focus:ring-green-600/30 transition-all"
              />
            </div>
            <button
              type="submit"
              disabled={loading || (isNativeApp && needsServer)}
              className="w-full py-3 rounded-xl bg-gradient-to-r from-green-600 to-emerald-600 text-white font-medium text-sm hover:from-green-500 hover:to-emerald-500 transition-all disabled:opacity-50 flex items-center justify-center gap-2"
            >
              {loading ? (
                <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
              ) : (
                <>
                  <Shield className="w-4 h-4" />
                  {t('signInToGeoShield')}
                </>
              )}
            </button>
            {isNativeApp && needsServer && (
              <p className="text-[10px] text-amber-400 text-center">Configure server URL above to enable login</p>
            )}
            <div className="flex gap-2">
              <button
                type="button"
                onClick={testConnection}
                disabled={loading || (isNativeApp && needsServer)}
                className="flex-1 py-2 rounded-xl bg-dark-800 text-dark-300 text-xs font-medium border border-dark-700 hover:text-white hover:border-dark-600 transition-all disabled:opacity-50"
              >
                Test Login
              </button>
              <button
                type="button"
                onClick={checkHealth}
                disabled={loading}
                className="flex-1 py-2 rounded-xl bg-dark-800 text-dark-300 text-xs font-medium border border-dark-700 hover:text-white hover:border-dark-600 transition-all disabled:opacity-50"
              >
                Check Backend
              </button>
              <button
                type="button"
                onClick={testRaw}
                disabled={loading}
                className="flex-1 py-2 rounded-xl bg-dark-800 text-dark-300 text-xs font-medium border border-dark-700 hover:text-white hover:border-dark-600 transition-all disabled:opacity-50"
              >
                Raw Test
              </button>
            </div>
          </form>
          <div className="mt-6 pt-4 border-t border-dark-700">
            <p className="text-[10px] text-dark-500 text-center">
              {t('demoLoginHint')}
            </p>
          </div>
          {import.meta.env.DEV && (
            <div className="mt-4 grid grid-cols-2 gap-2">
              {[
                { email: 'admin@geoshield.gov.in', password: 'admin123', label: t('adminRole') },
                { email: 'field@geoshield.gov.in', password: 'field123', label: t('fieldOfficerRole') },
                { email: 'district@geoshield.gov.in', password: 'district123', label: t('districtAdminRole') },
                { email: 'citizen@geoshield.gov.in', password: 'demo123', label: t('citizenRole') },
              ].map((demo) => (
                <button
                  key={demo.email}
                  type="button"
                  onClick={() => { setEmail(demo.email); setPassword(demo.password); }}
                  className="text-xs text-dark-300 hover:text-green-400 px-3 py-2.5 rounded-lg bg-dark-800/50 border border-dark-700 hover:border-green-600/30 transition-all min-h-[44px]"
                >
                  {demo.label}
                </button>
              ))}
            </div>
          )}
          {electronCreds && electronCreds.length > 0 && (
            <div className="mt-4 space-y-1.5">
              <p className="text-[10px] text-dark-500 font-medium text-center">
                Desktop demo credentials (this installation):
              </p>
              {electronCreds.map((c) => (
                <button
                  key={c.email}
                  type="button"
                  onClick={() => { setEmail(c.email); setPassword(c.password); }}
                  className="w-full text-left text-[11px] text-dark-300 hover:text-green-400 px-3 py-2 rounded-lg bg-dark-800/50 border border-dark-700 hover:border-green-600/30 transition-all"
                  title={`${c.label}: ${c.email} / ${c.password}`}
                >
                  <span className="font-medium text-white">{c.label}:</span> {c.email}
                </button>
              ))}
              <p className="text-[10px] text-dark-600 text-center">
                Click a role to fill in its email & password, then sign in.
              </p>
            </div>
          )}
          <div className="mt-4 text-[10px] text-dark-500 text-center">
            API: {apiUrl}
          </div>
        </div>
      </div>
    </div>
  );
}

// Isolated 1 Hz clock. Keeping the tick inside this tiny leaf component means
// the header time updates every second WITHOUT re-rendering the sidebar or the
// active route (which used to re-render the whole page tree once per second).
function LiveClock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const clock = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(clock);
  }, []);
  return (
    <span className="text-[10px] text-dark-300 font-mono">
      {now.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: true })}
    </span>
  );
}

// Suspense fallback shown while a lazily-loaded route chunk is fetched.
function RouteFallback() {
  return (
    <div className="flex items-center justify-center h-full min-h-[60vh]">
      <div className="flex flex-col items-center gap-3">
        <div className="w-8 h-8 border-2 border-green-500 border-t-transparent rounded-full animate-spin" />
        <span className="text-xs text-dark-400">Loading…</span>
      </div>
    </div>
  );
}

// 404 fallback for unknown routes inside the authenticated shell.
function NotFound() {
  const navigate = useNavigate();
  return (
    <div className="flex items-center justify-center h-full min-h-[60vh]">
      <div className="text-center">
        <p className="text-5xl font-bold text-white mb-2">404</p>
        <p className="text-sm text-dark-400 mb-4">This page doesn’t exist.</p>
        <button
          onClick={() => navigate('/')}
          className="px-4 py-2 rounded-xl bg-gradient-to-r from-green-600 to-emerald-600 text-white text-sm font-medium hover:from-green-500 hover:to-emerald-500 transition-all"
        >
          Back to Dashboard
        </button>
      </div>
    </div>
  );
}

function MainLayout() {
  const [lang, setLangState] = useState<Language>(getCurrentLanguage());
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [activeAlerts, setActiveAlerts] = useState(0);
  const [serverUrl, setServerUrlState] = useState(getServerUrl());
  const isNativeApp = isElectronApp() || isMobileApp();
  const { user, logout } = useAuth();

  // Simulator endpoints are admin-only (server-enforced). Hide the nav entry
  // for other roles so the UI doesn't advertise a page that returns 403.
  const canSimulate = user?.role === 'admin';

  useEffect(() => {
    const fetchAlertCount = async () => {
      try {
        const res = await getAlertStats();
        setActiveAlerts(res.data.active);
      } catch { /* ignore */ }
    };
    fetchAlertCount();
    const interval = setInterval(fetchAlertCount, 15000);
    return () => clearInterval(interval);
  }, []);

  const handleLangChange = (newLang: Language) => {
    setLangState(newLang);
    setLanguage(newLang);
  };

  const navItems = [
    { to: '/', icon: LayoutDashboard, label: t('dashboard'), badge: null },
    { to: '/map', icon: Map, label: t('map'), badge: null },
    { to: '/alerts', icon: AlertTriangle, label: t('alerts'), badge: activeAlerts > 0 ? activeAlerts : null },
    { to: '/reports', icon: FileText, label: t('reports'), badge: null },
    { to: '/stations', icon: Radio, label: t('stations'), badge: null },
    ...(canSimulate ? [{ to: '/simulator', icon: Zap, label: t('simulateLandslide'), badge: null }] : []),
    { to: '/satellite', icon: Satellite, label: t('satellite'), badge: null },
    { to: '/flood', icon: Waves, label: t('floodRisk'), badge: null },
    { to: '/demo', icon: Rocket, label: t('demoFlow'), badge: null },
  ];

  return (
    <div className="flex h-screen overflow-hidden bg-dark-950">
      {/* Mobile Backdrop */}
      {mobileMenuOpen && (
        <div
          className="fixed inset-0 bg-black/50 z-40 md:hidden"
          onClick={() => setMobileMenuOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`${mobileMenuOpen ? 'translate-x-0' : '-translate-x-full'} md:translate-x-0 fixed inset-y-0 left-0 z-50 md:relative md:z-auto transition-all duration-300 ${sidebarOpen ? 'w-[272px]' : 'w-[76px]'} bg-dark-900/95 backdrop-blur-xl border-r border-slate-600/30 flex flex-col flex-shrink-0 shadow-2xl shadow-black/10`}
      >
        {/* Logo */}
        <div className="p-5 border-b border-slate-600/30">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl overflow-hidden flex-shrink-0 shadow-lg shadow-violet-600/20">
              <img src="/northstar-mark.svg" alt="TerraSentinel" className="w-full h-full object-cover" />
            </div>
            {sidebarOpen && (
              <div className="min-w-0">
                <h1 className="text-xl font-bold text-white truncate tracking-tight">TerraSentinel</h1>
                <p className="text-[10px] text-violet-300/80 uppercase tracking-[0.12em] truncate">{t('nerLandslideMonitor')}</p>
              </div>
            )}
          </div>
        </div>

        {/* Live Status */}
        <div className={`px-4 py-3 border-b border-slate-600/30 ${!sidebarOpen ? 'px-2' : ''}`}>
          <div className={`flex items-center gap-2 ${sidebarOpen ? '' : 'justify-center'}`}>
            <span className="relative flex h-2.5 w-2.5">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-green-400 opacity-75"></span>
              <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-green-500"></span>
            </span>
            {sidebarOpen && (
              <div>
                <span className="text-[10px] text-green-400 font-semibold tracking-wider">{t('liveMonitoring')}</span>
              </div>
            )}
          </div>
        </div>

        {/* Nav Links */}
        <nav className="flex-1 py-4 space-y-1.5 px-3">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/'}
              onClick={() => setMobileMenuOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-lg transition-all duration-200 group relative ${
                  isActive
                    ? 'bg-green-600/15 text-green-400 border border-green-600/25 shadow-lg shadow-green-600/5'
                    : 'text-dark-300 hover:bg-dark-800 hover:text-white border border-transparent'
                } ${!sidebarOpen ? 'justify-center' : ''}`
              }
            >
              <item.icon className="w-5 h-5 flex-shrink-0" />
              {sidebarOpen && <span className="text-sm font-medium">{item.label}</span>}
              {item.badge && sidebarOpen && (
                <span className="ml-auto px-1.5 py-0.5 rounded-full bg-red-600 text-white text-[10px] font-bold min-w-[18px] text-center">
                  {item.badge}
                </span>
              )}
              {item.badge && !sidebarOpen && (
                <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-red-600 text-white text-[8px] font-bold flex items-center justify-center">
                  {item.badge}
                </span>
              )}
            </NavLink>
          ))}
        </nav>

        {/* Station Quick Links */}
        {sidebarOpen && (
          <div className="px-3 py-2 border-t border-dark-700">
            <p className="text-[10px] text-dark-500 font-medium tracking-wider mb-2 px-1">{t('quickStations')}</p>
            <div className="space-y-0.5">
              {[
                { name: 'Gangtok', risk: 'moderate', id: 'NER-001' },
                { name: 'Cherrapunji', risk: 'high', id: 'NER-011' },
                { name: 'Imphal', risk: 'moderate', id: 'NER-006' },
              ].map((s) => (
                <NavLink
                  key={s.id}
                  to={`/station/${s.id}`}
                  onClick={() => setMobileMenuOpen(false)}
                  className="flex items-center gap-2 px-2 py-1.5 rounded-lg text-xs text-dark-400 hover:bg-dark-800 hover:text-white transition-all"
                >
                  <div className={`w-1.5 h-1.5 rounded-full ${
                    s.risk === 'high' ? 'bg-red-500' : s.risk === 'moderate' ? 'bg-amber-500' : 'bg-green-500'
                  }`} />
                  {s.name}
                </NavLink>
              ))}
            </div>
          </div>
        )}

        {/* Language Selector */}
        <div className={`p-3 border-t border-dark-700 ${!sidebarOpen ? 'p-2' : ''}`}>
          {sidebarOpen ? (
            <div className="space-y-2">
              <div className="flex items-center gap-2 text-dark-400">
                <Globe className="w-3.5 h-3.5" />
                <span className="text-[10px] font-medium tracking-wider">{t('settings').toUpperCase()}</span>
              </div>
              <div className="grid grid-cols-2 gap-1">
                {(Object.entries(languages) as [Language, { name: string; flag: string }][]).map(
                  ([code, { name, flag }]) => (
                    <button
                      key={code}
                      onClick={() => handleLangChange(code)}
                      className={`text-[11px] px-2 py-1.5 rounded-lg transition-all ${
                        lang === code
                          ? 'bg-green-600/15 text-green-400 border border-green-600/25'
                          : 'text-dark-400 hover:bg-dark-800 border border-transparent hover:text-dark-200'
                      }`}
                    >
                      {flag} {name}
                    </button>
                  )
                )}
              </div>
               {isNativeApp && <div className="space-y-2">
                 <label className="text-[10px] text-dark-500 font-medium">Backend URL</label>
                 <div className="flex gap-1">
                   <input
                     type="text"
                     value={serverUrl}
                     onChange={(e) => setServerUrlState(e.target.value)}
                     placeholder="http://192.168.1.100:8000"
                     className="flex-1 text-[11px] px-2 py-1.5 rounded-lg bg-dark-800 border border-dark-700 text-white placeholder-dark-500 focus:outline-none focus:border-green-600/50"
                   />
                   <button
                     onClick={() => setServerUrl(serverUrl)}
                     className="text-[11px] px-2 py-1.5 rounded-lg bg-green-600/20 text-green-400 border border-green-600/30 hover:bg-green-600/30"
                   >
                     Save
                   </button>
                 </div>
               </div>}
             </div>
           ) : (
            <button
              onClick={() => setSidebarOpen(true)}
              className="w-full flex justify-center text-dark-400 hover:text-white p-1"
            >
              <Globe className="w-5 h-5" />
            </button>
          )}
        </div>

        {/* User & Collapse */}
        <div className="border-t border-dark-700">
          {sidebarOpen && user && (
            <div className="px-3 py-2.5 flex items-center gap-2">
              <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-blue-500 to-purple-500 flex items-center justify-center flex-shrink-0">
                <User className="w-4 h-4 text-white" />
              </div>
              <div className="min-w-0 flex-1">
                <p className="text-xs font-medium text-white truncate">{user.name}</p>
                <p className="text-[10px] text-dark-400 truncate">{user.role}</p>
              </div>
              <button
                onClick={logout}
                className="text-dark-400 hover:text-red-400 transition-all p-1"
                title={t('logout')}
              >
                <LogOut className="w-4 h-4" />
              </button>
            </div>
          )}
          <button
            onClick={() => setSidebarOpen(!sidebarOpen)}
            className="w-full p-3 text-dark-400 hover:text-white hover:bg-dark-800 transition-all flex items-center justify-center"
          >
            <ChevronLeft className={`w-4 h-4 transition-transform duration-300 ${sidebarOpen ? '' : 'rotate-180'}`} />
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Top Header Bar */}
        <header className="h-16 border-b border-slate-600/30 bg-dark-900/80 backdrop-blur-xl flex items-center justify-between px-5 sm:px-6 flex-shrink-0">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              className="md:hidden p-1.5 -ml-1.5 rounded-lg text-dark-300 hover:text-white hover:bg-dark-800 transition-all"
            >
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 12h16M4 18h16" />
              </svg>
            </button>
            <div className="flex items-center gap-2 px-3 py-1 rounded-full bg-green-600/10 border border-green-600/20">
              <Radio className="w-3 h-3 text-green-400" />
              <span className="text-[10px] text-green-400 font-semibold">LIVE</span>
            </div>
            <div className="hidden md:block"><p className="text-[10px] font-semibold tracking-[0.14em] text-violet-300 uppercase">TerraSentinel Operations</p><span className="text-xs text-dark-400">NER Region • 8 States • 20 Stations</span></div>
          </div>
          <div className="flex items-center gap-3">
            <div className="flex items-center gap-1.5 text-dark-400">
              <Bell className="w-3.5 h-3.5" />
              {activeAlerts > 0 && (
                <span className="px-1.5 py-0.5 rounded-full bg-red-600 text-white text-[9px] font-bold">{activeAlerts}</span>
              )}
            </div>
            <div className="flex items-center gap-1.5 px-2 py-1 rounded-lg bg-dark-800 border border-dark-700">
              <Clock className="w-3 h-3 text-dark-400" />
              <LiveClock />
            </div>
            <div className="hidden sm:block px-2.5 py-1 rounded-md bg-violet-500/10 border border-violet-400/20">
              <span className="text-[10px] text-violet-300 font-semibold tracking-wide">EARLY WARNING</span>
            </div>
          </div>
        </header>

        {/* Page Content */}
        <main className="flex-1 overflow-y-auto bg-dark-950 northstar-main">
          {/* key={lang} forces remount when language changes, so t() calls re-evaluate */}
          <Suspense fallback={<RouteFallback />}>
            <Routes key={lang}>
              <Route path="/" element={<Dashboard />} />
              <Route path="/map" element={<RiskMap />} />
              <Route path="/alerts" element={<Alerts />} />
              <Route path="/reports" element={<Reports />} />
              <Route path="/stations" element={<Stations />} />
              <Route path="/station/:stationId" element={<StationDetail />} />
              <Route path="/simulator" element={<Simulator />} />
              <Route path="/satellite" element={<SatelliteData />} />
              <Route path="/flood" element={<FloodData />} />
              <Route path="/demo" element={<DemoFlow />} />
              <Route path="*" element={<NotFound />} />
            </Routes>
          </Suspense>
        </main>
      </div>
      {/* Mobile Floating Action Button */}
      <MobileFAB />
    </div>
  );
}

function App() {
  const [isLoggedIn, setIsLoggedIn] = useState(false);
  const [user, setUser] = useState<{ name: string; role: string } | null>(null);

  // Restore session from stored JWT on mount
  // Note: The backend is the source of truth for token validity. This client-side
  // decode is purely for UX — to avoid a failed API call on an obviously expired token.
  useEffect(() => {
    const token = getStoredToken();
    if (token) {
      try {
        const payload = JSON.parse(atob(token.split('.')[1]));
        if (payload.exp * 1000 > Date.now()) {
          setUser({ name: payload.name, role: payload.role });
          setIsLoggedIn(true);
        } else {
          clearStoredToken();
        }
      } catch {
        clearStoredToken();
      }
    }
  }, []);

  const login = (name: string, role: string) => {
    setIsLoggedIn(true);
    setUser({ name, role });
  };

  const logout = () => {
    clearStoredToken();
    setIsLoggedIn(false);
    setUser(null);
  };

  return (
    <ErrorBoundary>
      <AuthContext.Provider value={{ isLoggedIn, user, login, logout }}>
        <Router>
          {isLoggedIn ? <MainLayout /> : <LoginPage />}
        </Router>
      </AuthContext.Provider>
    </ErrorBoundary>
  );
}

export default App;
