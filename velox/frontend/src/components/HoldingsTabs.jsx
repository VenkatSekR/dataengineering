import { useState } from 'react';
import { ArrowRight, History, Layers, Zap } from 'lucide-react';
import { MagneticButton, SpotlightCard, SquashSegmentedControl } from './MotionPrimitives';
import {
  DEFAULT_USD_INR,
  formatCurrency,
  formatPercent,
  formatTimestampDual,
  formatUsdInr,
  shortTicker,
} from '../utils/formatters';

export default function HoldingsTabs({
  market = 'IN',
  usdInrRate = DEFAULT_USD_INR,
  positions = [],
  intradayPositions = [],
  orders = [],
  activeSymbol,
  onSelectSymbol,
  onOpenPortfolio,
  onSquareOffIntraday,
}) {
  const [tab, setTab] = useState('holdings');
  const isUS = market === 'US';

  const tabOptions = [
    {
      value: 'holdings',
      label: 'Delivery (Hold)',
      icon: <Layers className="h-3.5 w-3.5" />,
      badge: positions.length,
    },
    {
      value: 'intraday',
      label: 'Intraday (MIS)',
      icon: <Zap className="h-3.5 w-3.5" />,
      badge: intradayPositions.length,
    },
    {
      value: 'history',
      label: 'Order History',
      icon: <History className="h-3.5 w-3.5" />,
      badge: orders.length,
    },
  ];

  return (
    <SpotlightCard>
      <section className="glass-panel rounded-2xl p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3 pb-3.5 border-b border-slate-900/[0.07]">
          <SquashSegmentedControl options={tabOptions} value={tab} onChange={setTab} />

          <div className="flex items-center gap-2.5">
            {intradayPositions.length > 0 && onSquareOffIntraday && (
              <MagneticButton
                type="button"
                onClick={() => onSquareOffIntraday('human')}
                className="rounded-xl bg-rose-500/12 border border-rose-500/30 px-3 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-500/20 spring-transition"
              >
                Square Off All MIS ({intradayPositions.length})
              </MagneticButton>
            )}
            <span className="hidden md:inline text-[11px] text-slate-500">
              {tab === 'history'
                ? `Saved locally (${market === 'US' ? 'portfolio_us.json' : 'portfolio.json'})`
                : 'Tap any row to focus its chart'}
            </span>
            {onOpenPortfolio && (
              <button
                type="button"
                onClick={onOpenPortfolio}
                className="glass-pill flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-medium text-slate-800"
              >
                <span className="underline-sweep">Full Portfolio &amp; Simulation</span>
                <ArrowRight className="h-3.5 w-3.5 text-emerald-600" />
              </button>
            )}
          </div>
        </div>

        <div className="mt-3 overflow-x-auto">
          {tab === 'holdings' ? (
            positions.length === 0 ? (
              <div className="py-10 text-center text-xs text-slate-500">
                No active {market === 'US' ? 'US' : 'NSE'} positions yet. Use the Order Ticket to buy shares.
              </div>
            ) : (
              <table className="w-full min-w-[680px] text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-900/[0.07] text-[11px] uppercase tracking-wider text-slate-500">
                    <th className="py-2.5 pr-4 font-medium">Ticker</th>
                    <th className="py-2.5 px-3 text-right font-medium">Qty</th>
                    <th className="py-2.5 px-3 text-right font-medium">Avg Buy Price</th>
                    <th className="py-2.5 px-3 text-right font-medium">Current Price</th>
                    <th className="py-2.5 px-3 text-right font-medium">Market Value</th>
                    <th className="py-2.5 pl-3 text-right font-medium">Unrealized P&amp;L</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-900/[0.06]">
                  {positions.map((pos, idx) => {
                    const isActive = pos.ticker === activeSymbol;
                    const pnlPos = pos.unrealized_pnl >= 0;
                    return (
                      <tr
                        key={pos.ticker}
                        style={{ '--row-i': idx }}
                        onClick={() => onSelectSymbol(pos.ticker)}
                        className={`stagger-row group cursor-pointer spring-transition ${
                          isActive
                            ? 'bg-slate-900/[0.05]'
                            : 'hover:bg-slate-900/[0.03]'
                        }`}
                      >
                        <td className="py-3 pr-4">
                          <div className="flex items-center gap-2">
                            <span className="underline-sweep font-semibold text-slate-900">
                              {shortTicker(pos.ticker)}
                            </span>
                            <span className="font-mono text-[10px] text-slate-400">
                              {pos.ticker}
                            </span>
                          </div>
                          <div className="text-[11px] text-slate-500">{pos.name}</div>
                        </td>
                        <td className="py-3 px-3 text-right font-mono text-slate-700 tabular-nums">
                          {pos.quantity}
                        </td>
                        <td className="py-3 px-3 text-right font-mono text-slate-700 tabular-nums">
                          <div>{formatCurrency(pos.avg_buy_price, { market })}</div>
                          {isUS && (
                            <div className="text-[10px] text-slate-400">
                              {formatUsdInr(pos.avg_buy_price, usdInrRate)}
                            </div>
                          )}
                        </td>
                        <td className="py-3 px-3 text-right font-mono text-slate-900 font-medium tabular-nums">
                          <div>{formatCurrency(pos.current_price, { market })}</div>
                          {isUS && (
                            <div className="text-[10px] font-normal text-slate-400">
                              {formatUsdInr(pos.current_price, usdInrRate)}
                            </div>
                          )}
                        </td>
                        <td className="py-3 px-3 text-right font-mono text-slate-900 tabular-nums">
                          <div>{formatCurrency(pos.market_value, { market })}</div>
                          {isUS && (
                            <div className="text-[10px] text-slate-400">
                              {formatUsdInr(pos.market_value, usdInrRate)}
                            </div>
                          )}
                        </td>
                        <td className="py-3 pl-3 text-right font-mono tabular-nums">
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
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )
          ) : tab === 'intraday' ? (
            intradayPositions.length === 0 ? (
              <div className="py-10 text-center text-xs text-slate-500">
                No open {market === 'US' ? 'US' : 'NSE'} Intraday (MIS) positions. Switch Order Ticket to Intraday ({isUS ? '4x' : '5x'}) to trade Long or Short.
              </div>
            ) : (
              <table className="w-full min-w-[700px] text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-900/[0.07] text-[11px] uppercase tracking-wider text-slate-500">
                    <th className="py-2.5 pr-4 font-medium">Ticker / Side</th>
                    <th className="py-2.5 px-3 text-right font-medium">Qty</th>
                    <th className="py-2.5 px-3 text-right font-medium">Avg Entry</th>
                    <th className="py-2.5 px-3 text-right font-medium">LTP</th>
                    <th className="py-2.5 px-3 text-right font-medium">Margin Blocked</th>
                    <th className="py-2.5 pl-3 text-right font-medium">Unrealized P&amp;L</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-900/[0.06]">
                  {intradayPositions.map((pos, idx) => {
                    const isActive = pos.ticker === activeSymbol;
                    const isShort = pos.direction === 'SHORT';
                    const pnlPos = pos.unrealized_pnl >= 0;
                    return (
                      <tr
                        key={`${pos.ticker}-${pos.direction}`}
                        style={{ '--row-i': idx }}
                        onClick={() => onSelectSymbol(pos.ticker)}
                        className={`stagger-row group cursor-pointer spring-transition ${
                          isActive ? 'bg-slate-900/[0.05]' : 'hover:bg-slate-900/[0.03]'
                        }`}
                      >
                        <td className="py-3 pr-4">
                          <div className="flex items-center gap-2">
                            <span className="underline-sweep font-semibold text-slate-900">
                              {shortTicker(pos.ticker)}
                            </span>
                            <span
                              className={`rounded-md px-1.5 py-0.5 text-[10px] font-semibold border ${
                                isShort
                                  ? 'bg-rose-500/12 text-rose-700 border-rose-500/25'
                                  : 'bg-indigo-500/12 text-indigo-700 border-indigo-500/25'
                              }`}
                            >
                              MIS {pos.direction} {pos.leverage || (isUS ? 4 : 5)}x
                            </span>
                          </div>
                          <div className="text-[11px] text-slate-500">{pos.name}</div>
                        </td>
                        <td className="py-3 px-3 text-right font-mono text-slate-700 tabular-nums">
                          {pos.quantity}
                        </td>
                        <td className="py-3 px-3 text-right font-mono text-slate-700 tabular-nums">
                          <div>{formatCurrency(pos.avg_entry_price, { market })}</div>
                          {isUS && (
                            <div className="text-[10px] text-slate-400">
                              {formatUsdInr(pos.avg_entry_price, usdInrRate)}
                            </div>
                          )}
                        </td>
                        <td className="py-3 px-3 text-right font-mono text-slate-900 font-medium tabular-nums">
                          <div>{formatCurrency(pos.current_price, { market })}</div>
                          {isUS && (
                            <div className="text-[10px] font-normal text-slate-400">
                              {formatUsdInr(pos.current_price, usdInrRate)}
                            </div>
                          )}
                        </td>
                        <td className="py-3 px-3 text-right font-mono text-indigo-700 font-medium tabular-nums">
                          <div>{formatCurrency(pos.margin_blocked, { market })}</div>
                          <div className="text-[10px] text-slate-400">
                            Notional {formatCurrency(pos.market_value, { market })}
                          </div>
                        </td>
                        <td className="py-3 pl-3 text-right font-mono tabular-nums">
                          <div className={`font-semibold ${pnlPos ? 'text-emerald-600' : 'text-rose-600'}`}>
                            {formatCurrency(pos.unrealized_pnl, { market, signed: true })}
                          </div>
                          <div className={`text-[10px] ${pnlPos ? 'text-emerald-600/80' : 'text-rose-600/80'}`}>
                            {formatPercent(pos.unrealized_pnl_pct)} · Margin {formatPercent(pos.margin_roi_pct ?? 0)}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )
          ) : orders.length === 0 ? (
            <div className="py-10 text-center text-xs text-slate-500">
              No closed or executed orders yet.
            </div>
          ) : (
            <table className="w-full min-w-[680px] text-left text-xs">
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
                  <th className="py-2.5 pl-3 text-right font-medium">Realized P&amp;L</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-900/[0.06]">
                {orders.map((ord, idx) => {
                  const isBuy = ord.side === 'BUY';
                  const hasPnl = ord.realized_pnl !== null && ord.realized_pnl !== undefined;
                  const pnlPos = Number(ord.realized_pnl ?? 0) >= 0;
                  const tsDual = formatTimestampDual(ord.timestamp, market);
                  return (
                    <tr
                      key={ord.id}
                      style={{ '--row-i': idx }}
                      onClick={() => onSelectSymbol(ord.ticker)}
                      className="stagger-row group cursor-pointer hover:bg-slate-900/[0.03] spring-transition"
                    >
                      <td className="py-2.5 pr-4 font-mono text-[11px] text-slate-500 tabular-nums">
                        <div>{tsDual.primary}</div>
                        {tsDual.ist && <div className="text-[10px] text-sky-700/80">{tsDual.ist}</div>}
                      </td>
                      <td className="py-2.5 px-3">
                        <div className="flex items-center gap-1.5">
                          <span
                            className={`inline-flex rounded-md px-2 py-0.5 text-[10px] font-semibold tracking-wider ${
                              isBuy
                                ? 'bg-emerald-500/12 text-emerald-700 border border-emerald-500/25'
                                : 'bg-rose-500/12 text-rose-700 border border-rose-500/25'
                            }`}
                          >
                            {ord.side}
                          </span>
                          {ord.product === 'INTRADAY' && (
                            <span className="inline-flex rounded-md bg-indigo-500/10 text-indigo-700 border border-indigo-500/20 px-1.5 py-0.5 text-[9px] font-semibold">
                              MIS
                            </span>
                          )}
                        </div>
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
                      <td className="py-2.5 pl-3 text-right font-mono tabular-nums">
                        {hasPnl ? (
                          <div>
                            <div className={pnlPos ? 'text-emerald-600 font-semibold' : 'text-rose-600 font-semibold'}>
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
  );
}
