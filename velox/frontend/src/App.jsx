import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { CheckCircle2, XCircle } from 'lucide-react';
import ArenaView from './components/ArenaView';
import HoldingsTabs from './components/HoldingsTabs';
import LockScreen from './components/LockScreen';
import MonitorView from './components/MonitorView';
import PortfolioView from './components/PortfolioView';
import ResetModal from './components/ResetModal';
import SmartApiModal from './components/SmartApiModal';
import TopNavbar from './components/TopNavbar';
import TradePanel from './components/TradePanel';
import TradingChart from './components/TradingChart';
import { DEFAULT_USD_INR, formatCurrency, formatUsdInr, shortTicker } from './utils/formatters';

const DEFAULT_IN_PRESETS = [
  { symbol: 'RELIANCE.NS', short: 'RELIANCE', name: 'Reliance Industries Ltd' },
  { symbol: 'TCS.NS', short: 'TCS', name: 'Tata Consultancy Services Ltd' },
  { symbol: 'INFY.NS', short: 'INFY', name: 'Infosys Ltd' },
  { symbol: 'HDFCBANK.NS', short: 'HDFCBANK', name: 'HDFC Bank Ltd' },
  { symbol: 'TATAMOTORS.NS', short: 'TATAMOTORS', name: 'Tata Motors Ltd' },
];

const DEFAULT_US_PRESETS = [
  { symbol: 'AAPL', short: 'AAPL', name: 'Apple Inc.' },
  { symbol: 'NVDA', short: 'NVDA', name: 'NVIDIA Corp.' },
  { symbol: 'TSLA', short: 'TSLA', name: 'Tesla, Inc.' },
  { symbol: 'MSFT', short: 'MSFT', name: 'Microsoft Corp.' },
  { symbol: 'AMZN', short: 'AMZN', name: 'Amazon.com, Inc.' },
];

const LIVE_QUOTE_POLL_MS = 2500;
const LIVE_PORTFOLIO_POLL_MS = 5000;
const CLOSED_POLL_MS = 15000;
const NAV_STORAGE_KEY = 'velox_nav_state_v2';
const VALID_MARKETS = new Set(['IN', 'US']);
const VALID_PAGES = new Set(['terminal', 'portfolio', 'arena', 'monitor']);
const VALID_TFS = new Set(['1MIN', '1D', '1W', '1M', '1Y']);

function emptyPortfolio(market = 'IN') {
  return {
    market,
    currency: market === 'US' ? 'USD' : 'INR',
    starting_balance: 100000,
    cash_balance: 100000,
    invested_value: 0,
    market_value: 0,
    total_equity: 100000,
    unrealized_pnl: 0,
    unrealized_pnl_pct: 0,
    positions: [],
    intraday_positions: [],
    orders: [],
  };
}

function readInitialNavState() {
  let market = 'IN';
  let page = 'terminal';
  let symbol = 'RELIANCE.NS';
  let tf = '1M';

  let savedMarket = null;
  try {
    const rawSaved = localStorage.getItem(NAV_STORAGE_KEY);
    if (rawSaved) {
      const parsed = JSON.parse(rawSaved);
      if (VALID_MARKETS.has(parsed.market)) {
        market = parsed.market;
        savedMarket = parsed.market;
      }
      if (VALID_PAGES.has(parsed.page)) page = parsed.page;
      if (typeof parsed.symbol === 'string' && parsed.symbol.trim()) {
        symbol = parsed.symbol.trim().toUpperCase();
      } else {
        symbol = market === 'US' ? 'AAPL' : 'RELIANCE.NS';
      }
      if (VALID_TFS.has(parsed.tf)) tf = parsed.tf;
    }
  } catch {
    // ignore storage errors
  }

  try {
    const hash = window.location.hash.replace(/^#/, '');
    if (hash) {
      const [pathPart, queryPart] = hash.split('?');
      const segments = pathPart.split('/').filter(Boolean);
      let hashMarket = null;
      if (segments.length >= 2 && VALID_MARKETS.has(segments[0].toUpperCase())) {
        hashMarket = segments[0].toUpperCase();
        market = hashMarket;
        if (VALID_PAGES.has(segments[1])) page = segments[1];
      } else if (segments.length === 1 && VALID_PAGES.has(segments[0])) {
        page = segments[0];
      }
      let hasExplicitSymbol = false;
      if (queryPart) {
        const params = new URLSearchParams(queryPart);
        const s = params.get('symbol');
        const t = params.get('tf');
        if (s && s.trim()) {
          symbol = s.trim().toUpperCase();
          hasExplicitSymbol = true;
        }
        if (t && VALID_TFS.has(t.toUpperCase())) tf = t.toUpperCase();
      }
      if (!hasExplicitSymbol && hashMarket && savedMarket && hashMarket !== savedMarket) {
        symbol = hashMarket === 'US' ? 'AAPL' : 'RELIANCE.NS';
      }
    }
  } catch {
    // ignore hash errors
  }

  return { market, page, symbol, tf };
}

function computeLocalClock(market = 'IN') {
  const now = new Date();
  const ist24Parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Kolkata',
    weekday: 'short',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).formatToParts(now);

  const partVal = (parts, type) => parts.find((p) => p.type === type)?.value || '';
  const istHh = Number(partVal(ist24Parts, 'hour')) % 24;
  const istMm = Number(partVal(ist24Parts, 'minute'));
  const istSs = partVal(ist24Parts, 'second');
  const istPeriod = istHh >= 12 ? 'PM' : 'AM';
  const ist12Hh = istHh % 12 === 0 ? 12 : istHh % 12;
  const istTimeStr = `${ist12Hh}:${String(istMm).padStart(2, '0')}:${istSs} ${istPeriod} IST`;
  const istShortStr = `${ist12Hh}:${String(istMm).padStart(2, '0')} ${istPeriod} IST`;

  if (market === 'IN') {
    const wd = partVal(ist24Parts, 'weekday');
    const isWeekday = !['Sat', 'Sun'].includes(wd);
    const totalMins = istHh * 60 + istMm;
    const marketOpen = isWeekday && totalMins >= 9 * 60 + 15 && totalMins < 15 * 60 + 30;
    const preOpen = isWeekday && totalMins >= 9 * 60 && totalMins < 9 * 60 + 15;
    const status = marketOpen ? 'OPEN' : preOpen ? 'PRE_OPEN' : 'CLOSED';
    return {
      market: 'IN',
      market_open: marketOpen,
      market_status: status,
      price_source: marketOpen ? 'LIVE_MARKET' : 'CLOSING_PRICE',
      local_time: istTimeStr,
      ist_time: istTimeStr,
      ist_short: istShortStr,
    };
  }

  const etParts = new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York',
    weekday: 'short',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    timeZoneName: 'short',
    hour12: false,
  }).formatToParts(now);

  const wd = partVal(etParts, 'weekday');
  const etHh = Number(partVal(etParts, 'hour')) % 24;
  const etMm = Number(partVal(etParts, 'minute'));
  const etSs = partVal(etParts, 'second');
  const tzName = partVal(etParts, 'timeZoneName') || 'ET';
  const mins = etHh * 60 + etMm;

  const isWeekendClosed =
    (wd === 'Fri' && mins >= 20 * 60) || wd === 'Sat' || (wd === 'Sun' && mins < 21 * 60);
  const isMaintenance =
    ['Mon', 'Tue', 'Wed', 'Thu'].includes(wd) && mins >= 20 * 60 && mins < 21 * 60;
  const isWeekday = !['Sat', 'Sun'].includes(wd);

  let marketOpen = true;
  let status = 'OVERNIGHT_23_5';
  let priceSource = 'EXTENDED_HOURS';

  if (isWeekendClosed) {
    marketOpen = false;
    status = 'CLOSED';
    priceSource = 'CLOSING_PRICE';
  } else if (isMaintenance) {
    marketOpen = false;
    status = 'PAUSE';
    priceSource = 'CLOSING_PRICE';
  } else if (isWeekday && mins >= 9 * 60 + 30 && mins < 16 * 60) {
    status = 'OPEN';
    priceSource = 'LIVE_MARKET';
  } else if (isWeekday && mins >= 4 * 60 && mins < 9 * 60 + 30) {
    status = 'PRE_MARKET';
  } else if (isWeekday && mins >= 16 * 60 && mins < 20 * 60) {
    status = 'AFTER_HOURS';
  }

  return {
    market: 'US',
    market_open: marketOpen,
    market_status: status,
    price_source: priceSource,
    local_time: `${String(etHh).padStart(2, '0')}:${String(etMm).padStart(2, '0')}:${etSs} ${tzName}`,
    ist_time: istTimeStr,
    ist_short: istShortStr,
  };
}

export default function App() {
  const initialNav = useMemo(() => readInitialNavState(), []);
  const [authChecked, setAuthChecked] = useState(false);
  const [authenticated, setAuthenticated] = useState(false);

  const [market, setMarket] = useState(initialNav.market); // 'IN' | 'US'
  const [activePage, setActivePage] = useState(initialNav.page); // 'terminal' | 'portfolio' | 'arena'
  const [activeSymbol, setActiveSymbol] = useState(initialNav.symbol);
  const [timeframe, setTimeframe] = useState(initialNav.tf);
  const symbolByMarketRef = useRef({
    IN: initialNav.market === 'IN' ? initialNav.symbol : 'RELIANCE.NS',
    US: initialNav.market === 'US' ? initialNav.symbol : 'AAPL',
  });

  const [arena, setArena] = useState(null);
  const [telemetry, setTelemetry] = useState(null);
  const [usdInrRate, setUsdInrRate] = useState(DEFAULT_USD_INR);
  const [presets, setPresets] = useState(
    initialNav.market === 'US' ? DEFAULT_US_PRESETS : DEFAULT_IN_PRESETS
  );
  const [portfolio, setPortfolio] = useState(() => emptyPortfolio(initialNav.market));

  const quoteCacheRef = useRef(new Map());
  const historyCacheRef = useRef(new Map());

  const [activeQuote, setActiveQuote] = useState(null);
  const [activeCandles, setActiveCandles] = useState([]);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [lastSyncedAt, setLastSyncedAt] = useState('');
  const [marketClock, setMarketClock] = useState(() => computeLocalClock(initialNav.market));
  const [resetOpen, setResetOpen] = useState(false);
  const [resetScope, setResetScope] = useState('all');
  const [resetLockedScope, setResetLockedScope] = useState(null);
  const [smartApiOpen, setSmartApiOpen] = useState(false);
  const [smartApiStatus, setSmartApiStatus] = useState(null);
  const [toasts, setToasts] = useState([]);

  const marketRef = useRef(market);
  const activeSymbolRef = useRef(activeSymbol);
  const timeframeRef = useRef(timeframe);
  useEffect(() => {
    marketRef.current = market;
  }, [market]);
  useEffect(() => {
    activeSymbolRef.current = activeSymbol;
    symbolByMarketRef.current[marketRef.current] = activeSymbol;
  }, [activeSymbol]);
  useEffect(() => {
    timeframeRef.current = timeframe;
  }, [timeframe]);

  const pushToast = useCallback((type, title, message) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setToasts((prev) => [...prev.slice(-3), { id, type, title, message }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 3600);
  }, []);

  const markSynced = useCallback(() => {
    const nowStr = new Date()
      .toLocaleTimeString('en-IN', {
        timeZone: 'Asia/Kolkata',
        hour: 'numeric',
        minute: '2-digit',
        second: '2-digit',
        hour12: true,
      })
      .replace(/\b(am|pm)\b/gi, (m) => m.toUpperCase());
    setLastSyncedAt(`${nowStr} IST`);
  }, []);

  // Persist market, page, symbol, and timeframe across refreshes
  useEffect(() => {
    try {
      localStorage.setItem(
        NAV_STORAGE_KEY,
        JSON.stringify({ market, page: activePage, symbol: activeSymbol, tf: timeframe })
      );
      const mLower = market.toLowerCase();
      const nextHash =
        activePage === 'terminal'
          ? `#${mLower}/terminal?symbol=${encodeURIComponent(activeSymbol)}&tf=${timeframe}`
          : `#${mLower}/${activePage}`;
      if (window.location.hash !== nextHash) {
        window.history.replaceState(null, '', nextHash);
      }
    } catch {
      // ignore
    }
  }, [market, activePage, activeSymbol, timeframe]);

  useEffect(() => {
    const onHashChange = () => {
      const next = readInitialNavState();
      const marketChanged = next.market !== marketRef.current;
      setMarket(next.market);
      setActivePage(next.page);
      setActiveSymbol(next.symbol);
      setTimeframe(next.tf);
      if (marketChanged) {
        setPresets(next.market === 'US' ? DEFAULT_US_PRESETS : DEFAULT_IN_PRESETS);
        setPortfolio(emptyPortfolio(next.market));
        setArena(null);
        setActiveQuote(quoteCacheRef.current.get(`${next.market}::${next.symbol}`) || null);
        setActiveCandles(
          historyCacheRef.current.get(`${next.market}::${next.symbol}::${next.tf}`) || []
        );
      }
    };
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  // 1-second market clock tick
  useEffect(() => {
    setMarketClock(computeLocalClock(market));
    const id = setInterval(() => {
      setMarketClock(computeLocalClock(marketRef.current));
    }, 1000);
    return () => clearInterval(id);
  }, [market]);

  useEffect(() => {
    let active = true;
    fetch('/api/auth/status', { credentials: 'same-origin' })
      .then((r) => r.json())
      .then((data) => {
        if (!active) return;
        setAuthenticated(Boolean(data?.authenticated));
        setAuthChecked(true);
      })
      .catch(() => {
        if (!active) return;
        setAuthenticated(false);
        setAuthChecked(true);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleLock = useCallback(async () => {
    try {
      await fetch('/api/auth/logout', { method: 'POST', credentials: 'same-origin' });
    } catch {
      // ignore
    }
    setAuthenticated(false);
  }, []);

  const handleChangeMarket = useCallback((nextMarket) => {
    const normalized = nextMarket === 'US' ? 'US' : 'IN';
    if (normalized === marketRef.current) return;
    const targetSymbol =
      symbolByMarketRef.current[normalized] || (normalized === 'US' ? 'AAPL' : 'RELIANCE.NS');
    setMarket(normalized);
    setPresets(normalized === 'US' ? DEFAULT_US_PRESETS : DEFAULT_IN_PRESETS);
    setActiveSymbol(targetSymbol);
    setPortfolio(emptyPortfolio(normalized));
    setArena(null);
    setActiveQuote(quoteCacheRef.current.get(`${normalized}::${targetSymbol}`) || null);
    setActiveCandles(
      historyCacheRef.current.get(`${normalized}::${targetSymbol}::${timeframeRef.current}`) || []
    );
  }, []);

  const fetchSmartApiStatus = useCallback(async () => {
    if (!authenticated) return;
    try {
      const res = await fetch('/api/smartapi/status', { credentials: 'same-origin' });
      if (res.ok) setSmartApiStatus(await res.json());
    } catch {
      // silent
    }
  }, [authenticated]);

  const arenaReqRef = useRef(0);
  const portfolioReqRef = useRef(0);
  const symbolReqRef = useRef(0);

  const fetchArena = useCallback(async () => {
    if (!authenticated) return;
    const mkt = marketRef.current;
    const reqId = ++arenaReqRef.current;
    try {
      const res = await fetch(`/api/arena?market=${mkt}`, { credentials: 'same-origin' });
      if (res.status === 401) {
        setAuthenticated(false);
        return;
      }
      if (res.ok && reqId === arenaReqRef.current && mkt === marketRef.current) {
        const data = await res.json();
        if (reqId !== arenaReqRef.current || mkt !== marketRef.current) return;
        if (Number(data?.usd_inr_rate) > 0) setUsdInrRate(Number(data.usd_inr_rate));
        setArena(data);
      }
    } catch {
      // silent
    }
  }, [authenticated]);

  const fetchTelemetry = useCallback(async () => {
    if (!authenticated) return;
    try {
      const res = await fetch('/api/telemetry', { credentials: 'same-origin' });
      if (res.status === 401) {
        setAuthenticated(false);
        return;
      }
      if (res.ok) setTelemetry(await res.json());
    } catch {
      // silent
    }
  }, [authenticated]);

  const handleResetTelemetry = useCallback(async () => {
    try {
      const res = await fetch('/api/telemetry/reset', {
        method: 'POST',
        credentials: 'same-origin',
      });
      if (res.ok) {
        setTelemetry(await res.json());
        pushToast('success', 'Telemetry Cleared', 'API & Bot run counters reset.');
      }
    } catch {
      pushToast('error', 'Error', 'Failed to reset telemetry.');
    }
  }, [pushToast]);

  const fetchPresetsAndPortfolio = useCallback(async () => {
    if (!authenticated) return;
    const mkt = marketRef.current;
    const reqId = ++portfolioReqRef.current;
    try {
      const [presetsRes, portfolioRes] = await Promise.all([
        fetch(`/api/presets?market=${mkt}`, { credentials: 'same-origin' }),
        fetch(`/api/portfolio?market=${mkt}`, { credentials: 'same-origin' }),
      ]);
      if (presetsRes.status === 401 || portfolioRes.status === 401) {
        setAuthenticated(false);
        return;
      }
      if (reqId !== portfolioReqRef.current || mkt !== marketRef.current) return;
      if (presetsRes.ok) {
        const data = await presetsRes.json();
        if (reqId !== portfolioReqRef.current || mkt !== marketRef.current) return;
        if (Number(data?.usd_inr_rate) > 0) setUsdInrRate(Number(data.usd_inr_rate));
        if (Array.isArray(data.presets) && data.presets.length > 0) {
          setPresets(data.presets);
        }
      }
      if (portfolioRes.ok) {
        const pData = await portfolioRes.json();
        if (reqId !== portfolioReqRef.current || mkt !== marketRef.current) return;
        if (Number(pData?.usd_inr_rate) > 0) setUsdInrRate(Number(pData.usd_inr_rate));
        setPortfolio(pData);
      }
      markSynced();
    } catch {
      // silent
    }
  }, [authenticated, markSynced]);

  const fetchSymbolData = useCallback(
    async (mkt, symbol, tf, { silent = false } = {}) => {
      if (!authenticated) return;
      const reqId = ++symbolReqRef.current;
      const quoteKey = `${mkt}::${symbol}`;
      const historyKey = `${mkt}::${symbol}::${tf}`;

      const cachedQuote = quoteCacheRef.current.get(quoteKey);
      const cachedHistory = historyCacheRef.current.get(historyKey);
      setActiveQuote(cachedQuote || null);
      setActiveCandles(cachedHistory || []);

      if (!silent) setIsRefreshing(true);
      try {
        const [qRes, hRes] = await Promise.all([
          fetch(`/api/market/quote/${encodeURIComponent(symbol)}?market=${mkt}`, {
            credentials: 'same-origin',
          }),
          fetch(`/api/market/history/${encodeURIComponent(symbol)}?timeframe=${tf}&market=${mkt}`, {
            credentials: 'same-origin',
          }),
        ]);

        if (qRes.status === 401 || hRes.status === 401) {
          setAuthenticated(false);
          return;
        }

        if (qRes.ok) {
          const qData = await qRes.json();
          quoteCacheRef.current.set(quoteKey, qData);
          if (reqId === symbolReqRef.current && mkt === marketRef.current && symbol === activeSymbolRef.current) {
            setActiveQuote(qData);
          }
        } else if (!cachedQuote && reqId === symbolReqRef.current) {
          const err = await qRes.json().catch(() => ({}));
          pushToast(
            'error',
            `Ticker Error (${shortTicker(symbol)})`,
            err.detail || 'Quote unavailable.'
          );
        }

        if (hRes.ok) {
          const hData = await hRes.json();
          const candles = hData.candles || [];
          historyCacheRef.current.set(historyKey, candles);
          if (
            reqId === symbolReqRef.current &&
            mkt === marketRef.current &&
            symbol === activeSymbolRef.current &&
            tf === timeframeRef.current
          ) {
            setActiveCandles(candles);
          }
        }
        if (reqId === symbolReqRef.current) markSynced();
      } catch {
        // preserve cached view
      } finally {
        if (!silent && reqId === symbolReqRef.current) setIsRefreshing(false);
      }
    },
    [authenticated, markSynced, pushToast]
  );

  const fetchLiveQuoteOnly = useCallback(
    async (mkt, symbol, { force = false } = {}) => {
      if (!authenticated) return;
      try {
        const qRes = await fetch(
          `/api/market/quote/${encodeURIComponent(symbol)}?market=${mkt}&force=${force}`,
          { credentials: 'same-origin' }
        );
        if (qRes.status === 401) {
          setAuthenticated(false);
          return;
        }
        if (qRes.ok) {
          const qData = await qRes.json();
          quoteCacheRef.current.set(`${mkt}::${symbol}`, qData);
          if (mkt === marketRef.current && symbol === activeSymbolRef.current) {
            setActiveQuote(qData);
          }
          markSynced();
        }
      } catch {
        // silent
      }
    },
    [authenticated, markSynced]
  );

  useEffect(() => {
    if (!authenticated) return;
    fetchSymbolData(market, activeSymbol, timeframe);
  }, [authenticated, market, activeSymbol, timeframe, fetchSymbolData]);

  useEffect(() => {
    if (!authenticated) return;
    fetchSmartApiStatus();
    fetchPresetsAndPortfolio();
    if (activePage === 'arena') fetchArena();
  }, [authenticated, market, activePage, fetchSmartApiStatus, fetchPresetsAndPortfolio, fetchArena]);

  // High-frequency live quote ticks (2.5s) when active market is open
  useEffect(() => {
    if (!authenticated) return;
    const ms = marketClock.market_open ? LIVE_QUOTE_POLL_MS : CLOSED_POLL_MS;
    const id = setInterval(() => {
      if (activePage === 'terminal') {
        fetchLiveQuoteOnly(marketRef.current, activeSymbolRef.current);
      }
    }, ms);
    return () => clearInterval(id);
  }, [authenticated, marketClock.market_open, activePage, fetchLiveQuoteOnly]);

  // Background portfolio, presets & arena sync
  useEffect(() => {
    if (!authenticated) return;
    const ms = marketClock.market_open ? LIVE_PORTFOLIO_POLL_MS : CLOSED_POLL_MS;
    const id = setInterval(() => {
      fetchPresetsAndPortfolio();
      if (activePage === 'arena') {
        fetchArena();
      } else if (activePage === 'monitor') {
        fetchTelemetry();
      }
    }, ms);
    return () => clearInterval(id);
  }, [authenticated, marketClock.market_open, activePage, fetchPresetsAndPortfolio, fetchArena, fetchTelemetry]);

  const handleManualRefresh = useCallback(async () => {
    if (!authenticated) return;
    setIsRefreshing(true);
    try {
      await Promise.all([
        fetchLiveQuoteOnly(marketRef.current, activeSymbolRef.current, { force: true }),
        fetchPresetsAndPortfolio(),
        activePage === 'arena' ? fetchArena() : Promise.resolve(),
        activePage === 'monitor' ? fetchTelemetry() : Promise.resolve(),
      ]);
      if (activePage === 'terminal') {
        fetchSymbolData(marketRef.current, activeSymbolRef.current, timeframeRef.current, {
          silent: true,
        });
      }
    } finally {
      setIsRefreshing(false);
    }
  }, [
    authenticated,
    activePage,
    fetchArena,
    fetchTelemetry,
    fetchLiveQuoteOnly,
    fetchPresetsAndPortfolio,
    fetchSymbolData,
  ]);

  const handleSelectSymbol = useCallback((nextSymbol) => {
    const normalized = nextSymbol.trim().toUpperCase();
    if (!normalized) return;
    setActiveSymbol(normalized);
    setActivePage('terminal');
  }, []);

  const currentPosition = useMemo(() => {
    return portfolio.positions?.find((p) => p.ticker === activeSymbol) || null;
  }, [portfolio.positions, activeSymbol]);

  const currentIntradayPosition = useMemo(() => {
    return portfolio.intraday_positions?.find((p) => p.ticker === activeSymbol) || null;
  }, [portfolio.intraday_positions, activeSymbol]);

  const handleExecuteTrade = useCallback(
    async ({ ticker, side, quantity, product = 'DELIVERY' }) => {
      const mkt = marketRef.current;
      const prevPortfolio = portfolio;
      const execPrice = Number(activeQuote?.price ?? 0);

      if (execPrice > 0 && product === 'DELIVERY') {
        const orderTotal = Math.round(execPrice * quantity * 100) / 100;
        const optimisticPositions = [...(portfolio.positions || [])];
        const idx = optimisticPositions.findIndex((p) => p.ticker === ticker);
        let nextCash = portfolio.cash_balance;

        if (side === 'BUY') {
          nextCash = Math.max(0, Math.round((nextCash - orderTotal) * 100) / 100);
          if (idx >= 0) {
            const cur = optimisticPositions[idx];
            const newQty = Math.round((cur.quantity + quantity) * 10000) / 10000;
            const newAvg =
              Math.round(((cur.quantity * cur.avg_buy_price + orderTotal) / newQty) * 100) / 100;
            optimisticPositions[idx] = {
              ...cur,
              quantity: newQty,
              avg_buy_price: newAvg,
              cost_basis: Math.round(newQty * newAvg * 100) / 100,
              market_value: Math.round(newQty * execPrice * 100) / 100,
              unrealized_pnl: Math.round((execPrice - newAvg) * newQty * 100) / 100,
            };
          } else {
            optimisticPositions.unshift({
              ticker,
              name: activeQuote?.name || shortTicker(ticker),
              quantity,
              avg_buy_price: execPrice,
              current_price: execPrice,
              cost_basis: orderTotal,
              market_value: orderTotal,
              unrealized_pnl: 0,
              unrealized_pnl_pct: 0,
            });
          }
        } else if (side === 'SELL' && idx >= 0) {
          nextCash = Math.round((nextCash + orderTotal) * 100) / 100;
          const cur = optimisticPositions[idx];
          const remaining = Math.round((cur.quantity - quantity) * 10000) / 10000;
          if (remaining <= 1e-6) {
            optimisticPositions.splice(idx, 1);
          } else {
            optimisticPositions[idx] = {
              ...cur,
              quantity: remaining,
              cost_basis: Math.round(remaining * cur.avg_buy_price * 100) / 100,
              market_value: Math.round(remaining * execPrice * 100) / 100,
              unrealized_pnl: Math.round((execPrice - cur.avg_buy_price) * remaining * 100) / 100,
            };
          }
        }

        const nextInvested = optimisticPositions.reduce((s, p) => s + p.cost_basis, 0);
        const nextMarket = optimisticPositions.reduce((s, p) => s + p.market_value, 0);
        const intraMargin = Number(portfolio.intraday_margin_used || 0);
        const intraPnl = Number(portfolio.intraday_unrealized_pnl || 0);
        const nextPnl = nextMarket - nextInvested + intraPnl;
        const deployed = nextInvested + intraMargin;

        if (mkt === marketRef.current) {
          setPortfolio({
            ...portfolio,
            cash_balance: nextCash,
            invested_value: Math.round(nextInvested * 100) / 100,
            market_value: Math.round(nextMarket * 100) / 100,
            total_equity: Math.round((nextCash + nextMarket + intraMargin + intraPnl) * 100) / 100,
            unrealized_pnl: Math.round(nextPnl * 100) / 100,
            unrealized_pnl_pct:
              deployed > 0 ? Math.round((nextPnl / deployed) * 10000) / 100 : 0,
            positions: optimisticPositions,
          });
        }
      }

      try {
        const res = await fetch(`/api/trade?market=${mkt}`, {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ ticker, side, quantity, product }),
        });
        if (res.status === 401) {
          if (mkt === marketRef.current) setPortfolio(prevPortfolio);
          setAuthenticated(false);
          return false;
        }
        const data = await res.json();
        if (!res.ok) {
          if (mkt === marketRef.current) setPortfolio(prevPortfolio);
          pushToast('error', 'Order Rejected', data.detail || 'Trade validation failed.');
          return false;
        }
        if (Number(data?.usd_inr_rate) > 0) setUsdInrRate(Number(data.usd_inr_rate));
        if (mkt === marketRef.current) setPortfolio(data.portfolio);
        if (data.quote) {
          quoteCacheRef.current.set(`${mkt}::${ticker}`, data.quote);
          if (mkt === marketRef.current && ticker === activeSymbolRef.current) {
            setActiveQuote(data.quote);
          }
        }
        const ord = data.order;
        const rate = Number(data?.usd_inr_rate) || usdInrRate;
        const inrSuffix = mkt === 'US' ? ` (${formatUsdInr(ord.total, rate)})` : '';
        pushToast(
          'success',
          `${ord.side} ${ord.quantity} ${shortTicker(ord.ticker)}`,
          `Filled @ ${formatCurrency(ord.price, { market: mkt })} · Total ${formatCurrency(
            ord.total,
            { market: mkt }
          )}${inrSuffix}`
        );
        return true;
      } catch {
        if (mkt === marketRef.current) setPortfolio(prevPortfolio);
        pushToast('error', 'Network Error', 'Could not reach Velox backend.');
        return false;
      }
    },
    [activeQuote, portfolio, pushToast, usdInrRate]
  );

  const handleRunArenaCycle = useCallback(
    async (competitor = 'all') => {
      const mkt = marketRef.current;
      try {
        const res = await fetch(`/api/arena/run?market=${mkt}`, {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ competitor }),
        });
        if (res.status === 401) {
          setAuthenticated(false);
          return false;
        }
        const data = await res.json();
        if (!res.ok) {
          pushToast('error', 'Arena Run Failed', data.detail || 'Could not complete research cycle.');
          return false;
        }
        if (mkt === marketRef.current) setArena(data);
        pushToast(
          'success',
          `${mkt} Research Complete`,
          competitor === 'all'
            ? `AI Agent & Python Quant evaluated ${mkt} watchlist.`
            : `${competitor.toUpperCase()} cycle completed.`
        );
        return true;
      } catch {
        pushToast('error', 'Network Error', 'Could not reach Velox Arena backend.');
        return false;
      }
    },
    [pushToast]
  );

  const handleToggleAutopilot = useCallback(
    async (enabled, intervalMinutes = null, tradingStyle = null) => {
      const mkt = marketRef.current;
      try {
        const payload = { enabled };
        if (intervalMinutes !== null && intervalMinutes !== undefined) {
          payload.interval_minutes = intervalMinutes;
        }
        if (tradingStyle) {
          payload.trading_style = tradingStyle;
        }
        const res = await fetch(`/api/arena/autopilot?market=${mkt}`, {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        if (res.ok && mkt === marketRef.current) {
          const data = await res.json();
          setArena(data);
          const styleTag = data?.autopilot?.trading_style === 'INTRADAY' ? 'Intraday MIS' : 'Swing';
          pushToast(
            'success',
            `${mkt} Autopilot (${styleTag})`,
            enabled
              ? `Every ${data?.autopilot?.interval_minutes || 30}m during ${mkt} market hours.`
              : 'Paused.'
          );
        }
      } catch {
        pushToast('error', 'Network Error', 'Failed to update autopilot.');
      }
    },
    [pushToast]
  );

  const handleSquareOffIntraday = useCallback(
    async (target = 'human') => {
      const mkt = marketRef.current;
      try {
        const res = await fetch(`/api/intraday/square-off?market=${mkt}`, {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ target }),
        });
        if (res.status === 401) {
          setAuthenticated(false);
          return;
        }
        const data = await res.json();
        if (!res.ok) {
          pushToast('error', 'Square-Off Failed', data.detail || 'Could not square off MIS positions.');
          return;
        }
        if (data.portfolio && mkt === marketRef.current) setPortfolio(data.portfolio);
        if (data.arena && mkt === marketRef.current) setArena(data.arena);
        pushToast(
          'success',
          `MIS Square-Off Complete`,
          data.closed_count > 0
            ? `Closed ${data.closed_count} intraday position${data.closed_count === 1 ? '' : 's'}.`
            : 'No open intraday positions to close.'
        );
      } catch {
        pushToast('error', 'Network Error', 'Could not reach Velox backend.');
      }
    },
    [pushToast]
  );

  const handleSaveGeminiKey = useCallback(
    async (geminiApiKey) => {
      const mkt = marketRef.current;
      try {
        const res = await fetch(`/api/arena/config?market=${mkt}`, {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ gemini_api_key: geminiApiKey }),
        });
        if (res.ok && mkt === marketRef.current) {
          setArena(await res.json());
          pushToast(
            'success',
            'Gemini Config Saved',
            geminiApiKey ? 'Gemini 3 Flash enabled for IN & US.' : 'Cleared custom key.'
          );
        }
      } catch {
        pushToast('error', 'Network Error', 'Could not save Gemini key.');
      }
    },
    [pushToast]
  );

  const handleConnectSmartApi = useCallback(
    async (payload) => {
      try {
        const res = await fetch('/api/smartapi/connect', {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        if (res.status === 401) {
          setAuthenticated(false);
          return { ok: false, error: 'Session expired.' };
        }
        const data = await res.json();
        if (!res.ok) {
          return { ok: false, error: data.detail || 'SmartAPI connection failed.' };
        }
        setSmartApiStatus(data);
        quoteCacheRef.current.clear();
        historyCacheRef.current.clear();
        handleManualRefresh();
        pushToast(
          'success',
          'Angel One SmartAPI Live',
          `Streaming ${data.subscribed_count || 0} NSE symbols via SmartWebSocketV2`
        );
        return { ok: true, data };
      } catch {
        return { ok: false, error: 'Network error connecting SmartAPI.' };
      }
    },
    [handleManualRefresh, pushToast]
  );

  const handleDisconnectSmartApi = useCallback(
    async (clearCredentials = false) => {
      try {
        const res = await fetch('/api/smartapi/disconnect', {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ clear_credentials: clearCredentials }),
        });
        if (res.ok) {
          setSmartApiStatus(await res.json());
          quoteCacheRef.current.clear();
          historyCacheRef.current.clear();
          handleManualRefresh();
          pushToast(
            'success',
            clearCredentials ? 'SmartAPI Keys Cleared' : 'SmartAPI Feed Paused',
            'NSE quotes switched cleanly back to Yahoo Finance.'
          );
        }
      } catch {
        pushToast('error', 'Error', 'Failed to disconnect SmartAPI.');
      }
    },
    [handleManualRefresh, pushToast]
  );

  const handleResetAccount = useCallback(
    async (startingBalance, scope = 'all') => {
      const mkt = marketRef.current;
      try {
        if (scope === 'human') {
          const res = await fetch(`/api/portfolio/reset?market=${mkt}`, {
            method: 'POST',
            credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ starting_balance: startingBalance }),
          });
          if (res.status === 401) {
            setAuthenticated(false);
            return;
          }
          const data = await res.json();
          if (!res.ok) {
            pushToast('error', 'Reset Failed', data.detail || 'Unable to reset portfolio.');
            return;
          }
          if (mkt === marketRef.current) setPortfolio(data.portfolio);
          fetchArena();
          pushToast(
            'success',
            `My ${mkt} Account Reset`,
            `Balance set to ${formatCurrency(startingBalance, { market: mkt })}`
          );
          return;
        }

        const res = await fetch(`/api/arena/reset?market=${mkt}`, {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            target: scope === 'bots' ? 'bots' : 'all',
            starting_balance: startingBalance,
          }),
        });
        if (res.status === 401) {
          setAuthenticated(false);
          return;
        }
        const arenaData = await res.json();
        if (!res.ok) {
          pushToast('error', 'Reset Failed', arenaData.detail || 'Unable to reset simulation.');
          return;
        }
        if (mkt === marketRef.current) {
          setArena(arenaData);
          if (scope === 'all') {
            if (arenaData?.human_portfolio) {
              setPortfolio(arenaData.human_portfolio);
            } else if (arenaData?.competitors?.human) {
              setPortfolio(arenaData.competitors.human);
            }
          }
        }
        pushToast(
          'success',
          scope === 'bots' ? `${mkt} Bots Reset` : `All 3 ${mkt} Accounts Reset`,
          `Virtual balance set to ${formatCurrency(startingBalance, { market: mkt })}`
        );
      } catch {
        pushToast('error', 'Network Error', 'Could not reset simulation.');
      }
    },
    [fetchArena, pushToast]
  );

  if (!authChecked) {
    return <div className="velox-bg min-h-screen w-full" />;
  }

  if (!authenticated) {
    return <LockScreen onUnlocked={() => setAuthenticated(true)} />;
  }

  return (
    <div className="velox-bg min-h-screen w-full text-slate-900">
      <div className="safe-area-shell mx-auto flex max-w-[1600px] flex-col gap-3.5 sm:gap-4">
        <TopNavbar
          market={market}
          usdInrRate={usdInrRate}
          onChangeMarket={handleChangeMarket}
          activePage={activePage}
          onChangePage={setActivePage}
          presets={presets}
          activeSymbol={activeSymbol}
          onSelectSymbol={handleSelectSymbol}
          portfolio={portfolio}
          onRefresh={handleManualRefresh}
          isRefreshing={isRefreshing}
          onOpenReset={() => {
            setResetLockedScope(null);
            setResetScope('all');
            setResetOpen(true);
          }}
          onOpenSmartApi={() => {
            fetchSmartApiStatus();
            setSmartApiOpen(true);
          }}
          smartApiStatus={smartApiStatus}
          onLock={handleLock}
          marketClock={marketClock}
          lastSyncedAt={lastSyncedAt}
        />

        {activePage === 'monitor' ? (
          <MonitorView
            market={market}
            telemetry={telemetry}
            onRefreshTelemetry={fetchTelemetry}
            onResetTelemetry={handleResetTelemetry}
            onOpenSmartApi={() => {
              fetchSmartApiStatus();
              setSmartApiOpen(true);
            }}
            onNavigateArena={() => setActivePage('arena')}
          />
        ) : activePage === 'arena' ? (
          <ArenaView
            market={market}
            usdInrRate={usdInrRate}
            arena={arena}
            onRefreshArena={fetchArena}
            onRunCycle={handleRunArenaCycle}
            onToggleAutopilot={handleToggleAutopilot}
            onSquareOffIntraday={handleSquareOffIntraday}
            onResetBots={() => {
              setResetLockedScope('bots');
              setResetScope('bots');
              setResetOpen(true);
            }}
            onSaveGeminiKey={handleSaveGeminiKey}
            onSelectStockInTerminal={handleSelectSymbol}
          />
        ) : activePage === 'portfolio' ? (
          <PortfolioView
            market={market}
            usdInrRate={usdInrRate}
            portfolio={portfolio}
            onSelectStockInTerminal={handleSelectSymbol}
            onSquareOffIntraday={handleSquareOffIntraday}
            onOpenReset={() => {
              setResetLockedScope('human');
              setResetScope('human');
              setResetOpen(true);
            }}
          />
        ) : (
          <>
            <main className="grid grid-cols-1 gap-3.5 sm:gap-4 lg:grid-cols-12">
              <div className="lg:col-span-8 xl:col-span-9">
                <TradingChart
                  market={market}
                  usdInrRate={usdInrRate}
                  symbol={activeSymbol}
                  quote={activeQuote}
                  candles={activeCandles}
                  timeframe={timeframe}
                  onTimeframeChange={setTimeframe}
                  position={currentPosition}
                  intradayPosition={currentIntradayPosition}
                  marketClock={marketClock}
                  isRefreshing={isRefreshing}
                />
              </div>

              <div className="lg:col-span-4 xl:col-span-3">
                <TradePanel
                  market={market}
                  usdInrRate={usdInrRate}
                  symbol={activeSymbol}
                  quote={activeQuote}
                  cashBalance={portfolio.cash_balance}
                  position={currentPosition}
                  intradayPosition={currentIntradayPosition}
                  marketClock={marketClock}
                  onExecuteTrade={handleExecuteTrade}
                />
              </div>
            </main>

            <HoldingsTabs
              market={market}
              usdInrRate={usdInrRate}
              positions={portfolio.positions}
              intradayPositions={portfolio.intraday_positions || []}
              orders={portfolio.orders}
              activeSymbol={activeSymbol}
              onSelectSymbol={handleSelectSymbol}
              onOpenPortfolio={() => setActivePage('portfolio')}
              onSquareOffIntraday={handleSquareOffIntraday}
            />
          </>
        )}
      </div>

      <ResetModal
        open={resetOpen}
        market={market}
        usdInrRate={usdInrRate}
        initialScope={resetScope}
        lockedScope={resetLockedScope}
        onClose={() => {
          setResetLockedScope(null);
          setResetOpen(false);
        }}
        onConfirm={handleResetAccount}
      />

      <SmartApiModal
        open={smartApiOpen}
        status={smartApiStatus}
        onClose={() => setSmartApiOpen(false)}
        onConnect={handleConnectSmartApi}
        onDisconnect={handleDisconnectSmartApi}
      />

      {/* Arc-Moving Toast Stack */}
      <div className="pointer-events-none fixed bottom-4 right-4 z-50 flex flex-col gap-2 max-w-sm">
        {toasts.map((toast) => (
          <div
            key={toast.id}
            className={`glass-panel animate-toast-in pointer-events-auto flex items-start gap-2.5 rounded-2xl px-3.5 py-3 ${
              toast.type === 'success'
                ? 'border-emerald-500/35'
                : 'border-rose-500/35'
            }`}
          >
            {toast.type === 'success' ? (
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
            ) : (
              <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
            )}
            <div className="text-xs">
              <div className="font-semibold text-slate-900">{toast.title}</div>
              <div className="text-slate-600 mt-0.5">{toast.message}</div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
