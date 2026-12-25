import { useEffect, useRef, useState } from 'react';
import {
  Activity,
  Bot,
  CandlestickChart,
  ChevronDown,
  Lock,
  PieChart,
  PlugZap,
  RefreshCw,
  RotateCcw,
  Search,
  Shield,
  Zap,
} from 'lucide-react';
import AnimatedNumber from './AnimatedNumber';
import {
  MagneticButton,
  SquashSegmentedControl,
  TapPillGlide,
  VelocityTiltCard,
} from './MotionPrimitives';
import {
  DEFAULT_USD_INR,
  formatPercent,
  formatUsdInr,
  shortTicker,
} from '../utils/formatters';

const MARKET_OPTIONS = [
  { value: 'IN', label: '🇮🇳 IN' },
  { value: 'US', label: '🇺🇸 US' },
];

const PAGE_OPTIONS = [
  {
    value: 'terminal',
    label: 'Terminal',
    icon: <CandlestickChart className="h-3.5 w-3.5" />,
  },
  {
    value: 'portfolio',
    label: 'Portfolio',
    icon: <PieChart className="h-3.5 w-3.5" />,
  },
  {
    value: 'arena',
    label: 'Arena',
    icon: <Bot className="h-3.5 w-3.5" />,
  },
  {
    value: 'monitor',
    label: 'Monitor',
    icon: <Activity className="h-3.5 w-3.5" />,
  },
];

const DEFAULT_IN_CATALOG = [
  { symbol: 'RELIANCE.NS', short: 'RELIANCE', name: 'Reliance Industries Ltd' },
  { symbol: 'TCS.NS', short: 'TCS', name: 'Tata Consultancy Services Ltd' },
  { symbol: 'INFY.NS', short: 'INFY', name: 'Infosys Ltd' },
  { symbol: 'HDFCBANK.NS', short: 'HDFCBANK', name: 'HDFC Bank Ltd' },
  { symbol: 'TATAMOTORS.NS', short: 'TATAMOTORS', name: 'Tata Motors Ltd' },
  { symbol: 'ICICIBANK.NS', short: 'ICICIBANK', name: 'ICICI Bank Ltd' },
  { symbol: 'SBIN.NS', short: 'SBIN', name: 'State Bank of India' },
  { symbol: 'BHARTIARTL.NS', short: 'BHARTIARTL', name: 'Bharti Airtel Ltd' },
  { symbol: 'ITC.NS', short: 'ITC', name: 'ITC Ltd' },
  { symbol: 'ATHERENERG.NS', short: 'ATHERENERG', name: 'Ather Energy Ltd' },
  { symbol: 'ZOMATO.NS', short: 'ZOMATO', name: 'Zomato / Eternal Ltd' },
  { symbol: 'HAL.NS', short: 'HAL', name: 'Hindustan Aeronautics Ltd' },
];

const DEFAULT_US_CATALOG = [
  { symbol: 'AAPL', short: 'AAPL', name: 'Apple Inc.' },
  { symbol: 'NVDA', short: 'NVDA', name: 'NVIDIA Corp.' },
  { symbol: 'TSLA', short: 'TSLA', name: 'Tesla, Inc.' },
  { symbol: 'MSFT', short: 'MSFT', name: 'Microsoft Corp.' },
  { symbol: 'AMZN', short: 'AMZN', name: 'Amazon.com, Inc.' },
  { symbol: 'GOOGL', short: 'GOOGL', name: 'Alphabet Inc.' },
  { symbol: 'META', short: 'META', name: 'Meta Platforms, Inc.' },
  { symbol: 'AMD', short: 'AMD', name: 'Advanced Micro Devices' },
  { symbol: 'NFLX', short: 'NFLX', name: 'Netflix, Inc.' },
  { symbol: 'PLTR', short: 'PLTR', name: 'Palantir Technologies' },
  { symbol: 'SPY', short: 'SPY', name: 'SPDR S&P 500 ETF Trust' },
  { symbol: 'QQQ', short: 'QQQ', name: 'Invesco QQQ Trust' },
  { symbol: 'SFTBY', short: 'SFTBY', name: 'SoftBank Group Corp (ADR)' },
];

function marketClockLabel(market, clock) {
  if (!clock) return '';
  if (market === 'IN') {
    return clock.market_open ? 'NSE OPEN' : 'NSE CLOSED';
  }
  const st = clock.market_status;
  if (st === 'OPEN') return 'US OPEN';
  if (st === 'PRE_MARKET') return 'US PRE-MKT';
  if (st === 'AFTER_HOURS') return 'US AFTER-HRS';
  if (st === 'OVERNIGHT_23_5') return 'US 23/5 LIVE';
  if (st === 'PAUSE') return 'US 1H PAUSE';
  return 'US CLOSED';
}

export default function TopNavbar({
  market,
  usdInrRate = DEFAULT_USD_INR,
  onChangeMarket,
  activePage,
  onChangePage,
  presets,
  activeSymbol,
  onSelectSymbol,
  portfolio,
  onRefresh,
  isRefreshing,
  onOpenReset,
  onOpenSmartApi,
  smartApiStatus,
  onLock,
  marketClock,
  lastSyncedAt,
}) {
  const catalog = market === 'US' ? DEFAULT_US_CATALOG : DEFAULT_IN_CATALOG;

  const [scrolled, setScrolled] = useState(false);
  const [query, setQuery] = useState('');
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [dropdownExiting, setDropdownExiting] = useState(false);
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const [accountExiting, setAccountExiting] = useState(false);
  const [searchResults, setSearchResults] = useState(catalog.slice(0, 6));

  const searchWrapperRef = useRef(null);
  const accountMenuRef = useRef(null);
  const dropdownTimerRef = useRef(null);
  const accountTimerRef = useRef(null);

  // Sticky header shrink on scroll
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  useEffect(() => {
    return () => {
      clearTimeout(dropdownTimerRef.current);
      clearTimeout(accountTimerRef.current);
    };
  }, []);

  const closeDropdown = () => {
    if (!dropdownOpen) return;
    setDropdownExiting(true);
    clearTimeout(dropdownTimerRef.current);
    dropdownTimerRef.current = setTimeout(() => {
      setDropdownOpen(false);
      setDropdownExiting(false);
    }, 150);
  };

  const closeAccountMenu = () => {
    if (!accountMenuOpen) return;
    setAccountExiting(true);
    clearTimeout(accountTimerRef.current);
    accountTimerRef.current = setTimeout(() => {
      setAccountMenuOpen(false);
      setAccountExiting(false);
    }, 150);
  };

  useEffect(() => {
    const handleOutside = (e) => {
      if (searchWrapperRef.current && !searchWrapperRef.current.contains(e.target)) {
        closeDropdown();
      }
      if (accountMenuRef.current && !accountMenuRef.current.contains(e.target)) {
        closeAccountMenu();
      }
    };
    document.addEventListener('mousedown', handleOutside);
    document.addEventListener('touchstart', handleOutside);
    return () => {
      document.removeEventListener('mousedown', handleOutside);
      document.removeEventListener('touchstart', handleOutside);
    };
  }, [dropdownOpen, accountMenuOpen]);

  useEffect(() => {
    setQuery('');
    setSearchResults((market === 'US' ? DEFAULT_US_CATALOG : DEFAULT_IN_CATALOG).slice(0, 6));
  }, [market]);

  useEffect(() => {
    const baseCatalog = market === 'US' ? DEFAULT_US_CATALOG : DEFAULT_IN_CATALOG;
    const q = query.trim().toUpperCase();
    if (!q) {
      setSearchResults(baseCatalog.slice(0, 6));
      return;
    }

    const localMatches = baseCatalog.filter(
      (item) =>
        item.symbol.includes(q) ||
        item.short.includes(q) ||
        item.name.toUpperCase().includes(q)
    );

    const normalized =
      market === 'US'
        ? q
        : q.includes('.') || q.startsWith('^')
          ? q
          : `${q}.NS`;
    const hasExact = localMatches.some((item) => item.symbol === normalized);
    const instant =
      localMatches.length > 0 || hasExact
        ? localMatches
        : [
            {
              symbol: normalized,
              short: shortTicker(normalized),
              name: `Search ${market === 'US' ? 'US' : 'NSE'}: ${normalized}`,
              isFallback: true,
            },
          ];
    setSearchResults(instant.slice(0, 8));

    if (q.length < 2) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const res = await fetch(
          `/api/search?q=${encodeURIComponent(q)}&market=${market}`,
          {
            credentials: 'same-origin',
            signal: controller.signal,
          }
        );
        if (!res.ok) return;
        const data = await res.json();
        if (Array.isArray(data.results) && data.results.length > 0) {
          setSearchResults(data.results.slice(0, 8));
        }
      } catch {
        // Ignore abort / transient errors
      }
    }, 160);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, market]);

  const handleSelect = (symbol) => {
    onSelectSymbol(symbol);
    setQuery('');
    closeDropdown();
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const raw = query.trim().toUpperCase();
    if (!raw) return;

    const top = searchResults[0];
    if (top && !top.isFallback) {
      handleSelect(top.symbol);
      return;
    }

    try {
      const res = await fetch(
        `/api/search?q=${encodeURIComponent(raw)}&market=${market}`,
        { credentials: 'same-origin' }
      );
      if (res.ok) {
        const data = await res.json();
        if (Array.isArray(data.results) && data.results.length > 0) {
          handleSelect(data.results[0].symbol);
          return;
        }
      }
    } catch {
      // Fallback below
    }

    const normalized =
      market === 'US' ? raw : raw.includes('.') || raw.startsWith('^') ? raw : `${raw}.NS`;
    handleSelect(normalized);
  };

  const pnl = Number(portfolio?.unrealized_pnl ?? 0);
  const pnlPct = Number(portfolio?.unrealized_pnl_pct ?? 0);
  const pnlPositive = pnl >= 0;
  const isUS = market === 'US';
  const istShort =
    marketClock?.ist_short ||
    (marketClock?.ist_time
      ? marketClock.ist_time.replace(/:\d{2}(\s*(?:AM|PM)?\s*IST)$/i, '$1')
      : '');
  const etShort = marketClock?.local_time
    ? marketClock.local_time.replace(/:\d{2}(\s*[A-Z]{2,4})$/, '$1')
    : '';

  return (
    <header
      className={`glass-panel sticky top-2 z-40 rounded-2xl px-3.5 sm:px-5 transition-all duration-250 cubic-bezier(0.22,1,0.36,1) ${
        scrolled ? 'glass-panel-scrolled py-2' : 'py-3'
      }`}
    >
      <div className="flex flex-col gap-2.5">
        {/* Row 1: Brand + Controls + Search (left) | Cash, Invested, P&L (right) */}
        <div className="flex flex-col gap-2.5 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center sm:gap-2.5 min-w-0">
            <div className="flex items-center justify-between gap-2 shrink-0">
              <div className="flex items-center gap-2 pr-1">
                <div
                  className={`flex items-center justify-center rounded-xl bg-gradient-to-br from-[#0066FF]/20 via-[#0A84FF]/15 to-sky-400/20 border border-[#0066FF]/25 shadow-sm transition-all duration-200 ${
                    scrolled ? 'h-8 w-8' : 'h-9 w-9'
                  }`}
                >
                  <Zap className="h-4 w-4 text-[#0066FF]" />
                </div>
                <div>
                  <div className="flex items-center gap-1.5 whitespace-nowrap">
                    <span className="text-base font-semibold tracking-tight text-slate-900">
                      Velox
                    </span>
                    <span
                      key={market}
                      className={`animate-badge-pop rounded-full px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider border whitespace-nowrap ${
                        market === 'US'
                          ? 'bg-sky-500/12 text-sky-700 border-sky-500/25'
                          : 'bg-[#0066FF]/10 text-[#0055D6] border-[#0066FF]/25'
                      }`}
                    >
                      {market === 'US' ? 'US 23/5' : 'NSE'}
                    </span>
                  </div>
                  {!scrolled && (
                    <p className="text-[11px] text-slate-500 leading-none mt-0.5 whitespace-nowrap">
                      Paper Terminal
                    </p>
                  )}
                </div>
              </div>

              {/* Mobile quick actions */}
              <div className="flex items-center gap-1.5 sm:hidden">
                <button
                  type="button"
                  onClick={onOpenSmartApi}
                  aria-label="Angel One SmartAPI"
                  className={`glass-pill flex h-10 w-10 items-center justify-center rounded-xl ${
                    smartApiStatus?.connected ? 'text-[#0066FF]' : 'text-slate-700'
                  }`}
                >
                  <PlugZap className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={onRefresh}
                  aria-label="Refresh Live Prices"
                  className="glass-pill flex h-10 w-10 items-center justify-center rounded-xl text-slate-700"
                >
                  <RefreshCw
                    className={`h-3.5 w-3.5 ${isRefreshing ? 'animate-spin text-[#0066FF]' : ''}`}
                  />
                </button>
                <button
                  type="button"
                  onClick={onOpenReset}
                  aria-label="Reset Account"
                  className="glass-pill flex h-10 items-center gap-1.5 rounded-xl px-3 text-xs font-medium text-slate-700"
                >
                  <RotateCcw className="h-3.5 w-3.5 text-slate-500" />
                  <span>Reset</span>
                </button>
                <button
                  type="button"
                  onClick={onLock}
                  aria-label="Lock Terminal"
                  className="glass-pill flex h-10 w-10 items-center justify-center rounded-xl text-slate-700"
                >
                  <Lock className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>

            {/* IN / US Squash & Stretch Toggle + Page Switcher */}
            <div className="flex flex-wrap items-center gap-2 shrink-0">
              <SquashSegmentedControl
                size="sm"
                options={MARKET_OPTIONS}
                value={market}
                onChange={onChangeMarket}
                activeTone={market === 'US' ? 'us' : 'light'}
              />

              <SquashSegmentedControl
                size="sm"
                options={PAGE_OPTIONS}
                value={activePage}
                onChange={onChangePage}
                className="flex-1 sm:flex-none justify-center"
              />
            </div>

            {/* Search Expand + 250ms Origin-Aware Dropdown */}
            <div ref={searchWrapperRef} className="relative w-full sm:w-auto shrink-0">
              <form onSubmit={handleSubmit}>
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 sm:h-3.5 sm:w-3.5 -translate-y-1/2 text-slate-400" />
                <input
                  type="search"
                  enterKeyHint="search"
                  autoCorrect="off"
                  autoCapitalize="characters"
                  value={query}
                  onFocus={() => {
                    clearTimeout(dropdownTimerRef.current);
                    setDropdownExiting(false);
                    setDropdownOpen(true);
                  }}
                  onChange={(e) => {
                    setQuery(e.target.value);
                    setDropdownExiting(false);
                    setDropdownOpen(true);
                  }}
                  placeholder={market === 'US' ? 'Search US (e.g. NVDA)' : 'Search NSE (e.g. SBIN)'}
                  className={`glass-input rounded-xl py-2.5 sm:py-2 pl-9 pr-12 text-base sm:text-xs text-slate-900 placeholder-slate-400 w-full ${
                    dropdownOpen || query ? 'sm:w-64' : 'sm:w-44 sm:focus:w-64'
                  }`}
                />
                <span className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 rounded-md bg-slate-900/[0.06] px-1.5 py-0.5 text-[10px] font-mono text-slate-500">
                  {market === 'US' ? 'US' : '.NS'}
                </span>
              </form>

              {dropdownOpen && (
                <div
                  className={`glass-panel origin-top-left absolute left-0 right-0 sm:w-72 top-[calc(100%+8px)] z-50 max-h-72 overflow-y-auto rounded-2xl p-1.5 ${
                    dropdownExiting ? 'animate-menu-exit' : 'animate-menu-pop'
                  }`}
                >
                  {searchResults.map((item, idx) => {
                    const isCurrent = item.symbol === activeSymbol;
                    return (
                      <button
                        key={item.symbol}
                        type="button"
                        style={{ '--row-i': idx }}
                        onClick={() => handleSelect(item.symbol)}
                        className={`stagger-row flex min-h-[42px] w-full items-center justify-between rounded-xl px-2.5 py-2 text-left text-xs spring-transition ${
                          isCurrent
                            ? 'bg-slate-900/[0.07] text-slate-900'
                            : 'text-slate-700 hover:bg-slate-900/[0.05] hover:text-slate-900'
                        }`}
                      >
                        <div>
                          <div className="underline-sweep font-semibold tracking-tight">{item.short}</div>
                          <div className="text-[11px] text-slate-500 truncate max-w-[175px]">
                            {item.name}
                          </div>
                        </div>
                        <span className="font-mono text-[10px] text-slate-400">{item.symbol}</span>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          </div>

          {/* Mobile US Clock + FX strip */}
          {isUS && marketClock && (
            <div className="flex w-full items-center justify-between gap-2 rounded-xl bg-sky-500/[0.06] border border-sky-500/15 px-2.5 py-1 text-[10px] font-mono text-slate-600 sm:hidden whitespace-nowrap">
              <span>
                {marketClockLabel(market, marketClock)} · {etShort}
              </span>
              <span className="text-sky-700 font-semibold">
                {istShort} · $1 = ₹{Number(usdInrRate).toFixed(2)}
              </span>
            </div>
          )}

          {/* Velocity-Tilted Account Metric Cards */}
          <div className="grid w-full grid-cols-3 gap-2 sm:flex sm:w-auto sm:items-center sm:gap-2 shrink-0">
            <VelocityTiltCard maxTilt={3.5}>
              <div className="glass-subpanel rounded-xl px-2.5 py-1.5 sm:px-3 whitespace-nowrap">
                <div className="text-[10px] uppercase tracking-wider text-slate-500 truncate">
                  Cash
                </div>
                <div className="text-xs sm:text-sm font-semibold text-slate-900 truncate">
                  <AnimatedNumber market={market} value={portfolio?.cash_balance ?? 0} />
                </div>
                {isUS && (
                  <div className="text-[10px] font-mono text-slate-400 tabular-nums truncate">
                    {formatUsdInr(portfolio?.cash_balance ?? 0, usdInrRate)}
                  </div>
                )}
              </div>
            </VelocityTiltCard>

            <VelocityTiltCard maxTilt={3.5}>
              <div className="glass-subpanel rounded-xl px-2.5 py-1.5 sm:px-3 whitespace-nowrap">
                <div className="text-[10px] uppercase tracking-wider text-slate-500 truncate">
                  Invested
                </div>
                <div className="text-xs sm:text-sm font-semibold text-slate-800 truncate">
                  <AnimatedNumber market={market} value={portfolio?.invested_value ?? 0} />
                </div>
                {isUS && (
                  <div className="text-[10px] font-mono text-slate-400 tabular-nums truncate">
                    {formatUsdInr(portfolio?.invested_value ?? 0, usdInrRate)}
                  </div>
                )}
              </div>
            </VelocityTiltCard>

            <VelocityTiltCard maxTilt={3.5}>
              <div className="glass-subpanel rounded-xl px-2.5 py-1.5 sm:px-3 whitespace-nowrap">
                <div className="text-[10px] uppercase tracking-wider text-slate-500 truncate">
                  Unrealized P&amp;L
                </div>
                <div
                  className={`flex items-baseline gap-1 text-xs sm:text-sm font-semibold ${
                    pnlPositive ? 'text-emerald-600' : 'text-rose-600'
                  }`}
                >
                  <AnimatedNumber market={market} value={pnl} signed />
                  <span className="hidden sm:inline text-[11px] font-mono tabular-nums opacity-85">
                    ({formatPercent(pnlPct)})
                  </span>
                </div>
                {isUS && (
                  <div
                    className={`text-[10px] font-mono tabular-nums truncate ${
                      pnlPositive ? 'text-emerald-600/75' : 'text-rose-600/75'
                    }`}
                  >
                    {formatUsdInr(pnl, usdInrRate, { signed: true })}
                  </div>
                )}
              </div>
            </VelocityTiltCard>
          </div>
        </div>

        {/* Row 2: Preset Stock Strip (left) | Market Clock, FX, Sync, Refresh, Account (right) */}
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between border-t border-slate-900/[0.06] pt-2">
          <div className="min-w-0">
            <TapPillGlide
              items={presets}
              activeKey={activeSymbol}
              onSelect={onSelectSymbol}
              renderContent={(preset) => {
                const pct = preset.change_percent;
                const hasPct = pct !== null && pct !== undefined;
                return (
                  <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
                    <span>{preset.short}</span>
                    {hasPct && (
                      <span
                        className={`font-mono text-[10px] tabular-nums ${
                          pct >= 0 ? 'text-emerald-600' : 'text-rose-600'
                        }`}
                      >
                        {pct >= 0 ? '+' : ''}
                        {Number(pct).toFixed(1)}%
                      </span>
                    )}
                  </span>
                );
              }}
            />
          </div>

          <div
            ref={accountMenuRef}
            className="relative hidden sm:flex flex-wrap items-center justify-end gap-2 shrink-0"
          >
            {marketClock && (
              <div
                key={`${market}-${marketClock.market_status}`}
                className={`animate-badge-pop inline-flex items-center gap-1.5 whitespace-nowrap shrink-0 rounded-full px-3 py-1 text-[11px] font-medium border ${
                  marketClock.market_open
                    ? 'bg-[#0066FF]/10 text-[#0055D6] border-[#0066FF]/25'
                    : 'bg-slate-900/[0.045] text-slate-600 border-slate-900/[0.08]'
                }`}
                title={
                  isUS
                    ? `US 23/5 Hours (Core 09:30–16:00 ET) · NY: ${marketClock.local_time} · India: ${marketClock.ist_time} · Live FX: $1 = ₹${Number(usdInrRate).toFixed(2)}`
                    : 'NSE Equity Hours: 9:15 AM – 3:30 PM IST (Mon–Fri)'
                }
              >
                <span
                  className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                    marketClock.market_open ? 'bg-[#0066FF] animate-pulse' : 'bg-amber-500'
                  }`}
                />
                <span>{marketClockLabel(market, marketClock)}</span>
                <span className="font-mono text-[10px] opacity-85 tabular-nums">
                  {isUS ? `${etShort} · ${istShort}` : marketClock.ist_time || istShort}
                </span>
              </div>
            )}

            {isUS && (
              <div
                className="inline-flex items-center whitespace-nowrap shrink-0 rounded-full bg-slate-900/[0.045] px-2.5 py-1 font-mono text-[10px] font-medium text-slate-600 border border-slate-900/[0.08]"
                title="Live Yahoo Finance USD → INR FX Rate"
              >
                $1 = ₹{Number(usdInrRate).toFixed(2)}
              </div>
            )}

            {lastSyncedAt && (
              <div
                className="hidden lg:inline-flex items-center whitespace-nowrap shrink-0 text-[11px] text-slate-500 px-1"
                title="Live background sync active"
              >
                <span className="font-mono">Sync {lastSyncedAt}</span>
              </div>
            )}

            <MagneticButton
              type="button"
              onClick={onRefresh}
              title="Refresh live prices & portfolio now"
              className="glass-pill flex items-center gap-1.5 whitespace-nowrap shrink-0 rounded-xl px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${isRefreshing ? 'animate-spin text-[#0066FF]' : 'text-slate-500'}`}
              />
              <span>Refresh</span>
            </MagneticButton>

            <MagneticButton
              type="button"
              onClick={() => {
                if (accountMenuOpen && !accountExiting) {
                  closeAccountMenu();
                } else {
                  clearTimeout(accountTimerRef.current);
                  setAccountExiting(false);
                  setAccountMenuOpen(true);
                }
              }}
              className="glass-pill flex items-center gap-1.5 whitespace-nowrap shrink-0 rounded-xl px-3 py-1.5 text-xs font-medium text-slate-800"
            >
              <Shield className={`h-3.5 w-3.5 ${smartApiStatus?.connected ? 'text-[#0066FF]' : 'text-slate-500'}`} />
              <span>Account</span>
              {smartApiStatus?.connected && (
                <span className="h-1.5 w-1.5 rounded-full bg-[#0066FF]" title="Angel One SmartAPI Connected" />
              )}
              <ChevronDown
                className={`h-3.5 w-3.5 text-slate-400 transition-transform duration-200 ${
                  accountMenuOpen && !accountExiting ? 'rotate-180' : ''
                }`}
              />
            </MagneticButton>

            {accountMenuOpen && (
              <div
                className={`glass-panel origin-top-right absolute right-0 top-[calc(100%+8px)] z-50 w-56 rounded-2xl p-1.5 ${
                  accountExiting ? 'animate-menu-exit' : 'animate-menu-pop'
                }`}
              >
                <button
                  type="button"
                  onClick={() => {
                    closeAccountMenu();
                    onOpenSmartApi();
                  }}
                  className="stagger-row flex w-full items-center justify-between gap-2 rounded-xl px-3 py-2.5 text-left text-xs font-medium text-slate-800 hover:bg-slate-900/[0.06] spring-transition"
                  style={{ '--row-i': 0 }}
                >
                  <span className="flex items-center gap-2.5">
                    <PlugZap className={`h-3.5 w-3.5 ${smartApiStatus?.connected ? 'text-[#0066FF]' : 'text-sky-600'}`} />
                    <span>Angel One SmartAPI</span>
                  </span>
                  {smartApiStatus?.connected && (
                    <span className="rounded-full bg-[#0066FF]/12 px-1.5 py-0.5 text-[9px] font-semibold text-[#0055D6]">
                      LIVE
                    </span>
                  )}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    closeAccountMenu();
                    onOpenReset();
                  }}
                  className="stagger-row flex w-full items-center gap-2.5 rounded-xl px-3 py-2.5 text-left text-xs font-medium text-rose-600 hover:bg-rose-500/10 spring-transition"
                  style={{ '--row-i': 1 }}
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  <span>Reset Simulation</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    closeAccountMenu();
                    onLock();
                  }}
                  className="stagger-row flex w-full items-center gap-2.5 rounded-xl px-3 py-2.5 text-left text-xs font-medium text-slate-700 hover:bg-slate-900/[0.06] spring-transition"
                  style={{ '--row-i': 2 }}
                >
                  <Lock className="h-3.5 w-3.5 text-slate-500" />
                  <span>Lock Terminal</span>
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    </header>
  );
}
