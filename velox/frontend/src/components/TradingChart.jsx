import { useEffect, useRef, useState } from 'react';
import { ColorType, CrosshairMode, LineStyle, createChart } from 'lightweight-charts';
import { Activity, CandlestickChart, TrendingUp } from 'lucide-react';
import { SpotlightCard, SquashSegmentedControl } from './MotionPrimitives';
import {
  DEFAULT_USD_INR,
  formatChartTickMarket,
  formatChartTimeMarket,
  formatCurrency,
  formatPercent,
  formatUsdInr,
  formatVolume,
  sanitizeCandles,
  shortTicker,
} from '../utils/formatters';

const TIMEFRAME_OPTIONS = [
  { value: '1MIN', label: '1m' },
  { value: '1D', label: '1D' },
  { value: '1W', label: '1W' },
  { value: '1M', label: '1M' },
  { value: '1Y', label: '1Y' },
];

const CHART_TYPE_OPTIONS = [
  { value: 'candles', label: 'Candles', icon: <CandlestickChart className="h-3.5 w-3.5" /> },
  { value: 'area', label: 'Area', icon: <TrendingUp className="h-3.5 w-3.5" /> },
];

export default function TradingChart({
  market = 'IN',
  usdInrRate = DEFAULT_USD_INR,
  symbol,
  quote,
  candles,
  timeframe,
  onTimeframeChange,
  position,
  intradayPosition,
  marketClock,
  isRefreshing,
}) {
  const containerRef = useRef(null);
  const chartRef = useRef(null);
  const mainSeriesRef = useRef(null);
  const volumeSeriesRef = useRef(null);
  const avgPriceLineRef = useRef(null);
  const intradayPriceLineRef = useRef(null);
  const prevPriceRef = useRef(null);
  const prevSymbolRef = useRef(symbol);
  const tickFlashTimerRef = useRef(null);
  const liveBarHLRef = useRef({ key: '', high: 0, low: 0 });

  const [chartType, setChartType] = useState('candles');
  const [tickFlash, setTickFlash] = useState(null);

  useEffect(() => () => clearTimeout(tickFlashTimerRef.current), []);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const chart = createChart(container, {
      width: container.clientWidth,
      height: container.clientHeight || 340,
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
          color: 'rgba(15, 23, 42, 0.22)',
          width: 1,
          style: LineStyle.Dashed,
          labelBackgroundColor: '#0F172A',
        },
        horzLine: {
          color: 'rgba(15, 23, 42, 0.22)',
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
        scaleMargins: { top: 0.1, bottom: 0.22 },
      },
      timeScale: {
        borderColor: 'rgba(15, 23, 42, 0.08)',
        timeVisible: true,
        secondsVisible: false,
        rightOffset: 6,
        tickMarkFormatter: (time, tickMarkType) =>
          formatChartTickMarket(time, tickMarkType, market),
      },
      localization: {
        timeFormatter: (time) => formatChartTimeMarket(time, market),
        priceFormatter: (price) => formatCurrency(price, { market }),
      },
    });

    const volumeSeries = chart.addHistogramSeries({
      priceFormat: { type: 'volume' },
      priceScaleId: '',
    });
    volumeSeries.priceScale().applyOptions({
      scaleMargins: { top: 0.82, bottom: 0 },
    });

    chartRef.current = chart;
    volumeSeriesRef.current = volumeSeries;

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
      mainSeriesRef.current = null;
      volumeSeriesRef.current = null;
      avgPriceLineRef.current = null;
      intradayPriceLineRef.current = null;
    };
  }, [market]);

  useEffect(() => {
    const chart = chartRef.current;
    if (!chart) return;

    if (mainSeriesRef.current) {
      if (avgPriceLineRef.current) {
        try {
          mainSeriesRef.current.removePriceLine(avgPriceLineRef.current);
        } catch {
          // ignore
        }
        avgPriceLineRef.current = null;
      }
      if (intradayPriceLineRef.current) {
        try {
          mainSeriesRef.current.removePriceLine(intradayPriceLineRef.current);
        } catch {
          // ignore
        }
        intradayPriceLineRef.current = null;
      }
      chart.removeSeries(mainSeriesRef.current);
      mainSeriesRef.current = null;
    }

    if (chartType === 'candles') {
      mainSeriesRef.current = chart.addCandlestickSeries({
        upColor: '#059669',
        downColor: '#E11D48',
        borderVisible: false,
        wickUpColor: '#059669',
        wickDownColor: '#E11D48',
      });
    } else {
      mainSeriesRef.current = chart.addAreaSeries({
        lineColor: '#059669',
        topColor: 'rgba(5, 150, 105, 0.22)',
        bottomColor: 'rgba(5, 150, 105, 0.0)',
        lineWidth: 2,
      });
    }
  }, [chartType, market]);

  useEffect(() => {
    const chart = chartRef.current;
    const series = mainSeriesRef.current;
    const volumeSeries = volumeSeriesRef.current;
    if (!chart || !series || !volumeSeries) return;

    const cleanBars = sanitizeCandles(candles);
    if (cleanBars.length === 0) {
      try {
        series.setData([]);
        volumeSeries.setData([]);
      } catch {
        // ignore transient chart reset error
      }
      return;
    }

    const lastIdx = cleanBars.length - 1;
    const lastKey = `${symbol}::${timeframe}::${cleanBars[lastIdx].time}`;
    if (liveBarHLRef.current.key === lastKey) {
      cleanBars[lastIdx] = {
        ...cleanBars[lastIdx],
        high: Math.max(cleanBars[lastIdx].high, liveBarHLRef.current.high),
        low: Math.min(cleanBars[lastIdx].low, liveBarHLRef.current.low),
      };
    } else {
      liveBarHLRef.current = {
        key: lastKey,
        high: cleanBars[lastIdx].high,
        low: cleanBars[lastIdx].low,
      };
    }

    try {
      if (chartType === 'candles') {
        series.setData(
          cleanBars.map((bar) => ({
            time: bar.time,
            open: bar.open,
            high: bar.high,
            low: bar.low,
            close: bar.close,
          }))
        );
      } else {
        const firstClose = cleanBars[0]?.close ?? 0;
        const lastClose = cleanBars[lastIdx]?.close ?? 0;
        const isUp = lastClose >= firstClose;
        series.applyOptions({
          lineColor: isUp ? '#059669' : '#E11D48',
          topColor: isUp ? 'rgba(5, 150, 105, 0.22)' : 'rgba(225, 29, 72, 0.22)',
          bottomColor: isUp ? 'rgba(5, 150, 105, 0.0)' : 'rgba(225, 29, 72, 0.0)',
        });
        series.setData(
          cleanBars.map((bar) => ({
            time: bar.time,
            value: bar.close,
          }))
        );
      }

      volumeSeries.setData(
        cleanBars.map((bar) => ({
          time: bar.time,
          value: bar.volume || 0,
          color:
            bar.close >= bar.open
              ? 'rgba(5, 150, 105, 0.20)'
              : 'rgba(225, 29, 72, 0.20)',
        }))
      );

      chart.timeScale().applyOptions({
        timeVisible: timeframe !== '1Y',
        secondsVisible: false,
      });
      chart.timeScale().fitContent();
    } catch {
      // ignore transient chart render error
    }
  }, [candles, chartType, timeframe, market, symbol]);

  useEffect(() => {
    const series = mainSeriesRef.current;
    if (!series) return;

    if (avgPriceLineRef.current) {
      try {
        series.removePriceLine(avgPriceLineRef.current);
      } catch {
        // ignore
      }
      avgPriceLineRef.current = null;
    }
    if (intradayPriceLineRef.current) {
      try {
        series.removePriceLine(intradayPriceLineRef.current);
      } catch {
        // ignore
      }
      intradayPriceLineRef.current = null;
    }

    if (position && position.quantity > 0 && position.avg_buy_price > 0) {
      avgPriceLineRef.current = series.createPriceLine({
        price: Number(position.avg_buy_price),
        color: '#0284C7',
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: `Avg Buy (${position.quantity} sh)`,
      });
    }
    if (intradayPosition && intradayPosition.quantity > 0 && intradayPosition.avg_entry_price > 0) {
      const isShort = intradayPosition.direction === 'SHORT';
      intradayPriceLineRef.current = series.createPriceLine({
        price: Number(intradayPosition.avg_entry_price),
        color: isShort ? '#E11D48' : '#7C3AED',
        lineWidth: 1,
        lineStyle: LineStyle.Dotted,
        axisLabelVisible: true,
        title: `MIS ${intradayPosition.direction} (${intradayPosition.quantity} sh)`,
      });
    }
  }, [position, intradayPosition, chartType, candles]);

  const price = quote?.price ?? candles?.[candles.length - 1]?.close ?? 0;
  const change = quote?.change ?? 0;
  const changePct = quote?.change_percent ?? 0;
  const isPositive = change >= 0;
  const hasCandles = Boolean(candles && candles.length > 0);

  useEffect(() => {
    if (prevSymbolRef.current !== symbol) {
      prevSymbolRef.current = symbol;
      prevPriceRef.current = price > 0 ? price : null;
      setTickFlash(null);
      return;
    }

    const livePrice = Number(quote?.price ?? 0);
    if (livePrice <= 0) return;

    if (prevPriceRef.current !== null && livePrice !== prevPriceRef.current) {
      setTickFlash(livePrice > prevPriceRef.current ? 'up' : 'down');
      clearTimeout(tickFlashTimerRef.current);
      tickFlashTimerRef.current = setTimeout(() => setTickFlash(null), 650);
      prevPriceRef.current = livePrice;

      const series = mainSeriesRef.current;
      const cleanBars = sanitizeCandles(candles);
      const lastBar = cleanBars[cleanBars.length - 1];
      if (series && lastBar) {
        const lastKey = `${symbol}::${timeframe}::${lastBar.time}`;
        const prevHigh = liveBarHLRef.current.key === lastKey ? liveBarHLRef.current.high : lastBar.high;
        const prevLow = liveBarHLRef.current.key === lastKey ? liveBarHLRef.current.low : lastBar.low;
        const nextHigh = Math.max(prevHigh, lastBar.high, livePrice);
        const nextLow = Math.min(prevLow, lastBar.low, livePrice);
        liveBarHLRef.current = { key: lastKey, high: nextHigh, low: nextLow };
        try {
          if (chartType === 'candles') {
            series.update({
              time: lastBar.time,
              open: lastBar.open,
              high: nextHigh,
              low: nextLow,
              close: livePrice,
            });
          } else {
            series.update({ time: lastBar.time, value: livePrice });
          }
        } catch {
          // ignore
        }
      }
      return;
    }

    prevPriceRef.current = livePrice;
  }, [quote?.price, symbol, timeframe, candles, chartType]);

  const isUS = market === 'US';
  const marketLabel = isUS ? 'US Equities (ET · IST)' : 'NSE India';
  const isSmartApi = String(quote?.provider || '').startsWith('SMARTAPI');
  const feedLabel = marketClock?.market_open
    ? marketClock.market_status === 'OPEN'
      ? isSmartApi
        ? 'Angel One SmartAPI Live'
        : 'Live Market Feed'
      : `Extended / 23/5 Feed (${marketClock.market_status})`
    : `Closing Price${quote?.as_of_date ? ` (${quote.as_of_date})` : ''}`;

  return (
    <SpotlightCard className="h-full">
      <section className="glass-panel flex flex-col rounded-2xl p-3.5 sm:p-5 h-full">
        {/* Chart Top Header */}
        <div className="flex flex-col gap-2.5 border-b border-slate-900/[0.07] pb-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-lg font-semibold tracking-tight text-slate-900">
                {shortTicker(symbol)}
              </h1>
              <span className="rounded-md bg-slate-900/[0.06] px-2 py-0.5 text-[11px] font-mono text-slate-600">
                {symbol}
              </span>
              {position && position.quantity > 0 && (
                <span
                  key={`${symbol}-${position.quantity}`}
                  className="animate-badge-pop rounded-full bg-sky-500/12 px-2.5 py-0.5 text-[11px] font-medium text-sky-700 border border-sky-500/25"
                >
                  Holding {position.quantity} @ {formatCurrency(position.avg_buy_price, { market })}
                  {isUS ? ` (${formatUsdInr(position.avg_buy_price, usdInrRate)})` : ''}
                </span>
              )}
              {intradayPosition && intradayPosition.quantity > 0 && (
                <span
                  key={`${symbol}-mis-${intradayPosition.quantity}-${intradayPosition.direction}`}
                  className={`animate-badge-pop rounded-full px-2.5 py-0.5 text-[11px] font-medium border ${
                    intradayPosition.direction === 'SHORT'
                      ? 'bg-rose-500/12 text-rose-700 border-rose-500/25'
                      : 'bg-indigo-500/12 text-indigo-700 border-indigo-500/25'
                  }`}
                >
                  MIS {intradayPosition.direction} {intradayPosition.quantity} @{' '}
                  {formatCurrency(intradayPosition.avg_entry_price, { market })}
                </span>
              )}
              {isRefreshing && (
                <span
                  className="inline-flex items-center gap-1 text-[10px] text-slate-500"
                  title="Syncing live market data in background"
                >
                  <Activity className="h-3 w-3 text-[#0066FF] animate-pulse" />
                  Live
                </span>
              )}
            </div>
            <p className="text-xs text-slate-500 mt-0.5">
              {quote?.name || shortTicker(symbol)} · {marketLabel} ·{' '}
              <span className={marketClock?.market_open ? 'text-[#0066FF] font-medium' : 'text-slate-500'}>
                {feedLabel}
              </span>
            </p>
          </div>

          {/* Live Quote Summary with Skeleton Handoff & Tick Flash */}
          <div className="flex flex-wrap items-center justify-between gap-3 sm:justify-end sm:gap-4">
            <div className="text-left sm:text-right">
              {price > 0 ? (
                <>
                  <div
                    className={`inline-flex flex-wrap items-baseline gap-x-2 rounded-lg px-2 py-0.5 text-xl sm:text-2xl font-semibold tracking-tight tabular-nums transition-colors duration-250 ${
                      tickFlash === 'up'
                        ? 'bg-emerald-500/15 text-emerald-700'
                        : tickFlash === 'down'
                          ? 'bg-rose-500/15 text-rose-700'
                          : 'text-slate-900'
                    }`}
                  >
                    <span className="whitespace-nowrap">{formatCurrency(price, { market })}</span>
                    {isUS && (
                      <span className="text-xs font-mono font-normal text-slate-500 whitespace-nowrap">
                        {formatUsdInr(price, usdInrRate)}
                      </span>
                    )}
                  </div>
                  <div
                    className={`text-xs font-semibold tabular-nums whitespace-nowrap ${
                      isPositive ? 'text-emerald-600' : 'text-rose-600'
                    }`}
                  >
                    {formatCurrency(change, { market, signed: true })} ({formatPercent(changePct)})
                    {isUS && (
                      <span className="ml-1.5 font-mono text-[11px] opacity-80">
                        · {formatUsdInr(change, usdInrRate, { signed: true })}
                      </span>
                    )}
                  </div>
                </>
              ) : (
                <div className="space-y-1.5">
                  <div className="skeleton-shimmer h-7 w-28 rounded-lg" />
                  <div className="skeleton-shimmer h-3.5 w-24 rounded-md sm:ml-auto" />
                </div>
              )}
            </div>

            <div className="flex items-start gap-3 border-l border-slate-900/[0.08] pl-3 sm:pl-4 text-xs whitespace-nowrap">
              <div>
                <div className="text-[10px] uppercase tracking-wider text-slate-400">High</div>
                <div className="font-mono text-slate-700 tabular-nums">
                  {quote?.day_high ? formatCurrency(quote.day_high, { market }) : '—'}
                </div>
                {isUS && quote?.day_high ? (
                  <div className="font-mono text-[10px] text-slate-400 tabular-nums">
                    {formatUsdInr(quote.day_high, usdInrRate)}
                  </div>
                ) : null}
              </div>
              <div>
                <div className="text-[10px] uppercase tracking-wider text-slate-400">Low</div>
                <div className="font-mono text-slate-700 tabular-nums">
                  {quote?.day_low ? formatCurrency(quote.day_low, { market }) : '—'}
                </div>
                {isUS && quote?.day_low ? (
                  <div className="font-mono text-[10px] text-slate-400 tabular-nums">
                    {formatUsdInr(quote.day_low, usdInrRate)}
                  </div>
                ) : null}
              </div>
              <div className="hidden sm:block">
                <div className="text-[10px] uppercase tracking-wider text-slate-400">Vol</div>
                <div className="font-mono text-slate-700 tabular-nums">
                  {formatVolume(quote?.volume, market)}
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Squash & Stretch Segmented Controls Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 py-2.5">
          <SquashSegmentedControl
            size="sm"
            options={TIMEFRAME_OPTIONS}
            value={timeframe}
            onChange={onTimeframeChange}
          />

          <SquashSegmentedControl
            size="sm"
            options={CHART_TYPE_OPTIONS}
            value={chartType}
            onChange={setChartType}
          />
        </div>

        {/* TradingView Chart Canvas + Smooth Skeleton Handoff */}
        <div className="relative flex-1 w-full h-[290px] sm:h-[380px] lg:h-[430px]">
          <div
            ref={containerRef}
            className={`h-full w-full transition-opacity duration-300 ${
              hasCandles ? 'opacity-100' : 'opacity-0'
            }`}
          />

          <div
            aria-hidden={hasCandles}
            className={`pointer-events-none absolute inset-0 flex flex-col justify-end gap-3 p-2 transition-opacity duration-300 ${
              hasCandles ? 'opacity-0' : 'opacity-100'
            }`}
          >
            <div className="flex-1 flex items-end gap-2 px-2 pb-4">
              {[45, 62, 54, 76, 68, 84, 71, 88, 63, 79, 92, 74].map((h, idx) => (
                <div
                  key={idx}
                  style={{ height: `${h}%` }}
                  className="skeleton-shimmer flex-1 rounded-lg"
                />
              ))}
            </div>
            <div className="skeleton-shimmer h-8 w-full rounded-xl" />
          </div>
        </div>
      </section>
    </SpotlightCard>
  );
}
