import { useEffect, useRef, useState } from 'react';
import {
  Bot,
  CandlestickChart,
  ChevronDown,
  Lock,
  PieChart,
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
import { formatPercent, shortTicker } from '../utils/formatters';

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
];

const DEFAULT_NSE_CATALOG = [
  { symbol: 'RELIANCE.NS', short: 'RELIANCE', name: 'Reliance Industries Ltd' },
  { symbol: 'TCS.NS', short: 'TCS', name: 'Tata Consultancy Services Ltd' },
  { symbol: 'INFY.NS', short: 'INFY', name: 'Infosys Ltd' },
  { symbol: 'HDFCBANK.NS', short: 'HDFCBANK', name: 'HDFC Bank Ltd' },
  { symbol: 'TATAMOTORS.NS', short: 'TATAMOTORS', name: 'Tata Motors Ltd' },
  { symbol: 'ICICIBANK.NS', short: 'ICICIBANK', name: 'ICICI Bank Ltd' },
  { symbol: 'SBIN.NS', short: 'SBIN', name: 'State Bank of India' },
  { symbol: 'BHARTIARTL.NS', short: 'BHARTIARTL', name: 'Bharti Airtel Ltd' },
  { symbol: 'ITC.NS', short: 'ITC', name: 'ITC Ltd' },
  { symbol: 'LT.NS', short: 'LT', name: 'Larsen & Toubro Ltd' },
  { symbol: 'WIPRO.NS', short: 'WIPRO', name: 'Wipro Ltd' },
  { symbol: 'BAJFINANCE.NS', short: 'BAJFINANCE', name: 'Bajaj Finance Ltd' },
  { symbol: 'ASIANPAINT.NS', short: 'ASIANPAINT', name: 'Asian Paints Ltd' },
  { symbol: 'MARUTI.NS', short: 'MARUTI', name: 'Maruti Suzuki India Ltd' },
  { symbol: 'SUNPHARMA.NS', short: 'SUNPHARMA', name: 'Sun Pharmaceutical Industries' },
  { symbol: 'TITAN.NS', short: 'TITAN', name: 'Titan Company Ltd' },
  { symbol: 'KOTAKBANK.NS', short: 'KOTAKBANK', name: 'Kotak Mahindra Bank Ltd' },
  { symbol: 'AXISBANK.NS', short: 'AXISBANK', name: 'Axis Bank Ltd' },
  { symbol: 'HCLTECH.NS', short: 'HCLTECH', name: 'HCL Technologies Ltd' },
  { symbol: 'ADANIENT.NS', short: 'ADANIENT', name: 'Adani Enterprises Ltd' },
  { symbol: 'TRENT.NS', short: 'TRENT', name: 'Trent Ltd' },
  { symbol: 'HAL.NS', short: 'HAL', name: 'Hindustan Aeronautics Ltd' },
  { symbol: 'ZOMATO.NS', short: 'ZOMATO', name: 'Zomato / Eternal Ltd' },
  { symbol: 'ATHERENERG.NS', short: 'ATHERENERG', name: 'Ather Energy Ltd' },
  { symbol: 'OLAELEC.NS', short: 'OLAELEC', name: 'Ola Electric Mobility Ltd' },
  { symbol: 'SWIGGY.NS', short: 'SWIGGY', name: 'Swiggy Ltd' },
  { symbol: 'PAYTM.NS', short: 'PAYTM', name: 'One 97 Communications Ltd' },
  { symbol: 'IRCTC.NS', short: 'IRCTC', name: 'IRCTC Ltd' },
  { symbol: 'INDIGO.NS', short: 'INDIGO', name: 'InterGlobe Aviation Ltd' },
  { symbol: 'JIOFIN.NS', short: 'JIOFIN', name: 'Jio Financial Services Ltd' },
  { symbol: 'SUZLON.NS', short: 'SUZLON', name: 'Suzlon Energy Ltd' },
  { symbol: 'BEL.NS', short: 'BEL', name: 'Bharat Electronics Ltd' },
  { symbol: 'TATAPOWER.NS', short: 'TATAPOWER', name: 'Tata Power Co Ltd' },
];

export default function TopNavbar({
  activePage,
  onChangePage,
  presets,
  activeSymbol,
  onSelectSymbol,
  portfolio,
  onRefresh,
  isRefreshing,
  onOpenReset,
  onLock,
  marketClock,
  lastSyncedAt,
}) {
  const [query, setQuery] = useState('');
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const [searchResults, setSearchResults] = useState(DEFAULT_NSE_CATALOG.slice(0, 6));

  const searchWrapperRef = useRef(null);
  const accountMenuRef = useRef(null);

  useEffect(() => {
    const handleOutside = (e) => {
      if (searchWrapperRef.current && !searchWrapperRef.current.contains(e.target)) {
        setDropdownOpen(false);
      }
      if (accountMenuRef.current && !accountMenuRef.current.contains(e.target)) {
        setAccountMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleOutside);
    document.addEventListener('touchstart', handleOutside);
    return () => {
      document.removeEventListener('mousedown', handleOutside);
      document.removeEventListener('touchstart', handleOutside);
    };
  }, []);

  useEffect(() => {
    const q = query.trim().toUpperCase();
    if (!q) {
      setSearchResults(DEFAULT_NSE_CATALOG.slice(0, 6));
      return;
    }

    const localMatches = DEFAULT_NSE_CATALOG.filter(
      (item) =>
        item.symbol.includes(q) ||
        item.short.includes(q) ||
        item.name.toUpperCase().includes(q)
    );

    const normalized = q.includes('.') || q.startsWith('^') ? q : `${q}.NS`;
    const hasExact = localMatches.some((item) => item.symbol === normalized);
    const instant =
      localMatches.length > 0 || hasExact
        ? localMatches
        : [
            {
              symbol: normalized,
              short: shortTicker(normalized),
              name: `Search NSE: ${normalized}`,
              isFallback: true,
            },
          ];
    setSearchResults(instant.slice(0, 8));

    if (q.length < 2) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const res = await fetch(`/api/search?q=${encodeURIComponent(q)}`, {
          credentials: 'same-origin',
          signal: controller.signal,
        });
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
  }, [query]);

  const handleSelect = (symbol) => {
    onSelectSymbol(symbol);
    setQuery('');
    setDropdownOpen(false);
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

    // Resolve real NSE symbol (e.g. "ather" -> "ATHERENERG.NS") before selecting
    try {
      const res = await fetch(`/api/search?q=${encodeURIComponent(raw)}`, {
        credentials: 'same-origin',
      });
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

    const normalized = raw.includes('.') || raw.startsWith('^') ? raw : `${raw}.NS`;
    handleSelect(normalized);
  };

  const pnl = Number(portfolio?.unrealized_pnl ?? 0);
  const pnlPct = Number(portfolio?.unrealized_pnl_pct ?? 0);
  const pnlPositive = pnl >= 0;

  return (
    <header className="glass-panel relative z-30 rounded-2xl px-3.5 py-3 sm:px-5">
      <div className="flex flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
        {/* Brand + Search Expand + Tap Pill Glide */}
        <div className="flex flex-col gap-2.5 sm:flex-row sm:flex-wrap sm:items-center sm:gap-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5 pr-1">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-500/20 via-emerald-400/15 to-sky-400/20 border border-emerald-500/25 shadow-sm">
                <Zap className="h-4 w-4 text-emerald-600" />
              </div>
              <div>
                <div className="flex items-center gap-1.5">
                  <span className="text-base font-semibold tracking-tight text-slate-900">
                    Velox
                  </span>
                  <span className="rounded-full bg-emerald-500/12 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-700 border border-emerald-500/25">
                    NSE
                  </span>
                </div>
                <p className="text-[11px] text-slate-500 leading-none mt-0.5">
                  Paper Terminal
                </p>
              </div>
            </div>

            {/* Compact mobile Refresh/Reset/Lock trigger */}
            <div className="flex items-center gap-1.5 sm:hidden">
              <button
                type="button"
                onClick={onRefresh}
                aria-label="Refresh Live Prices"
                className="glass-pill flex h-10 w-10 items-center justify-center rounded-xl text-slate-700"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${isRefreshing ? 'animate-spin text-emerald-600' : ''}`} />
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

          {/* Page Switcher: Terminal | Portfolio */}
          <SquashSegmentedControl
            size="sm"
            options={PAGE_OPTIONS}
            value={activePage}
            onChange={onChangePage}
            className="w-full sm:w-auto justify-center"
          />

          {/* Search Expand + Origin-Aware Dropdown */}
          <div ref={searchWrapperRef} className="relative w-full sm:w-auto">
            <form onSubmit={handleSubmit}>
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 sm:h-3.5 sm:w-3.5 -translate-y-1/2 text-slate-400" />
              <input
                type="search"
                enterKeyHint="search"
                autoCorrect="off"
                autoCapitalize="characters"
                value={query}
                onFocus={() => setDropdownOpen(true)}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setDropdownOpen(true);
                }}
                placeholder="Search NSE (e.g. SBIN)"
                className={`glass-input rounded-xl py-2.5 sm:py-2 pl-9 pr-12 text-base sm:text-xs text-slate-900 placeholder-slate-400 w-full ${
                  dropdownOpen || query ? 'sm:w-72' : 'sm:w-48 sm:focus:w-72'
                }`}
              />
              <span className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 rounded-md bg-slate-900/[0.06] px-1.5 py-0.5 text-[10px] font-mono text-slate-500">
                .NS
              </span>
            </form>

            {dropdownOpen && (
              <div className="glass-panel animate-menu-pop origin-top-left absolute left-0 right-0 sm:w-72 top-[calc(100%+8px)] z-50 max-h-72 overflow-y-auto rounded-2xl p-1.5">
                {searchResults.map((item) => {
                  const isCurrent = item.symbol === activeSymbol;
                  return (
                    <button
                      key={item.symbol}
                      type="button"
                      onClick={() => handleSelect(item.symbol)}
                      className={`flex min-h-[42px] w-full items-center justify-between rounded-xl px-2.5 py-2 text-left text-xs spring-transition ${
                        isCurrent
                          ? 'bg-slate-900/[0.07] text-slate-900'
                          : 'text-slate-700 hover:bg-slate-900/[0.05] hover:text-slate-900'
                      }`}
                    >
                      <div>
                        <div className="font-semibold tracking-tight">{item.short}</div>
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

          {/* Tap Pill Glide Preset Strip */}
          <TapPillGlide
            items={presets}
            activeKey={activeSymbol}
            onSelect={onSelectSymbol}
            renderContent={(preset) => {
              const pct = preset.change_percent;
              const hasPct = pct !== null && pct !== undefined;
              return (
                <>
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
                </>
              );
            }}
          />
        </div>

        {/* Velocity-Tilted Account Metrics & Origin-Aware Account Menu */}
        <div className="flex flex-wrap items-center justify-between gap-2.5 xl:justify-end">
          <div className="grid w-full grid-cols-3 gap-2 sm:flex sm:w-auto sm:flex-wrap sm:items-center sm:gap-2.5">
            <VelocityTiltCard maxTilt={4}>
              <div className="glass-subpanel rounded-xl px-2.5 py-1.5 sm:px-3">
                <div className="text-[10px] uppercase tracking-wider text-slate-500 truncate">
                  Cash
                </div>
                <div className="text-xs sm:text-sm font-semibold text-slate-900 truncate">
                  <AnimatedNumber value={portfolio?.cash_balance ?? 0} />
                </div>
              </div>
            </VelocityTiltCard>

            <VelocityTiltCard maxTilt={4}>
              <div className="glass-subpanel rounded-xl px-2.5 py-1.5 sm:px-3">
                <div className="text-[10px] uppercase tracking-wider text-slate-500 truncate">
                  Invested
                </div>
                <div className="text-xs sm:text-sm font-semibold text-slate-800 truncate">
                  <AnimatedNumber value={portfolio?.invested_value ?? 0} />
                </div>
              </div>
            </VelocityTiltCard>

            <VelocityTiltCard maxTilt={4}>
              <div className="glass-subpanel rounded-xl px-2.5 py-1.5 sm:px-3">
                <div className="text-[10px] uppercase tracking-wider text-slate-500 truncate">
                  Unrealized P&amp;L
                </div>
                <div
                  className={`flex flex-wrap items-baseline gap-1 text-xs sm:text-sm font-semibold ${
                    pnlPositive ? 'text-emerald-600' : 'text-rose-600'
                  }`}
                >
                  <AnimatedNumber value={pnl} signed />
                  <span className="hidden sm:inline text-[11px] font-mono tabular-nums opacity-85">
                    ({formatPercent(pnlPct)})
                  </span>
                </div>
              </div>
            </VelocityTiltCard>
          </div>

          <div ref={accountMenuRef} className="relative hidden sm:flex items-center gap-2">
            {marketClock && (
              <div
                className={`flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-medium border ${
                  marketClock.market_open
                    ? 'bg-emerald-500/10 text-emerald-700 border-emerald-500/25'
                    : 'bg-slate-900/[0.045] text-slate-600 border-slate-900/[0.08]'
                }`}
                title="NSE Equity Hours: 09:15 – 15:30 IST (Mon–Fri)"
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    marketClock.market_open ? 'bg-emerald-500 animate-pulse' : 'bg-amber-500'
                  }`}
                />
                <span>{marketClock.market_open ? 'NSE OPEN' : 'NSE CLOSED'}</span>
                <span className="font-mono text-[10px] opacity-80 tabular-nums">
                  {marketClock.ist_time}
                </span>
              </div>
            )}
            {lastSyncedAt && (
              <div
                className="hidden 2xl:flex items-center gap-1 text-[11px] text-slate-500 pr-1"
                title="Live background sync active"
              >
                <span className="font-mono">Sync {lastSyncedAt}</span>
              </div>
            )}

            <MagneticButton
              type="button"
              onClick={onRefresh}
              title="Refresh live prices & portfolio now"
              className="glass-pill flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-medium text-slate-700"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${isRefreshing ? 'animate-spin text-emerald-600' : 'text-slate-500'}`}
              />
              <span className="hidden md:inline">Refresh</span>
            </MagneticButton>

            <MagneticButton
              type="button"
              onClick={() => setAccountMenuOpen((o) => !o)}
              className="glass-pill flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-medium text-slate-800"
            >
              <Shield className="h-3.5 w-3.5 text-emerald-600" />
              <span>Account</span>
              <ChevronDown
                className={`h-3.5 w-3.5 text-slate-400 transition-transform duration-200 ${
                  accountMenuOpen ? 'rotate-180' : ''
                }`}
              />
            </MagneticButton>

            {accountMenuOpen && (
              <div className="glass-panel animate-menu-pop origin-top-right absolute right-0 top-[calc(100%+8px)] z-50 w-52 rounded-2xl p-1.5">
                <button
                  type="button"
                  onClick={() => {
                    setAccountMenuOpen(false);
                    onOpenReset();
                  }}
                  className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2.5 text-left text-xs font-medium text-rose-600 hover:bg-rose-500/10 spring-transition"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  <span>Reset Paper Account</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setAccountMenuOpen(false);
                    onLock();
                  }}
                  className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2.5 text-left text-xs font-medium text-slate-700 hover:bg-slate-900/[0.06] spring-transition"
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
