import { Landmark, ReceiptText, TrendingDown, TrendingUp } from 'lucide-react';
import AnimatedNumber from './AnimatedNumber';
import { AccordionGlide, SpotlightCard, VelocityTiltCard } from './MotionPrimitives';
import {
  DEFAULT_USD_INR,
  formatCurrency,
  formatPercent,
  formatUsdInr,
  shortTicker,
} from '../utils/formatters';

/**
 * Live Instant Sell-Off & Bank Credit Breakdown Card.
 * Computes exact liquid credit to bank after statutory brokerage, STT/SEC,
 * Exchange/SEBI, GST, stamp duty, and DP charges — in either profit or loss.
 */
export default function LiquidationCard({
  market = 'IN',
  usdInrRate = DEFAULT_USD_INR,
  title = 'Instant Sell-Off Payout',
  subtitle = 'Live liquid credit to your bank if all holdings sell right now',
  icon = null,
  summary,
  compact = false,
  onSelectSymbol,
}) {
  const isUS = market === 'US';
  const s = summary || {};
  const cashBal = Number(s.cash_balance ?? 0);
  const grossHoldings = Number(s.gross_holdings_proceeds ?? 0);
  const netHoldings = Number(s.net_holdings_proceeds ?? 0);
  const netPnl = Number(s.net_pnl_after_deductions ?? 0);
  const netCreditBank = Number(s.net_credit_to_bank ?? cashBal);
  const estStcg = Number(s.est_stcg_tax ?? 0);
  const postTaxBank = Number(s.post_tax_bank_credit ?? netCreditBank);
  const taxBreakdown = s.tax_breakdown || {};
  const ded = s.deductions || {};
  const totalDed = Number(ded.total ?? 0);
  const perHolding = s.per_holding || [];
  const hasPositions = Boolean(s.has_positions && perHolding.length > 0);
  const isProfit = netPnl >= 0;

  const deductionRows = isUS
    ? [
        { label: 'Broker Commission ($0 US)', value: 0 },
        { label: 'Spread / Execution Slippage', value: Number(ded.spread_cost ?? 0) },
        { label: 'SEC / FINRA Regulatory Fee', value: Number(ded.sec_taf ?? 0) },
      ]
    : [
        { label: 'Brokerage (₹0 Delivery / MIS cap ₹20)', value: Number(ded.brokerage ?? 0) },
        { label: 'STT (Securities Transaction Tax)', value: Number(ded.stt ?? 0) },
        { label: 'NSE Exchange & SEBI Turnover Fees', value: Number(ded.exchange_sebi ?? 0) },
        { label: 'GST (18% on Brokerage + Exch/SEBI)', value: Number(ded.gst ?? 0) },
        { label: 'DP / Demat Debit Charges (₹15.93/stock)', value: Number(ded.dp_charge ?? 0) },
        ...(Number(ded.stamp_duty ?? 0) > 0
          ? [{ label: 'Stamp Duty (Short Cover BUY)', value: Number(ded.stamp_duty ?? 0) }]
          : []),
      ];

  return (
    <SpotlightCard className="h-full">
      <div className="glass-panel rounded-2xl p-4 sm:p-5 h-full flex flex-col justify-between gap-3.5">
        <div className="space-y-3.5">
          {/* Header */}
          <div className="flex flex-wrap items-start justify-between gap-2 pb-3 border-b border-slate-900/[0.07]">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-500/12 border border-emerald-500/25">
                {icon || <Landmark className="h-4 w-4 text-emerald-700" />}
              </div>
              <div>
                <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
                <p className="text-[11px] text-slate-500">{subtitle}</p>
              </div>
            </div>

            {hasPositions ? (
              <span
                className={`animate-badge-pop inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-semibold border ${
                  isProfit
                    ? 'bg-emerald-500/12 text-emerald-700 border-emerald-500/25'
                    : 'bg-rose-500/12 text-rose-700 border-rose-500/25'
                }`}
              >
                {isProfit ? (
                  <TrendingUp className="h-3 w-3" />
                ) : (
                  <TrendingDown className="h-3 w-3" />
                )}
                {isProfit ? 'Exit in Profit' : 'Exit in Loss'} ({formatCurrency(netPnl, { market, signed: true })})
              </span>
            ) : (
              <span className="rounded-full bg-slate-900/[0.05] px-2.5 py-1 text-[11px] font-mono text-slate-500">
                100% Liquid Cash
              </span>
            )}
          </div>

          {/* Hero Bank Credit vs Breakdown */}
          <div className={`grid grid-cols-1 gap-3 ${compact ? '' : 'lg:grid-cols-12'}`}>
            <div className={compact ? '' : 'lg:col-span-5'}>
              <VelocityTiltCard maxTilt={2.6} className="h-full">
                <div className="glass-subpanel rounded-2xl p-3.5 sm:p-4 h-full flex flex-col justify-between gap-2.5 border border-emerald-500/20 bg-emerald-500/[0.04]">
                  <div>
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-emerald-700">
                      Total Liquid Credit to Bank (After Fees)
                    </div>
                    <div className="mt-1 text-2xl sm:text-3xl font-semibold tracking-tight text-slate-900 tabular-nums">
                      <AnimatedNumber market={market} value={netCreditBank} />
                    </div>
                    {isUS && (
                      <div className="text-xs font-mono text-slate-500 tabular-nums">
                        {formatUsdInr(netCreditBank, usdInrRate)} INR equiv.
                      </div>
                    )}
                  </div>

                  <div className="space-y-1.5 border-t border-slate-900/[0.07] pt-2.5 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="text-slate-500">Idle Account Cash</span>
                      <span className="font-mono text-slate-800 tabular-nums">
                        {formatCurrency(cashBal, { market })}
                      </span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-slate-500">Net Holdings Sell Proceeds</span>
                      <span className="font-mono font-medium text-slate-900 tabular-nums">
                        +{formatCurrency(netHoldings, { market })}
                      </span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-slate-500">Gross Sell Value (Pre-Fees)</span>
                      <span className="font-mono text-slate-600 tabular-nums">
                        {formatCurrency(grossHoldings, { market })}
                      </span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-slate-500">
                        Net Exit P&amp;L (vs Cost)
                      </span>
                      <span
                        className={`font-mono font-semibold tabular-nums ${
                          isProfit ? 'text-emerald-600' : 'text-rose-600'
                        }`}
                      >
                        {formatCurrency(netPnl, { market, signed: true })}
                      </span>
                    </div>
                  </div>
                </div>
              </VelocityTiltCard>
            </div>

            {/* Statutory Deductions Itemized Breakdown */}
            <div className={compact ? '' : 'lg:col-span-7'}>
              <div className="glass-subpanel rounded-2xl p-3.5 sm:p-4 h-full flex flex-col justify-between gap-2 text-xs">
                <div className="flex items-center justify-between pb-2 border-b border-slate-900/[0.06]">
                  <span className="inline-flex items-center gap-1.5 font-semibold text-slate-800">
                    <ReceiptText className="h-3.5 w-3.5 text-slate-500" />
                    Sell Deductions Breakdown
                  </span>
                  <span className="font-mono font-semibold text-rose-600 tabular-nums">
                    -{formatCurrency(totalDed, { market })}
                  </span>
                </div>

                <div className="space-y-1.5">
                  {deductionRows.map((item) => (
                    <div key={item.label} className="flex items-center justify-between text-[11px]">
                      <span className="text-slate-500">{item.label}</span>
                      <span className="font-mono text-slate-700 tabular-nums">
                        {item.value > 0 ? `-${formatCurrency(item.value, { market })}` : formatCurrency(0, { market })}
                      </span>
                    </div>
                  ))}
                </div>

                <div className="border-t border-slate-900/[0.06] pt-2 mt-1 space-y-1">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="text-slate-500">
                      Short-Term Tax (STCG &lt;1Y · {taxBreakdown.stcg_rate_pct ?? (isUS ? 22 : 20)}%)
                    </span>
                    <span className={`font-mono tabular-nums ${Number(taxBreakdown.stcg_tax ?? 0) > 0 ? 'text-amber-700 font-medium' : 'text-slate-400'}`}>
                      {Number(taxBreakdown.stcg_tax ?? 0) > 0
                        ? `-${formatCurrency(taxBreakdown.stcg_tax, { market })}`
                        : `${formatCurrency(0, { market })}`}
                    </span>
                  </div>
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="text-slate-500">
                      Long-Term Tax (LTCG ≥1Y · {taxBreakdown.ltcg_rate_pct ?? (isUS ? 15 : 12.5)}%{!isUS ? ' > ₹1.25L' : ''})
                    </span>
                    <span className={`font-mono tabular-nums ${Number(taxBreakdown.ltcg_tax ?? 0) > 0 ? 'text-amber-700 font-medium' : 'text-slate-400'}`}>
                      {Number(taxBreakdown.ltcg_tax ?? 0) > 0
                        ? `-${formatCurrency(taxBreakdown.ltcg_tax, { market })}`
                        : `${formatCurrency(0, { market })}`}
                    </span>
                  </div>
                  {(Number(s.intraday_count ?? 0) > 0 || Number(taxBreakdown.intraday_tax ?? 0) > 0) && (
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="text-slate-500">
                        Intraday Speculative Tax ({taxBreakdown.intraday_rate_pct ?? (isUS ? 22 : 30)}%)
                      </span>
                      <span className={`font-mono tabular-nums ${Number(taxBreakdown.intraday_tax ?? 0) > 0 ? 'text-amber-700 font-medium' : 'text-slate-400'}`}>
                        {Number(taxBreakdown.intraday_tax ?? 0) > 0
                          ? `-${formatCurrency(taxBreakdown.intraday_tax, { market })}`
                          : `${formatCurrency(0, { market })}`}
                      </span>
                    </div>
                  )}
                  <div className="flex items-center justify-between text-xs font-semibold pt-0.5">
                    <span className="text-slate-800">
                      Post-Tax Take-Home ({estStcg > 0 ? 'After Tax Est.' : '0 Tax / Loss'})
                    </span>
                    <span className="font-mono text-emerald-700 tabular-nums">
                      {formatCurrency(postTaxBank, { market })}
                      {isUS && (
                        <span className="ml-1.5 text-[10px] font-normal text-slate-500">
                          ({formatUsdInr(postTaxBank, usdInrRate)})
                        </span>
                      )}
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Per-Holding Liquidation Rows */}
          {hasPositions && (
            <AccordionGlide
              label={`Per-Holding Sell Breakdown (${perHolding.length} open ${perHolding.length === 1 ? 'position' : 'positions'})`}
            >
              <div className="mt-2 overflow-x-auto">
                <table className="w-full min-w-[540px] text-left text-[11px]">
                  <thead>
                    <tr className="border-b border-slate-900/[0.07] text-[10px] uppercase tracking-wider text-slate-400">
                      <th className="py-1.5 pr-2 font-medium">Stock</th>
                      <th className="py-1.5 px-2 text-right font-medium">Qty</th>
                      <th className="py-1.5 px-2 text-right font-medium">Sell Value</th>
                      <th className="py-1.5 px-2 text-right font-medium">P&amp;L</th>
                      <th className="py-1.5 px-2 text-right font-medium">Deductions</th>
                      <th className="py-1.5 pl-2 text-right font-medium">Net Credit</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-900/[0.05]">
                    {perHolding.map((row) => {
                      const rowProfit = row.unrealized_pnl >= 0;
                      return (
                        <tr
                          key={`${row.ticker}-${row.product}-${row.direction}`}
                          onClick={() => onSelectSymbol?.(row.ticker)}
                          className="cursor-pointer hover:bg-slate-900/[0.03] spring-transition"
                        >
                          <td className="py-2 pr-2 font-semibold text-slate-900">
                            <span className="underline-sweep">{shortTicker(row.ticker)}</span>
                            <span className="ml-1.5 rounded bg-slate-900/[0.05] px-1 py-0.5 text-[9px] font-mono text-slate-500">
                              {row.product === 'INTRADAY'
                                ? `MIS ${row.direction}`
                                : `CNC · ${row.tax_bucket || 'STCG'}`}
                            </span>
                          </td>
                          <td className="py-2 px-2 text-right font-mono text-slate-700 tabular-nums">
                            {row.quantity}
                          </td>
                          <td className="py-2 px-2 text-right font-mono text-slate-700 tabular-nums">
                            {formatCurrency(row.gross_proceeds, { market })}
                          </td>
                          <td
                            className={`py-2 px-2 text-right font-mono tabular-nums ${
                              rowProfit ? 'text-emerald-600' : 'text-rose-600'
                            }`}
                          >
                            {formatCurrency(row.unrealized_pnl, { market, signed: true })} (
                            {formatPercent(row.unrealized_pnl_pct)})
                          </td>
                          <td className="py-2 px-2 text-right font-mono text-rose-600 tabular-nums">
                            -{formatCurrency(row.deductions, { market })}
                          </td>
                          <td className="py-2 pl-2 text-right font-mono font-semibold text-slate-900 tabular-nums">
                            {formatCurrency(row.net_credit, { market })}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </AccordionGlide>
          )}
        </div>
      </div>
    </SpotlightCard>
  );
}
