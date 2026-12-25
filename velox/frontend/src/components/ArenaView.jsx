import { useEffect, useMemo, useRef, useState } from 'react';
import { ColorType, CrosshairMode, LineStyle, createChart } from 'lightweight-charts';
import {
  Bot,
  Cpu,
  KeyRound,
  Play,
  Sparkles,
  Trophy,
} from 'lucide-react';
import AnimatedNumber from './AnimatedNumber';
import LiquidationCard from './LiquidationCard';
import {
  AccordionGlide,
  MagneticButton,
  ProgressMorphButton,
  ScrollReveal,
  SpotlightCard,
  SquashSegmentedControl,
  TactileToggle,
  VelocityTiltCard,
} from './MotionPrimitives';
import {
  DEFAULT_USD_INR,
  formatChartTickMarket,
  formatChartTimeMarket,
  formatCurrency,
  formatPercent,
  formatTimestampDual,
  formatUsdInr,
  sanitizeSeriesData,
  shortTicker,
} from '../utils/formatters';

const LOG_FILTERS = [
  { value: 'all', label: 'All Activity' },
  { value: 'ai', label: 'AI Agent' },
  { value: 'python', label: 'Python Quant' },
];

const TRADING_STYLE_OPTIONS = [
  { value: 'SWING', label: 'Swing (1x)' },
  { value: 'INTRADAY', label: 'Intraday (MIS)' },
];

const INTERVAL_OPTIONS = [5, 15, 30];

const COMPETITOR_META = {
  ai: {
    icon: <Sparkles className="h-4 w-4 text-indigo-600" />,
    pillBg: 'bg-indigo-500/12 text-indigo-700 border-indigo-500/25',
    lineColor: '#4F46E5',
  },
  python: {
    icon: <Cpu className="h-4 w-4 text-amber-600" />,
    pillBg: 'bg-amber-500/12 text-amber-700 border-amber-500/25',
    lineColor: '#D97706',
  },
};

export default function ArenaView({
  market = 'IN',
  usdInrRate = DEFAULT_USD_INR,
  arena,
  onRefreshArena,
  onRunCycle,
  onToggleAutopilot,
  onSquareOffIntraday,
  onResetBots,
  onSaveGeminiKey,
  onSelectStockInTerminal,
}) {
  const isUS = market === 'US';
  const chartContainerRef = useRef(null);
  const chartRef = useRef(null);
  const seriesRefs = useRef({ ai: null, python: null });
  const baselineRef = useRef(null);

  const [runStatus, setRunStatus] = useState('idle');
  const [logFilter, setLogFilter] = useState('all');
  const [keyOpen, setKeyOpen] = useState(false);
  const [keyExiting, setKeyExiting] = useState(false);
  const [keyInput, setKeyInput] = useState('');
  const [savingKey, setSavingKey] = useState(false);
  const keyTimerRef = useRef(null);
  const runTimerRef = useRef(null);

  useEffect(() => {
    return () => {
      clearTimeout(keyTimerRef.current);
      clearTimeout(runTimerRef.current);
    };
  }, []);

  const leaderboard = arena?.leaderboard || [];
  const competitors = arena?.competitors || {};
  const logs = arena?.logs || [];
  const autopilot = arena?.autopilot || {
    enabled: true,
    interval_minutes: 30,
    trading_style: 'SWING',
  };
  const tradingStyle = autopilot.trading_style === 'INTRADAY' ? 'INTRADAY' : 'SWING';
  const geminiConfigured = Boolean(arena?.gemini_configured);
  const botIntradayCount =
    (competitors?.ai?.intraday_positions?.length || 0) +
    (competitors?.python?.intraday_positions?.length || 0);
  const marketOpen = Boolean(arena?.market_clock?.market_open);

  const closeKeyPopover = () => {
    if (!keyOpen) return;
    setKeyExiting(true);
    clearTimeout(keyTimerRef.current);
    keyTimerRef.current = setTimeout(() => {
      setKeyOpen(false);
      setKeyExiting(false);
    }, 150);
  };

  // Overlaid 3-way Equity Curve Chart
  useEffect(() => {
    const container = chartContainerRef.current;
    if (!container) return;

    const chart = createChart(container, {
      width: container.clientWidth,
      height: container.clientHeight || 280,
      layout: {
        background: { type: ColorType.Solid, color: 'transparent' },
        textColor: '#64748B',
        fontFamily: '-apple-system, BlinkMacSystemFont, "SF Pro Text", Inter, sans-serif',
        fontSize: 11,
      },
      grid: {
        vertLines: { color: 'rgba(15, 23, 42, 0.045)' },
        horzLines: { color: 'rgba(15, 23, 42, 0.045)' },
      },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: {
          color: 'rgba(15, 23, 42, 0.2)',
          width: 1,
          style: LineStyle.Dashed,
          labelBackgroundColor: '#0F172A',
        },
        horzLine: {
          color: 'rgba(15, 23, 42, 0.2)',
          width: 1,
          style: LineStyle.Dashed,
          labelBackgroundColor: '#0F172A',
        },
      },
      handleScroll: {
        mouseWheel: true,
        pressedMouseMove: true,
        horzTouchDrag: true,
        vertTouchDrag: false,
      },
      handleScale: {
        axisPressedMouseMove: true,
        mouseWheel: true,
        pinch: true,
      },
      rightPriceScale: {
        borderColor: 'rgba(15, 23, 42, 0.08)',
        scaleMargins: { top: 0.14, bottom: 0.14 },
      },
      timeScale: {
        borderColor: 'rgba(15, 23, 42, 0.08)',
        timeVisible: true,
        secondsVisible: true,
        rightOffset: 4,
        tickMarkFormatter: (time, tickMarkType) =>
          formatChartTickMarket(time, tickMarkType, market),
      },
      localization: {
        timeFormatter: (time) => formatChartTimeMarket(time, market),
        priceFormatter: (price) => formatCurrency(price, { market }),
      },
    });

    seriesRefs.current.ai = chart.addLineSeries({
      color: COMPETITOR_META.ai.lineColor,
      lineWidth: 2,
      title: 'AI Agent',
    });
    seriesRefs.current.python = chart.addLineSeries({
      color: COMPETITOR_META.python.lineColor,
      lineWidth: 2,
      title: 'Python Quant',
    });

    chartRef.current = chart;

    const observer = new ResizeObserver((entries) => {
      if (!entries.length || !chartRef.current) return;
      const { width, height } = entries[0].contentRect;
      if (width > 0 && height > 0) {
        chartRef.current.applyOptions({ width, height });
      }
    });
    observer.observe(container);

    return () => {
      observer.disconnect();
      chart.remove();
      chartRef.current = null;
      seriesRefs.current = { ai: null, python: null };
      baselineRef.current = null;
    };
  }, [market]);

  useEffect(() => {
    const chart = chartRef.current;
    if (!chart) return;

    ['ai', 'python'].forEach((id) => {
      const series = seriesRefs.current[id];
      const curve = sanitizeSeriesData(competitors?.[id]?.simulation?.equity_curve || []);
      if (series) {
        try {
          series.setData(curve);
        } catch {
          // ignore transient chart render error
        }
      }
    });

    if (baselineRef.current && seriesRefs.current.ai) {
      try {
        seriesRefs.current.ai.removePriceLine(baselineRef.current);
      } catch {
        // ignore
      }
      baselineRef.current = null;
    }

    const startCap = Number(competitors?.ai?.starting_balance ?? 100000);
    if (seriesRefs.current.ai && startCap > 0) {
      baselineRef.current = seriesRefs.current.ai.createPriceLine({
        price: startCap,
        color: '#94A3B8',
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: `Start ${formatCurrency(startCap, { market, decimals: 0 })}`,
      });
    }

    chart.timeScale().fitContent();
  }, [competitors, market]);

  const handleRunTarget = async (target = 'all') => {
    if (runStatus === 'loading') return;
    clearTimeout(runTimerRef.current);
    setRunStatus('loading');
    try {
      const ok = await onRunCycle(target);
      if (ok) {
        setRunStatus('success');
        runTimerRef.current = setTimeout(() => setRunStatus('idle'), 1100);
      } else {
        setRunStatus('idle');
      }
    } catch {
      setRunStatus('idle');
    }
  };

  const handleSaveKey = async (e) => {
    e.preventDefault();
    const cleaned = keyInput.trim();
    if (!cleaned || savingKey) return;
    setSavingKey(true);
    try {
      await onSaveGeminiKey(cleaned);
      setKeyInput('');
      closeKeyPopover();
    } finally {
      setSavingKey(false);
    }
  };

  const filteredLogs = useMemo(() => {
    if (logFilter === 'all') return logs;
    return logs.filter((entry) => entry.competitor === logFilter);
  }, [logs, logFilter]);

  const marketTag = market === 'US' ? 'US 23/5 Equities' : 'NSE India';

  return (
    <div className="flex flex-col gap-3.5 sm:gap-4">
      {/* 1. AI vs. Python Head-to-Head Leaderboard */}
      <section className="grid grid-cols-1 gap-3.5 md:grid-cols-2">
        {leaderboard
          .filter((row) => row.id === 'ai' || row.id === 'python')
          .map((row, idx) => {
            const meta = COMPETITOR_META[row.id] || COMPETITOR_META.ai;
            const isPositive = row.total_return >= 0;
            const isLeader = row.rank === 1;
            return (
              <ScrollReveal key={row.id} index={idx}>
                <VelocityTiltCard maxTilt={3.0} className="h-full">
                  <div
                    className={`glass-panel rounded-2xl p-4 sm:p-5 h-full border ${
                      isLeader
                        ? row.id === 'ai'
                          ? 'border-indigo-500/30'
                          : 'border-amber-500/30'
                        : 'border-transparent'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        <div
                          className={`flex h-10 w-10 items-center justify-center rounded-xl border ${meta.pillBg}`}
                        >
                          {meta.icon}
                        </div>
                        <div>
                          <div className="flex items-center gap-2">
                            <h2 className="text-sm sm:text-base font-semibold text-slate-900">
                              {row.name}
                            </h2>
                            <span
                              key={`${row.id}-${row.rank}`}
                              className={`animate-badge-pop inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-mono font-semibold ${
                                isLeader
                                  ? 'bg-amber-500/15 text-amber-800 border border-amber-500/30'
                                  : 'bg-slate-900/[0.06] text-slate-600'
                              }`}
                            >
                              {isLeader && <Trophy className="h-2.5 w-2.5 text-amber-500" />}
                              #{row.rank} {isLeader ? 'Leader' : ''}
                            </span>
                          </div>
                          <p className="text-[11px] text-slate-500 truncate max-w-[260px]">
                            {row.subtitle}
                          </p>
                        </div>
                      </div>
                    </div>

                    <div className="mt-4 flex items-baseline justify-between">
                      <div>
                        <div className="text-[10px] uppercase tracking-wider text-slate-400">
                          Total Equity
                        </div>
                        <div className="text-2xl font-semibold tracking-tight text-slate-900">
                          <AnimatedNumber market={market} value={row.total_equity} />
                        </div>
                        {isUS && (
                          <div className="text-[11px] font-mono text-slate-400 tabular-nums">
                            {formatUsdInr(row.total_equity, usdInrRate)}
                          </div>
                        )}
                      </div>
                      <div
                        className={`text-right text-xs sm:text-sm font-semibold tabular-nums ${
                          isPositive ? 'text-emerald-600' : 'text-rose-600'
                        }`}
                      >
                        <div>{formatCurrency(row.total_return, { market, signed: true })}</div>
                        <div className="font-mono text-[11px]">
                          ({formatPercent(row.total_return_pct)})
                        </div>
                        {isUS && (
                          <div className="font-mono text-[10px] font-normal opacity-80">
                            {formatUsdInr(row.total_return, usdInrRate, { signed: true })}
                          </div>
                        )}
                      </div>
                    </div>

                    <div className="mt-3.5 grid grid-cols-4 gap-2 border-t border-slate-900/[0.06] pt-3 text-[11px]">
                      <div>
                        <div className="text-slate-400">Cash</div>
                        <div className="font-mono font-medium text-slate-700 tabular-nums">
                          {formatCurrency(row.cash_balance, { market, decimals: 0 })}
                        </div>
                        {isUS && (
                          <div className="font-mono text-[10px] text-slate-400 tabular-nums">
                            {formatUsdInr(row.cash_balance, usdInrRate)}
                          </div>
                        )}
                      </div>
                      <div>
                        <div className="text-slate-400">Positions</div>
                        <div className="font-mono font-medium text-slate-700 tabular-nums">
                          {row.open_positions} open
                        </div>
                      </div>
                      <div>
                        <div className="text-slate-400">Win Rate</div>
                        <div className="font-mono font-medium text-slate-700 tabular-nums">
                          {row.win_rate_pct > 0 ? `${row.win_rate_pct}%` : '—'}
                        </div>
                      </div>
                      <div className="text-right">
                        <div className="text-slate-400">Trades</div>
                        <div className="font-mono font-medium text-slate-700 tabular-nums">
                          {row.total_orders}
                        </div>
                      </div>
                    </div>
                  </div>
                </VelocityTiltCard>
              </ScrollReveal>
            );
          })}
      </section>

      {/* 2. Arena Controls + 2-Bot Equity Curve */}
      <ScrollReveal index={1}>
        <section className="grid grid-cols-1 gap-3.5 sm:gap-4 lg:grid-cols-12">
          <SpotlightCard className="lg:col-span-8">
            <div className="glass-panel rounded-2xl p-4 sm:p-5 flex flex-col h-full">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-900/[0.07]">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">
                    AI Agent vs. Python Quant ({marketTag})
                  </h2>
                  <p className="text-[11px] text-slate-500">
                    Autonomous bot battle on the live {marketTag} feed
                  </p>
                </div>
                <div className="flex items-center gap-3 text-[11px] font-medium">
                  <span className="inline-flex items-center gap-1.5 text-indigo-700">
                    <span className="h-2 w-2 rounded-full bg-indigo-600" />
                    AI Agent
                  </span>
                  <span className="inline-flex items-center gap-1.5 text-amber-700">
                    <span className="h-2 w-2 rounded-full bg-amber-600" />
                    Python Quant
                  </span>
                </div>
              </div>

              <div className="mt-3 h-[260px] sm:h-[300px] w-full">
                <div ref={chartContainerRef} className="h-full w-full" />
              </div>
            </div>
          </SpotlightCard>

          <SpotlightCard className="lg:col-span-4">
            <div className="glass-panel rounded-2xl p-4 sm:p-5 flex flex-col justify-between gap-4 h-full">
              <div className="space-y-3.5">
                <div className="flex items-center justify-between pb-3 border-b border-slate-900/[0.07]">
                  <div className="flex items-center gap-2">
                    <Bot className="h-4 w-4 text-[#0066FF]" />
                    <div>
                      <h2 className="text-sm font-semibold text-slate-900">
                        Autopilot &amp; Brain
                      </h2>
                      <p className="text-[11px] text-slate-500">
                        Runs every {autopilot.interval_minutes}m during {market} hours
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    <span
                      className={`text-[11px] font-semibold ${
                        autopilot.enabled ? 'text-[#0066FF]' : 'text-slate-400'
                      }`}
                    >
                      {autopilot.enabled ? 'ON' : 'OFF'}
                    </span>
                    <TactileToggle
                      checked={Boolean(autopilot.enabled)}
                      onChange={(next) =>
                        onToggleAutopilot(next, autopilot.interval_minutes, tradingStyle)
                      }
                      label="Toggle Arena Autopilot"
                      size="sm"
                    />
                  </div>
                </div>

                <div className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <SquashSegmentedControl
                      size="sm"
                      options={TRADING_STYLE_OPTIONS}
                      value={tradingStyle}
                      onChange={(nextStyle) => {
                        const suggestedInterval =
                          nextStyle === 'INTRADAY' && autopilot.interval_minutes === 30
                            ? 15
                            : nextStyle === 'SWING' && autopilot.interval_minutes === 15
                              ? 30
                              : autopilot.interval_minutes;
                        onToggleAutopilot(autopilot.enabled, suggestedInterval, nextStyle);
                      }}
                    />

                    <div className="flex items-center gap-1 rounded-xl bg-slate-900/[0.05] p-0.5 border border-slate-900/[0.07]">
                      {INTERVAL_OPTIONS.map((mins) => (
                        <button
                          key={mins}
                          type="button"
                          onClick={() => onToggleAutopilot(autopilot.enabled, mins, tradingStyle)}
                          className={`rounded-lg px-2 py-1 text-[11px] font-mono font-medium spring-transition ${
                            autopilot.interval_minutes === mins
                              ? 'bg-white text-slate-900 shadow-sm'
                              : 'text-slate-500 hover:text-slate-800'
                          }`}
                        >
                          {mins}m
                        </button>
                      ))}
                    </div>
                  </div>
                  {tradingStyle === 'INTRADAY' && (
                    <div className="flex items-center justify-between rounded-lg bg-indigo-500/[0.07] border border-indigo-500/20 px-2.5 py-1 text-[10px] text-indigo-700">
                      <span>MIS Long/Short ({isUS ? '4x' : '5x'}) · SL -1.5% / Tgt +3.2%</span>
                      <span className="font-mono font-semibold">
                        EOD {isUS ? '3:50 PM ET' : '3:15 PM IST'}
                      </span>
                    </div>
                  )}
                </div>

                <div className="glass-subpanel rounded-xl p-3 space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-slate-500">{market} Session</span>
                    <span className={`font-medium ${marketOpen ? 'text-[#0066FF]' : 'text-slate-700'}`}>
                      {marketOpen
                        ? `${arena?.market_clock?.market_status || 'OPEN'} (Autopilot Active)`
                        : 'CLOSED (Manual Run Available)'}
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-500">AI Brain</span>
                    <button
                      type="button"
                      onClick={() => {
                        if (keyOpen && !keyExiting) {
                          closeKeyPopover();
                        } else {
                          clearTimeout(keyTimerRef.current);
                          setKeyExiting(false);
                          setKeyOpen(true);
                        }
                      }}
                      className="underline-sweep inline-flex items-center gap-1 font-medium text-indigo-600"
                    >
                      <KeyRound className="h-3 w-3" />
                      <span>{geminiConfigured ? 'Gemini 3 Flash ✓' : 'Fallback (Add Key)'}</span>
                    </button>
                  </div>
                  <div className="flex items-center justify-between gap-3">
                    <span className="text-slate-500 whitespace-nowrap">Market Regime</span>
                    <span
                      className={`font-mono text-[11px] font-semibold whitespace-nowrap ${
                        arena?.market_regime?.regime === 'BULLISH'
                          ? 'text-emerald-600'
                          : arena?.market_regime?.regime === 'BEARISH'
                            ? 'text-rose-600'
                            : 'text-amber-600'
                      }`}
                    >
                      {arena?.market_regime?.index_name || (market === 'US' ? 'S&P 500' : 'NIFTY 50')} ·{' '}
                      {arena?.market_regime?.regime || 'NEUTRAL'}
                    </span>
                  </div>
                  <div className="flex items-center justify-between gap-3">
                    <span className="text-slate-500 whitespace-nowrap">Last Cycle</span>
                    <span className="font-mono text-[11px] text-slate-700 text-right whitespace-nowrap">
                      {autopilot.last_run_at ? (
                        (() => {
                          const ts = formatTimestampDual(autopilot.last_run_at, market);
                          return (
                            <>
                              <div>{ts.primary}</div>
                              {ts.ist && <div className="text-[10px] text-sky-700">{ts.ist}</div>}
                            </>
                          );
                        })()
                      ) : (
                        'Not run yet'
                      )}
                    </span>
                  </div>
                  <div className="flex items-center justify-between gap-3">
                    <span className="text-slate-500 whitespace-nowrap">Next Execution</span>
                    <span className="font-mono text-[11px] text-slate-700 text-right whitespace-nowrap">
                      {!autopilot.enabled ? (
                        <span className="text-slate-400">Paused (Autopilot OFF)</span>
                      ) : autopilot.next_run_at ? (
                        (() => {
                          const ts = formatTimestampDual(autopilot.next_run_at, market);
                          return (
                            <>
                              <div className="font-medium text-[#0066FF]">{ts.primary}</div>
                              {ts.ist && <div className="text-[10px] text-sky-700">{ts.ist}</div>}
                            </>
                          );
                        })()
                      ) : (
                        'Scheduling…'
                      )}
                    </span>
                  </div>
                </div>

                {keyOpen && (
                  <form
                    onSubmit={handleSaveKey}
                    className={`glass-subpanel origin-top rounded-xl p-3 space-y-2 ${
                      keyExiting ? 'animate-menu-exit' : 'animate-menu-pop'
                    }`}
                  >
                    <label className="block text-[11px] font-medium text-slate-700">
                      Gemini API Key (shared across IN &amp; US, gitignored)
                    </label>
                    <input
                      type="password"
                      value={keyInput}
                      onChange={(e) => setKeyInput(e.target.value)}
                      placeholder="AIza..."
                      className="glass-input w-full rounded-lg px-3 py-2 text-base sm:text-xs font-mono text-slate-900"
                    />
                    <div className="flex justify-end gap-2">
                      <button
                        type="button"
                        onClick={closeKeyPopover}
                        className="glass-pill rounded-lg px-2.5 py-1 text-xs text-slate-600"
                      >
                        Cancel
                      </button>
                      <button
                        type="submit"
                        disabled={!keyInput.trim() || savingKey}
                        className="rounded-lg bg-[#0066FF] px-3 py-1 text-xs font-semibold text-white hover:bg-[#0055D6] disabled:opacity-40"
                      >
                        {savingKey ? 'Saving…' : 'Save Key'}
                      </button>
                    </div>
                  </form>
                )}
              </div>

              <div className="space-y-2.5 pt-2 border-t border-slate-900/[0.07]">
                <ProgressMorphButton
                  type="button"
                  onClick={() => handleRunTarget('all')}
                  status={runStatus}
                  tone="blue"
                  idleLabel={
                    <span className="inline-flex items-center gap-1.5">
                      <Play className="h-3.5 w-3.5" />
                      Run {market} AI + Python Now
                    </span>
                  }
                  loadingLabel={`Researching ${market} Market…`}
                  successLabel="Cycle Complete"
                />

                <div className="grid grid-cols-3 gap-2">
                  <MagneticButton
                    type="button"
                    disabled={runStatus === 'loading'}
                    onClick={() => handleRunTarget('ai')}
                    className="glass-pill rounded-xl py-2 text-xs font-medium text-indigo-700 disabled:opacity-40"
                  >
                    Run AI Only
                  </MagneticButton>
                  <MagneticButton
                    type="button"
                    disabled={runStatus === 'loading'}
                    onClick={() => handleRunTarget('python')}
                    className="glass-pill rounded-xl py-2 text-xs font-medium text-amber-700 disabled:opacity-40"
                  >
                    Run Python
                  </MagneticButton>
                  <MagneticButton
                    type="button"
                    onClick={() => onResetBots()}
                    className="glass-pill rounded-xl py-2 text-xs font-medium text-rose-600"
                  >
                    Reset Bots
                  </MagneticButton>
                </div>
                {botIntradayCount > 0 && onSquareOffIntraday && (
                  <MagneticButton
                    type="button"
                    onClick={() => onSquareOffIntraday('bots')}
                    className="w-full rounded-xl bg-rose-500/12 border border-rose-500/30 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-500/20 spring-transition"
                  >
                    Square Off Bot MIS Positions ({botIntradayCount})
                  </MagneticButton>
                )}
              </div>
            </div>
          </SpotlightCard>
        </section>
      </ScrollReveal>

      {/* 3. Bot Holdings Quick View */}
      <ScrollReveal index={2}>
        <section className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
          {['ai', 'python'].map((id) => {
            const delivList = (competitors?.[id]?.positions || []).map((p) => ({
              ...p,
              _isIntraday: false,
            }));
            const intraList = (competitors?.[id]?.intraday_positions || []).map((p) => ({
              ...p,
              _isIntraday: true,
            }));
            const posList = [...intraList, ...delivList];
            const title = id === 'ai' ? 'AI Agent Holdings' : 'Python Quant Holdings';
            const meta = COMPETITOR_META[id];
            return (
              <SpotlightCard key={id}>
                <div className="glass-panel rounded-2xl p-4 sm:p-5 h-full">
                  <div className="flex items-center justify-between pb-3 border-b border-slate-900/[0.07]">
                    <div className="flex items-center gap-2">
                      {meta.icon}
                      <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
                    </div>
                    <span className="animate-badge-pop rounded-full bg-slate-900/[0.05] px-2 py-0.5 text-[10px] font-mono text-slate-600">
                      {posList.length} open
                    </span>
                  </div>

                  {posList.length === 0 ? (
                    <div className="py-6 text-center text-xs text-slate-500">
                      No open {market} positions yet. Click &ldquo;Run {market} AI + Python Now&rdquo; above.
                    </div>
                  ) : (
                    <div className="mt-2.5 divide-y divide-slate-900/[0.06]">
                      {posList.map((pos, idx) => {
                        const pnlPos = pos.unrealized_pnl >= 0;
                        const avgPx = pos._isIntraday ? pos.avg_entry_price : pos.avg_buy_price;
                        return (
                          <button
                            key={`${pos.ticker}-${pos.product || 'DELIVERY'}`}
                            type="button"
                            style={{ '--row-i': idx }}
                            onClick={() => onSelectStockInTerminal(pos.ticker)}
                            className="stagger-row group flex w-full items-center justify-between py-2.5 text-left text-xs hover:bg-slate-900/[0.03] rounded-lg px-2 spring-transition"
                          >
                            <div>
                              <div className="flex items-center gap-1.5">
                                <span className="underline-sweep font-semibold text-slate-900">
                                  {shortTicker(pos.ticker)}
                                </span>
                                {pos._isIntraday && (
                                  <span
                                    className={`rounded-md px-1.5 py-0.5 text-[9px] font-semibold border ${
                                      pos.direction === 'SHORT'
                                        ? 'bg-rose-500/12 text-rose-700 border-rose-500/25'
                                        : 'bg-indigo-500/12 text-indigo-700 border-indigo-500/25'
                                    }`}
                                  >
                                    MIS {pos.direction}
                                  </span>
                                )}
                              </div>
                              <div className="text-[11px] text-slate-500">
                                {pos.quantity} sh · Avg {formatCurrency(avgPx, { market })}
                              </div>
                            </div>
                            <div className="text-right font-mono tabular-nums whitespace-nowrap">
                              <div className="font-medium text-slate-900">
                                {pos._isIntraday
                                  ? `Margin ${formatCurrency(pos.margin_blocked, { market })}`
                                  : formatCurrency(pos.market_value, { market })}
                                {isUS && (
                                  <span className="ml-1.5 text-[10px] font-normal text-slate-400">
                                    {formatUsdInr(
                                      pos._isIntraday ? pos.margin_blocked : pos.market_value,
                                      usdInrRate
                                    )}
                                  </span>
                                )}
                              </div>
                              <div className={pnlPos ? 'text-emerald-600' : 'text-rose-600'}>
                                {formatCurrency(pos.unrealized_pnl, { market, signed: true })} (
                                {formatPercent(pos.unrealized_pnl_pct)})
                                {isUS
                                  ? ` · ${formatUsdInr(pos.unrealized_pnl, usdInrRate, { signed: true })}`
                                  : ''}
                              </div>
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              </SpotlightCard>
            );
          })}
        </section>
      </ScrollReveal>

      {/* 3.5 Bot Sell-Off Liquidation & Bank Credit Breakdown */}
      <ScrollReveal index={3}>
        <div className="space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2 px-1">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Bot Instant Sell-Off Payout (Live Credit to Bank After Deductions)
              </h2>
              <p className="text-[11px] text-slate-500">
                Live net liquidation proceeds if each bot exits all current Delivery &amp; MIS holdings right now (Profit or Loss)
              </p>
            </div>
          </div>
          <section className="grid grid-cols-1 gap-3.5 lg:grid-cols-2">
            <LiquidationCard
              market={market}
              usdInrRate={usdInrRate}
              title="Velox AI Agent · Liquidation Payout"
              subtitle="Cash + Sell Proceeds − Brokerage, STT, Exch/SEBI, GST & DP"
              icon={COMPETITOR_META.ai.icon}
              summary={competitors?.ai?.liquidation_summary}
              compact
              onSelectSymbol={onSelectStockInTerminal}
            />
            <LiquidationCard
              market={market}
              usdInrRate={usdInrRate}
              title="Python Quant · Liquidation Payout"
              subtitle="Cash + Sell Proceeds − Brokerage, STT, Exch/SEBI, GST & DP"
              icon={COMPETITOR_META.python.icon}
              summary={competitors?.python?.liquidation_summary}
              compact
              onSelectSymbol={onSelectStockInTerminal}
            />
          </section>
        </div>
      </ScrollReveal>

      {/* 4. Live Market Research & Decision Feed (Filter Reflow + Accordion Glide) */}
      <ScrollReveal index={4}>
        <SpotlightCard>
          <section className="glass-panel rounded-2xl p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-3 pb-3.5 border-b border-slate-900/[0.07]">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  Market Research &amp; Execution Log
                </h2>
                <p className="text-[11px] text-slate-500">
                  Technical signals and AI research memos behind {market} decisions
                </p>
              </div>
              <SquashSegmentedControl
                size="sm"
                options={LOG_FILTERS}
                value={logFilter}
                onChange={setLogFilter}
              />
            </div>

            {filteredLogs.length === 0 ? (
              <div className="py-10 text-center text-xs text-slate-500">
                No research cycles run for {market} yet. Click &ldquo;Run {market} AI + Python Now&rdquo; above.
              </div>
            ) : (
              <div
                key={`${market}-${logFilter}`}
                className="mt-3 space-y-2.5 max-h-[480px] overflow-y-auto pr-1"
              >
                {filteredLogs.map((entry, idx) => {
                  const isAi = entry.competitor === 'ai';
                  const actionTone =
                    entry.action === 'BUY'
                      ? 'bg-emerald-500/12 text-emerald-700 border-emerald-500/25'
                      : entry.action === 'SELL'
                        ? 'bg-rose-500/12 text-rose-700 border-rose-500/25'
                        : 'bg-slate-900/[0.05] text-slate-600 border-slate-900/[0.08]';

                  return (
                    <div
                      key={`${entry.timestamp}-${entry.competitor}-${entry.ticker}-${idx}`}
                      style={{ '--row-i': idx }}
                      className="stagger-row glass-subpanel rounded-2xl p-3.5 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold border ${
                              isAi ? COMPETITOR_META.ai.pillBg : COMPETITOR_META.python.pillBg
                            }`}
                          >
                            {isAi ? 'AI Agent' : 'Python Quant'}
                          </span>

                          <button
                            type="button"
                            onClick={() => onSelectStockInTerminal(entry.ticker)}
                            className="underline-sweep font-semibold text-slate-900"
                          >
                            {shortTicker(entry.ticker)}
                          </button>

                          <span
                            className={`rounded-md px-2 py-0.5 text-[10px] font-semibold border ${actionTone}`}
                          >
                            {entry.action}
                            {entry.executed && entry.quantity > 0 ? ` ${entry.quantity} sh` : ''}
                          </span>

                          <span className="font-mono text-[11px] text-slate-600 whitespace-nowrap">
                            @ {formatCurrency(entry.price, { market })}
                            {isUS ? ` (${formatUsdInr(entry.price, usdInrRate)})` : ''}
                          </span>
                        </div>

                        <span className="font-mono text-[10px] text-slate-400 text-right whitespace-nowrap">
                          {(() => {
                            const ts = formatTimestampDual(entry.timestamp, market);
                            return ts.ist ? `${ts.primary} · ${ts.ist}` : ts.primary;
                          })()}
                        </span>
                      </div>

                      <p className="mt-2 text-slate-700 leading-relaxed">{entry.thesis}</p>

                      {entry.risk_note && (
                        <p className="mt-1 text-[11px] text-slate-500">
                          <span className="font-medium text-slate-600">Risk:</span> {entry.risk_note}
                        </p>
                      )}

                      {entry.lesson && (
                        <p className="mt-1 text-[11px] text-indigo-700 bg-indigo-500/[0.06] border border-indigo-500/15 rounded-lg px-2 py-1">
                          <span className="font-semibold">Lesson:</span> {entry.lesson}
                        </p>
                      )}

                      <AccordionGlide label="Technicals & Headlines">
                        <div className="pt-2 space-y-1.5 border-t border-slate-900/[0.06] mt-1.5">
                          <div className="flex flex-wrap items-center gap-3 text-[10px] font-mono text-slate-500">
                            {entry.rsi_14 !== null && entry.rsi_14 !== undefined && (
                              <span>RSI-14: {entry.rsi_14}</span>
                            )}
                            {(entry.ema_20 || entry.sma_20) && (
                              <span>
                                {entry.ema_20 ? '20EMA' : 'SMA20'}:{' '}
                                {formatCurrency(entry.ema_20 || entry.sma_20, { market })}
                              </span>
                            )}
                            {entry.sma_200 && (
                              <span>200SMA: {formatCurrency(entry.sma_200, { market })}</span>
                            )}
                            {entry.vwap && (
                              <span>VWAP: {formatCurrency(entry.vwap, { market })}</span>
                            )}
                            {entry.stop_loss_price && (
                              <span className="text-rose-600">
                                SL: {formatCurrency(entry.stop_loss_price, { market })}
                              </span>
                            )}
                            {entry.target_price && (
                              <span className="text-emerald-600">
                                Target: {formatCurrency(entry.target_price, { market })}
                              </span>
                            )}
                            {entry.charges > 0 && (
                              <span>Fee: {formatCurrency(entry.charges, { market })}</span>
                            )}
                            {entry.pe_ratio && <span>P/E: {entry.pe_ratio}</span>}
                            {entry.confidence && <span>Confidence: {entry.confidence}%</span>}
                            {entry.score !== undefined && <span>Quant Score: {entry.score}</span>}
                            {entry.engine && <span>Engine: {entry.engine}</span>}
                          </div>
                          {Array.isArray(entry.headlines) && entry.headlines.length > 0 && (
                            <ul className="list-disc pl-4 text-[11px] text-slate-600 space-y-0.5">
                              {entry.headlines.map((h, hIdx) => (
                                <li key={hIdx}>{h}</li>
                              ))}
                            </ul>
                          )}
                        </div>
                      </AccordionGlide>
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        </SpotlightCard>
      </ScrollReveal>
    </div>
  );
}
