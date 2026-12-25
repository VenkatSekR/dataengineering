import { useEffect, useMemo, useRef, useState } from 'react';
import { ColorType, CrosshairMode, LineStyle, createChart } from 'lightweight-charts';
import {
  ArrowUpRight,
  Award,
  Download,
  PieChart,
  RotateCcw,
  TrendingUp,
} from 'lucide-react';
import AnimatedNumber from './AnimatedNumber';
import LiquidationCard from './LiquidationCard';
import {
  MagneticButton,
  ScrollReveal,
  SpotlightCard,
  SquashSegmentedControl,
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

const ALLOCATION_COLORS = [
  'bg-[#0066FF]',
  'bg-sky-500',
  'bg-indigo-500',
  'bg-amber-500',
  'bg-rose-500',
  'bg-cyan-500',
];

const LEDGER_FILTERS = [
  { value: 'ALL', label: 'All Trades' },
  { value: 'BUY', label: 'Buys' },
  { value: 'SELL', label: 'Sells' },
];

export default function PortfolioView({
  market = 'IN',
  usdInrRate = DEFAULT_USD_INR,
  portfolio,
  onSelectStockInTerminal,
  onOpenReset,
  onSquareOffIntraday,
}) {
  const isUS = market === 'US';
  const chartContainerRef = useRef(null);
  const chartRef = useRef(null);
  const areaSeriesRef = useRef(null);
  const baselineRef = useRef(null);

  const [ledgerFilter, setLedgerFilter] = useState('ALL');
  const [ledgerSearch, setLedgerSearch] = useState('');

  const sim = portfolio?.simulation || {};
  const startingBalance = Number(sim.starting_balance ?? portfolio?.starting_balance ?? 100000);
  const totalEquity = Number(sim.total_equity ?? portfolio?.total_equity ?? startingBalance);
  const totalReturn = Number(sim.total_return ?? totalEquity - startingBalance);
  const totalReturnPct = Number(
    sim.total_return_pct ??
      (startingBalance > 0 ? (totalReturn / startingBalance) * 100 : 0)
  );
  const realizedPnl = Number(sim.realized_pnl ?? 0);
  const unrealizedPnl = Number(portfolio?.unrealized_pnl ?? 0);
  const deliveryPositions = portfolio?.positions || [];
  const intradayPositions = portfolio?.intraday_positions || [];
  const positions = [
    ...intradayPositions.map((p) => ({ ...p, _isIntraday: true })),
    ...deliveryPositions.map((p) => ({ ...p, _isIntraday: false })),
  ];
  const orders = portfolio?.orders || [];
  const allocation = sim.allocation || [];
  const equityCurve = sim.equity_curve || [];

  const returnPositive = totalReturn >= 0;

  useEffect(() => {
    const container = chartContainerRef.current;
    if (!container) return;

    const chart = createChart(container, {
      width: container.clientWidth,
      height: container.clientHeight || 270,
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

    const areaSeries = chart.addAreaSeries({
      lineColor: '#059669',
      topColor: 'rgba(5, 150, 105, 0.22)',
      bottomColor: 'rgba(5, 150, 105, 0.0)',
      lineWidth: 2,
    });

    chartRef.current = chart;
    areaSeriesRef.current = areaSeries;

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
      areaSeriesRef.current = null;
      baselineRef.current = null;
    };
  }, [market]);

  useEffect(() => {
    const chart = chartRef.current;
    const series = areaSeriesRef.current;
    if (!chart || !series) return;

    const lineColor = returnPositive ? '#059669' : '#E11D48';
    series.applyOptions({
      lineColor,
      topColor: returnPositive ? 'rgba(5, 150, 105, 0.24)' : 'rgba(225, 29, 72, 0.22)',
      bottomColor: returnPositive ? 'rgba(5, 150, 105, 0.0)' : 'rgba(225, 29, 72, 0.0)',
    });

    const cleanCurve = sanitizeSeriesData(equityCurve);
    try {
      series.setData(cleanCurve);
      if (cleanCurve.length > 0) {
        chart.timeScale().fitContent();
      }
    } catch {
      // ignore transient chart error
    }

    if (baselineRef.current) {
      try {
        series.removePriceLine(baselineRef.current);
      } catch {
        // ignore
      }
      baselineRef.current = null;
    }

    if (startingBalance > 0) {
      baselineRef.current = series.createPriceLine({
        price: startingBalance,
        color: '#64748B',
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: 'Start Capital',
      });
    }
  }, [equityCurve, startingBalance, returnPositive]);

  const filteredOrders = useMemo(() => {
    const q = ledgerSearch.trim().toUpperCase();
    return orders.filter((ord) => {
      if (ledgerFilter !== 'ALL' && ord.side !== ledgerFilter) return false;
      if (q && !ord.ticker.toUpperCase().includes(q)) return false;
      return true;
    });
  }, [orders, ledgerFilter, ledgerSearch]);

  const handleExportCSV = () => {
    const currCode = market === 'US' ? 'USD' : 'INR';
    const header = [
      'Order ID',
      'Market',
      'Timestamp',
      'Side',
      'Ticker',
      'Quantity',
      `Price (${currCode})`,
      `Total (${currCode})`,
      `Realized P&L (${currCode})`,
      'Price Source',
      'Market Status',
    ];
    const rows = orders.map((o) => [
      o.id,
      market,
      o.timestamp,
      o.side,
      o.ticker,
      o.quantity,
      o.price,
      o.total,
      o.realized_pnl ?? '',
      o.price_source ?? '',
      o.market_status ?? '',
    ]);
    const csv = [header, ...rows]
      .map((r) => r.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(','))
      .join('\n');

    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `velox_${market.toLowerCase()}_simulation_ledger.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  const cashPct = totalEquity > 0 ? ((portfolio?.cash_balance ?? 0) / totalEquity) * 100 : 100;

  return (
    <div className="flex flex-col gap-3.5 sm:gap-4">
      {/* 0. Top Human Portfolio Control Strip */}
      <div className="glass-panel rounded-2xl px-4 py-3 sm:px-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-sm sm:text-base font-semibold text-slate-900">
              My Human Portfolio ({market === 'US' ? 'US 23/5' : 'India NSE'})
            </h1>
            <span className="rounded-full bg-[#0066FF]/10 border border-[#0066FF]/25 px-2 py-0.5 text-[10px] font-semibold text-[#0055D6]">
              Personal Account
            </span>
          </div>
          <p className="text-[11px] text-slate-500">
            Live portfolio performance, instant bank liquidation payout &amp; dedicated account reset
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {intradayPositions.length > 0 && onSquareOffIntraday && (
            <MagneticButton
              type="button"
              onClick={() => onSquareOffIntraday('human')}
              className="rounded-xl bg-amber-500/12 border border-amber-500/30 px-3 py-1.5 text-xs font-semibold text-amber-800 hover:bg-amber-500/20 spring-transition"
            >
              Square Off MIS ({intradayPositions.length})
            </MagneticButton>
          )}
          <MagneticButton
            type="button"
            onClick={onOpenReset}
            className="rounded-xl bg-rose-500/12 border border-rose-500/30 flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-500/20 spring-transition"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span>Reset Human Account</span>
          </MagneticButton>
        </div>
      </div>

      {/* 1. Simulation Headline KPI Grid */}
      <section className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <ScrollReveal index={0}>
          <VelocityTiltCard maxTilt={3.2} className="h-full">
            <div className="glass-panel rounded-2xl p-4 sm:p-5 h-full">
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span>Total Portfolio Equity</span>
                <span className="animate-badge-pop rounded-full bg-slate-900/[0.05] px-2 py-0.5 text-[10px] font-mono text-slate-600">
                  Start {formatCurrency(startingBalance, { market, decimals: 0 })}
                </span>
              </div>
              <div className="mt-2 text-2xl font-semibold tracking-tight text-slate-900">
                <AnimatedNumber market={market} value={totalEquity} />
              </div>
              {isUS && (
                <div className="text-[11px] font-mono text-slate-400 tabular-nums">
                  {formatUsdInr(totalEquity, usdInrRate)}
                </div>
              )}
              <div
                className={`mt-1 text-xs font-semibold tabular-nums ${
                  returnPositive ? 'text-emerald-600' : 'text-rose-600'
                }`}
              >
                {formatCurrency(totalReturn, { market, signed: true })} (
                {formatPercent(totalReturnPct)}) overall
                {isUS ? ` · ${formatUsdInr(totalReturn, usdInrRate, { signed: true })}` : ''}
              </div>
            </div>
          </VelocityTiltCard>
        </ScrollReveal>

        <ScrollReveal index={1}>
          <VelocityTiltCard maxTilt={3.2} className="h-full">
            <div className="glass-panel rounded-2xl p-4 sm:p-5 h-full">
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span>Cash Reserve</span>
                <span className="font-mono text-[11px] text-slate-500 tabular-nums">
                  {cashPct.toFixed(1)}% free
                </span>
              </div>
              <div className="mt-2 text-2xl font-semibold tracking-tight text-slate-900">
                <AnimatedNumber market={market} value={portfolio?.cash_balance ?? 0} />
              </div>
              {isUS && (
                <div className="text-[11px] font-mono text-slate-400 tabular-nums">
                  {formatUsdInr(portfolio?.cash_balance ?? 0, usdInrRate)}
                </div>
              )}
              <div className="mt-1 text-xs text-slate-500 tabular-nums">
                Market Value Held: {formatCurrency(portfolio?.market_value ?? 0, { market })}
                {isUS ? ` (${formatUsdInr(portfolio?.market_value ?? 0, usdInrRate)})` : ''}
              </div>
            </div>
          </VelocityTiltCard>
        </ScrollReveal>

        <ScrollReveal index={2}>
          <VelocityTiltCard maxTilt={3.2} className="h-full">
            <div className="glass-panel rounded-2xl p-4 sm:p-5 h-full">
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span>Realized P&amp;L (Closed)</span>
                <span className="font-mono text-[11px] text-slate-500">
                  {sim.closed_trades ?? 0} closed
                </span>
              </div>
              <div
                className={`mt-2 text-2xl font-semibold tracking-tight ${
                  realizedPnl >= 0 ? 'text-emerald-600' : 'text-rose-600'
                }`}
              >
                <AnimatedNumber market={market} value={realizedPnl} signed />
              </div>
              {isUS && (
                <div className="text-[11px] font-mono text-slate-400 tabular-nums">
                  {formatUsdInr(realizedPnl, usdInrRate, { signed: true })}
                </div>
              )}
              <div className="mt-1 text-xs text-slate-500 tabular-nums">
                Win Rate: {sim.closed_trades > 0 ? `${sim.win_rate_pct ?? 0}%` : 'No closed sells yet'}
              </div>
            </div>
          </VelocityTiltCard>
        </ScrollReveal>

        <ScrollReveal index={3}>
          <VelocityTiltCard maxTilt={3.2} className="h-full">
            <div className="glass-panel rounded-2xl p-4 sm:p-5 h-full">
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span>Unrealized P&amp;L (Open)</span>
                <span className="font-mono text-[11px] text-slate-500">
                  {positions.length} active
                </span>
              </div>
              <div
                className={`mt-2 text-2xl font-semibold tracking-tight ${
                  unrealizedPnl >= 0 ? 'text-emerald-600' : 'text-rose-600'
                }`}
              >
                <AnimatedNumber market={market} value={unrealizedPnl} signed />
              </div>
              {isUS && (
                <div className="text-[11px] font-mono text-slate-400 tabular-nums">
                  {formatUsdInr(unrealizedPnl, usdInrRate, { signed: true })}
                </div>
              )}
              <div className="mt-1 text-xs text-slate-500 tabular-nums">
                Cost Basis: {formatCurrency(portfolio?.invested_value ?? 0, { market })}
                {isUS ? ` (${formatUsdInr(portfolio?.invested_value ?? 0, usdInrRate)})` : ''}
              </div>
            </div>
          </VelocityTiltCard>
        </ScrollReveal>
      </section>

      {/* 1.5 Live Sell-Off Liquidation & Bank Credit Breakdown */}
      <ScrollReveal index={1}>
        <LiquidationCard
          market={market}
          usdInrRate={usdInrRate}
          title="Live Sell-Off Payout to Bank"
          subtitle="Total liquid cash credited if you sell all current Delivery & Intraday holdings right now"
          summary={portfolio?.liquidation_summary}
          onSelectSymbol={onSelectStockInTerminal}
        />
      </ScrollReveal>

      {/* 2. Equity Curve + Allocation & Scorecard */}
      <ScrollReveal index={1}>
        <section className="grid grid-cols-1 gap-3.5 sm:gap-4 lg:grid-cols-12">
          <SpotlightCard className="lg:col-span-8">
            <div className="glass-panel rounded-2xl p-4 sm:p-5 flex flex-col h-full">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-900/[0.07]">
                <div className="flex items-center gap-2">
                  <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#0066FF]/12 border border-[#0066FF]/25">
                    <TrendingUp className="h-4 w-4 text-[#0066FF]" />
                  </div>
                  <div>
                    <h2 className="text-sm font-semibold text-slate-900">
                      {market === 'US' ? 'US Equities' : 'India NSE'} Simulation Equity Curve
                    </h2>
                    <p className="text-[11px] text-slate-500">
                      Tracks your total account value across every executed order vs starting capital
                    </p>
                  </div>
                </div>

                <MagneticButton
                  type="button"
                  onClick={onOpenReset}
                  className="rounded-xl bg-rose-500/10 border border-rose-500/25 flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-500/15 spring-transition"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  <span>Reset My Account</span>
                </MagneticButton>
              </div>

              <div className="mt-3 h-[250px] sm:h-[280px] w-full">
                <div ref={chartContainerRef} className="h-full w-full" />
              </div>
            </div>
          </SpotlightCard>

          <SpotlightCard className="lg:col-span-4">
            <div className="glass-panel rounded-2xl p-4 sm:p-5 flex flex-col justify-between gap-4 h-full">
              <div>
                <div className="flex items-center gap-2 pb-3 border-b border-slate-900/[0.07]">
                  <PieChart className="h-4 w-4 text-sky-600" />
                  <h2 className="text-sm font-semibold text-slate-900">Capital Allocation</h2>
                </div>

                <div className="mt-3.5 flex h-3 w-full overflow-hidden rounded-full bg-slate-900/[0.06] p-0.5 gap-0.5">
                  {allocation.map((item, idx) => (
                    <div
                      key={item.label}
                      style={{ width: `${Math.max(item.pct, 2)}%` }}
                      title={`${item.label}: ${item.pct}%`}
                      className={`h-full rounded-full spring-transition ${
                        item.is_cash
                          ? 'bg-slate-300'
                          : ALLOCATION_COLORS[idx % ALLOCATION_COLORS.length]
                      }`}
                    />
                  ))}
                </div>

                <div className="mt-3 space-y-2 max-h-[155px] overflow-y-auto pr-1">
                  {allocation.map((item, idx) => (
                    <button
                      key={item.label}
                      type="button"
                      disabled={item.is_cash}
                      style={{ '--row-i': idx }}
                      onClick={() =>
                        !item.is_cash && item.ticker && onSelectStockInTerminal(item.ticker)
                      }
                      className={`stagger-row group flex w-full items-center justify-between rounded-xl px-2.5 py-1.5 text-xs text-left ${
                        item.is_cash
                          ? 'cursor-default text-slate-600'
                          : 'hover:bg-slate-900/[0.04] text-slate-800 cursor-pointer spring-transition'
                      }`}
                    >
                      <div className="flex items-center gap-2">
                        <span
                          className={`h-2.5 w-2.5 rounded-full ${
                            item.is_cash
                              ? 'bg-slate-400'
                              : ALLOCATION_COLORS[idx % ALLOCATION_COLORS.length]
                          }`}
                        />
                        <span className={item.is_cash ? 'font-medium' : 'underline-sweep font-medium'}>
                          {item.label}
                        </span>
                      </div>
                      <div className="text-right font-mono tabular-nums whitespace-nowrap">
                        <div className="flex items-center justify-end gap-2">
                          <span className="text-slate-500">{item.pct}%</span>
                          <span className="font-semibold text-slate-900">
                            {formatCurrency(item.value, { market, decimals: 0 })}
                          </span>
                        </div>
                        {isUS && (
                          <div className="text-[10px] text-slate-400">
                            {formatUsdInr(item.value, usdInrRate)}
                          </div>
                        )}
                      </div>
                    </button>
                  ))}
                </div>
              </div>

              <div className="glass-subpanel rounded-xl p-3.5 space-y-2 text-xs">
                <div className="flex items-center gap-1.5 font-semibold text-slate-800 pb-1 border-b border-slate-900/[0.06]">
                  <Award className="h-3.5 w-3.5 text-emerald-600" />
                  <span>Simulation Scorecard</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Total Orders</span>
                  <span className="font-mono text-slate-800 tabular-nums">
                    {sim.total_orders ?? 0} ({sim.buy_orders ?? 0}B / {sim.sell_orders ?? 0}S)
                  </span>
                </div>
                <div className="flex items-start justify-between">
                  <span className="text-slate-500">Total Turnover</span>
                  <div className="text-right font-mono tabular-nums whitespace-nowrap">
                    <div className="text-slate-800">
                      {formatCurrency(sim.total_turnover ?? 0, { market })}
                    </div>
                    {isUS && (
                      <div className="text-[10px] text-slate-400">
                        {formatUsdInr(sim.total_turnover ?? 0, usdInrRate)}
                      </div>
                    )}
                  </div>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Best Closed Trade</span>
                  <span className="font-mono text-emerald-600 tabular-nums">
                    {sim.best_trade
                      ? `${shortTicker(sim.best_trade.ticker)} ${formatCurrency(
                          sim.best_trade.realized_pnl,
                          { market, signed: true }
                        )}`
                      : '—'}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Worst Closed Trade</span>
                  <span className="font-mono text-rose-600 tabular-nums">
                    {sim.worst_trade
                      ? `${shortTicker(sim.worst_trade.ticker)} ${formatCurrency(
                          sim.worst_trade.realized_pnl,
                          { market, signed: true }
                        )}`
                      : '—'}
                  </span>
                </div>
              </div>
            </div>
          </SpotlightCard>
        </section>
      </ScrollReveal>

      {/* 3. Open Holdings Breakdown */}
      <ScrollReveal index={2}>
        <SpotlightCard>
          <section className="glass-panel rounded-2xl p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-900/[0.07]">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">Open Positions</h2>
                <p className="text-[11px] text-slate-500">
                  Click any holding to jump straight to its chart &amp; order ticket
                </p>
              </div>
              <div className="flex items-center gap-2">
                {intradayPositions.length > 0 && onSquareOffIntraday && (
                  <MagneticButton
                    type="button"
                    onClick={() => onSquareOffIntraday('human')}
                    className="rounded-xl bg-rose-500/12 border border-rose-500/30 px-3 py-1 text-[11px] font-semibold text-rose-700 hover:bg-rose-500/20 spring-transition"
                  >
                    Square Off All MIS ({intradayPositions.length})
                  </MagneticButton>
                )}
                <span className="animate-badge-pop rounded-full bg-slate-900/[0.05] px-2.5 py-1 text-[11px] font-mono text-slate-600">
                  {positions.length} position{positions.length === 1 ? '' : 's'}
                </span>
              </div>
            </div>

            {positions.length === 0 ? (
              <div className="py-8 text-center text-xs text-slate-500">
                No open positions right now. Switch to Terminal to place a paper buy order.
              </div>
            ) : (
              <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {positions.map((pos, idx) => {
                  const pnlPos = pos.unrealized_pnl >= 0;
                  const deployedVal = pos._isIntraday ? Number(pos.margin_blocked || 0) : pos.market_value;
                  const weight = totalEquity > 0 ? (deployedVal / totalEquity) * 100 : 0;
                  const entryPx = pos._isIntraday ? pos.avg_entry_price : pos.avg_buy_price;
                  return (
                    <button
                      key={`${pos.ticker}-${pos.product || 'DELIVERY'}`}
                      type="button"
                      style={{ '--row-i': idx }}
                      onClick={() => onSelectStockInTerminal(pos.ticker)}
                      className="stagger-row glass-subpanel group rounded-2xl p-3.5 text-left spring-transition hover:bg-white/90 hover:shadow-md"
                    >
                      <div className="flex items-start justify-between">
                        <div>
                          <div className="flex items-center gap-1.5">
                            <span className="underline-sweep text-sm font-semibold text-slate-900">
                              {shortTicker(pos.ticker)}
                            </span>
                            {pos._isIntraday ? (
                              <span
                                className={`rounded-md px-1.5 py-0.5 text-[10px] font-semibold border ${
                                  pos.direction === 'SHORT'
                                    ? 'bg-rose-500/12 text-rose-700 border-rose-500/25'
                                    : 'bg-indigo-500/12 text-indigo-700 border-indigo-500/25'
                                }`}
                              >
                                MIS {pos.direction}
                              </span>
                            ) : (
                              <span className="rounded-md bg-slate-900/[0.05] px-1.5 py-0.5 text-[10px] font-mono text-slate-500">
                                {weight.toFixed(1)}%
                              </span>
                            )}
                          </div>
                          <div className="text-[11px] text-slate-500 truncate max-w-[180px]">
                            {pos.name}
                          </div>
                        </div>
                        <ArrowUpRight className="h-4 w-4 text-slate-400 group-hover:text-slate-800 spring-transition" />
                      </div>

                      <div className="mt-3 flex items-baseline justify-between border-t border-slate-900/[0.06] pt-2.5 text-xs">
                        <div>
                          <div className="text-[10px] uppercase tracking-wider text-slate-400">
                            {pos.quantity} sh · Avg {formatCurrency(entryPx, { market })}
                          </div>
                          <div className="font-mono font-semibold text-slate-900 tabular-nums mt-0.5">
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
                        </div>
                        <div className="text-right font-mono tabular-nums">
                          <div
                            className={`font-semibold ${
                              pnlPos ? 'text-emerald-600' : 'text-rose-600'
                            }`}
                          >
                            {formatCurrency(pos.unrealized_pnl, { market, signed: true })}
                          </div>
                          <div
                            className={`text-[10px] ${
                              pnlPos ? 'text-emerald-600/80' : 'text-rose-600/80'
                            }`}
                          >
                            {formatPercent(pos.unrealized_pnl_pct)}
                            {isUS
                              ? ` · ${formatUsdInr(pos.unrealized_pnl, usdInrRate, { signed: true })}`
                              : ''}
                          </div>
                        </div>
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </section>
        </SpotlightCard>
      </ScrollReveal>

      {/* 4. Full Simulation Trade Ledger + Filter Reflow + CSV Export */}
      <ScrollReveal index={3}>
        <SpotlightCard>
          <section className="glass-panel rounded-2xl p-4 sm:p-5">
            <div className="flex flex-col gap-3 pb-3.5 border-b border-slate-900/[0.07] sm:flex-row sm:items-center sm:justify-between">
              <div className="flex flex-wrap items-center gap-2.5">
                <SquashSegmentedControl
                  size="sm"
                  options={LEDGER_FILTERS}
                  value={ledgerFilter}
                  onChange={setLedgerFilter}
                />
                <input
                  type="search"
                  value={ledgerSearch}
                  onChange={(e) => setLedgerSearch(e.target.value)}
                  placeholder="Filter ticker…"
                  className="glass-input rounded-xl px-3 py-1.5 text-base sm:text-xs text-slate-900 placeholder-slate-400 w-40"
                />
              </div>

              <MagneticButton
                type="button"
                disabled={orders.length === 0}
                onClick={handleExportCSV}
                className="glass-pill flex items-center justify-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-medium text-slate-700 disabled:opacity-40"
              >
                <Download className="h-3.5 w-3.5" />
                <span>Export CSV Ledger</span>
              </MagneticButton>
            </div>

            <div className="mt-3 overflow-x-auto">
              {filteredOrders.length === 0 ? (
                <div className="py-8 text-center text-xs text-slate-500">
                  No matching orders in your simulation history.
                </div>
              ) : (
                <table className="w-full min-w-[720px] text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-900/[0.07] text-[11px] uppercase tracking-wider text-slate-500">
                      <th className="py-2.5 pr-4 font-medium">
                        Timestamp ({isUS ? 'ET / IST' : 'IST'})
                      </th>
                      <th className="py-2.5 px-3 font-medium">Side</th>
                      <th className="py-2.5 px-3 font-medium">Ticker</th>
                      <th className="py-2.5 px-3 text-right font-medium">Qty</th>
                      <th className="py-2.5 px-3 text-right font-medium">Price</th>
                      <th className="py-2.5 px-3 text-right font-medium">Total</th>
                      <th className="py-2.5 px-3 font-medium">Execution</th>
                      <th className="py-2.5 pl-3 text-right font-medium">Realized P&amp;L</th>
                    </tr>
                  </thead>
                  <tbody
                    key={`${ledgerFilter}-${ledgerSearch}`}
                    className="divide-y divide-slate-900/[0.06]"
                  >
                    {filteredOrders.map((ord, idx) => {
                      const isBuy = ord.side === 'BUY';
                      const hasPnl = ord.realized_pnl !== null && ord.realized_pnl !== undefined;
                      const pnlPos = Number(ord.realized_pnl ?? 0) >= 0;
                      const tsDual = formatTimestampDual(ord.timestamp, market);
                      return (
                        <tr
                          key={ord.id}
                          style={{ '--row-i': idx }}
                          onClick={() => onSelectStockInTerminal(ord.ticker)}
                          className="stagger-row group cursor-pointer hover:bg-slate-900/[0.03] spring-transition"
                        >
                          <td className="py-2.5 pr-4 font-mono text-[11px] text-slate-500 tabular-nums">
                            <div>{tsDual.primary}</div>
                            {tsDual.ist && <div className="text-[10px] text-sky-700/80">{tsDual.ist}</div>}
                          </td>
                          <td className="py-2.5 px-3">
                            <span
                              className={`inline-flex rounded-md px-2 py-0.5 text-[10px] font-semibold tracking-wider ${
                                isBuy
                                  ? 'bg-emerald-500/12 text-emerald-700 border border-emerald-500/25'
                                  : 'bg-rose-500/12 text-rose-700 border border-rose-500/25'
                              }`}
                            >
                              {ord.side}
                            </span>
                          </td>
                          <td className="py-2.5 px-3 font-semibold text-slate-900">
                            <span className="underline-sweep">{shortTicker(ord.ticker)}</span>
                          </td>
                          <td className="py-2.5 px-3 text-right font-mono text-slate-700 tabular-nums">
                            {ord.quantity}
                          </td>
                          <td className="py-2.5 px-3 text-right font-mono text-slate-700 tabular-nums">
                            <div>{formatCurrency(ord.price, { market })}</div>
                            {isUS && (
                              <div className="text-[10px] text-slate-400">
                                {formatUsdInr(ord.price, usdInrRate)}
                              </div>
                            )}
                          </td>
                          <td className="py-2.5 px-3 text-right font-mono text-slate-900 font-medium tabular-nums">
                            <div>{formatCurrency(ord.total, { market })}</div>
                            {isUS && (
                              <div className="text-[10px] font-normal text-slate-400">
                                {formatUsdInr(ord.total, usdInrRate)}
                              </div>
                            )}
                          </td>
                          <td className="py-2.5 px-3">
                            <span className="rounded-md bg-slate-900/[0.05] px-2 py-0.5 text-[10px] font-mono text-slate-600">
                              {ord.price_source === 'CLOSING_PRICE'
                                ? 'Closing Price'
                                : ord.price_source === 'EXTENDED_HOURS'
                                  ? 'Extended 23/5'
                                  : 'Live Market'}
                            </span>
                          </td>
                          <td className="py-2.5 pl-3 text-right font-mono tabular-nums">
                            {hasPnl ? (
                              <div>
                                <div
                                  className={
                                    pnlPos
                                      ? 'text-emerald-600 font-semibold'
                                      : 'text-rose-600 font-semibold'
                                  }
                                >
                                  {formatCurrency(ord.realized_pnl, { market, signed: true })}
                                </div>
                                {isUS && (
                                  <div className="text-[10px] text-slate-400">
                                    {formatUsdInr(ord.realized_pnl, usdInrRate, { signed: true })}
                                  </div>
                                )}
                              </div>
                            ) : (
                              <span className="text-slate-400">—</span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              )}
            </div>
          </section>
        </SpotlightCard>
      </ScrollReveal>
    </div>
  );
}
