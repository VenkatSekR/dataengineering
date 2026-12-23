import { useEffect, useState } from 'react';
import { AlertCircle, ArrowDownRight, ArrowUpRight, Wallet } from 'lucide-react';
import {
  FloatingInput,
  ProgressMorphButton,
  SpotlightCard,
  SquashSegmentedControl,
  VelocityTiltCard,
} from './MotionPrimitives';
import { DEFAULT_USD_INR, formatCurrency, formatUsdInr, shortTicker } from '../utils/formatters';

const QUICK_PERCENTS = [0.25, 0.5, 1.0];

const SIDE_OPTIONS = [
  { value: 'BUY', label: 'BUY', icon: <ArrowUpRight className="h-3.5 w-3.5" />, fullWidth: true },
  { value: 'SELL', label: 'SELL', icon: <ArrowDownRight className="h-3.5 w-3.5" />, fullWidth: true },
];

export default function TradePanel({
  market = 'IN',
  usdInrRate = DEFAULT_USD_INR,
  symbol,
  quote,
  cashBalance,
  position,
  marketClock,
  onExecuteTrade,
}) {
  const [side, setSide] = useState('BUY');
  const [qtyInput, setQtyInput] = useState('1');
  const [submitStatus, setSubmitStatus] = useState('idle');

  const isUS = market === 'US';
  const price = Number(quote?.price ?? 0);
  const heldQty = Number(position?.quantity ?? 0);
  const maxBuyQty = price > 0 ? Math.floor(cashBalance / price) : 0;

  useEffect(() => {
    if (side === 'SELL' && heldQty > 0 && Number(qtyInput) > heldQty) {
      setQtyInput(String(heldQty));
    }
  }, [symbol, side, heldQty]);

  const parsedQty = Math.max(0, Math.floor(Number(qtyInput) || 0));
  const orderTotal = round2(parsedQty * price);

  const isBuy = side === 'BUY';
  const exceedsCash = isBuy && orderTotal > cashBalance + 0.001;
  const exceedsShares = !isBuy && parsedQty > heldQty;
  const invalidQty = parsedQty <= 0;
  const noPrice = price <= 0;

  let validationError = '';
  if (noPrice) {
    validationError = 'Waiting for live quote price.';
  } else if (invalidQty) {
    validationError = 'Enter at least 1 share.';
  } else if (exceedsCash) {
    validationError = `Exceeds available cash by ${formatCurrency(orderTotal - cashBalance, { market })}.`;
  } else if (exceedsShares) {
    validationError = `Only ${heldQty} share${heldQty === 1 ? '' : 's'} held in ${shortTicker(symbol)}.`;
  }

  const canSubmit =
    submitStatus !== 'loading' && !noPrice && !invalidQty && !exceedsCash && !exceedsShares;

  const handleQuickFill = (pct) => {
    if (isBuy) {
      const target = Math.floor(maxBuyQty * pct);
      setQtyInput(String(Math.max(target, maxBuyQty > 0 ? 1 : 0)));
    } else {
      const target = Math.floor(heldQty * pct);
      setQtyInput(String(Math.max(target, heldQty > 0 ? 1 : 0)));
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!canSubmit) return;
    setSubmitStatus('loading');
    try {
      const ok = await onExecuteTrade({ ticker: symbol, side, quantity: parsedQty });
      if (ok) {
        setSubmitStatus('success');
        setTimeout(() => setSubmitStatus('idle'), 1100);
      } else {
        setSubmitStatus('idle');
      }
    } catch {
      setSubmitStatus('idle');
    }
  };

  const projectedCash = isBuy ? cashBalance - orderTotal : cashBalance + orderTotal;
  const estimatedRealizedPnl =
    !isBuy && position && parsedQty > 0
      ? (price - Number(position.avg_buy_price)) * parsedQty
      : null;

  return (
    <SpotlightCard className="h-full">
      <aside className="glass-panel flex flex-col justify-between rounded-2xl p-4 sm:p-5 h-full">
        <div>
        <div className="flex items-start justify-between gap-2 pb-3 border-b border-slate-900/[0.07]">
          <div className="min-w-0">
            <h2 className="text-sm font-semibold text-slate-900">Order Ticket</h2>
            <p className="text-[11px] text-slate-500 truncate">
              {marketClock?.market_open ? 'Live Market Execution' : 'After-Hours Closing Price'} ·{' '}
              {shortTicker(symbol)}
            </p>
          </div>
          <div className="shrink-0 rounded-lg bg-slate-900/[0.05] px-2.5 py-1 text-right font-mono tabular-nums border border-slate-900/[0.07]">
            <div className="text-[11px] font-medium text-slate-800 whitespace-nowrap">
              {price > 0 ? formatCurrency(price, { market }) : '—'}
            </div>
            {isUS && price > 0 && (
              <div className="text-[10px] text-slate-500 whitespace-nowrap">
                {formatUsdInr(price, usdInrRate)}
              </div>
            )}
          </div>
        </div>

          <div className="mt-4">
            <SquashSegmentedControl
              className="w-full"
              options={SIDE_OPTIONS}
              value={side}
              onChange={setSide}
              activeTone={isBuy ? 'buy' : 'sell'}
            />
          </div>

          <form id="velox-trade-form" onSubmit={handleSubmit} className="mt-4 space-y-3.5">
            <FloatingInput
              id="qty-input"
              type="number"
              inputMode="numeric"
              min="1"
              step="1"
              label="Shares (Qty)"
              value={qtyInput}
              onChange={(e) => setQtyInput(e.target.value)}
              rightAddon={isBuy ? `Max ${maxBuyQty}` : `Held ${heldQty}`}
            />

            <div className="grid grid-cols-3 gap-2">
              {QUICK_PERCENTS.map((pct) => (
                <button
                  key={pct}
                  type="button"
                  onClick={() => handleQuickFill(pct)}
                  className="glass-pill min-h-[40px] sm:min-h-0 rounded-lg py-2 sm:py-1.5 text-xs font-medium text-slate-700"
                >
                  {Math.round(pct * 100)}%
                </button>
              ))}
            </div>

            <VelocityTiltCard maxTilt={2.6}>
              <div className="glass-subpanel rounded-xl p-3.5 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">
                    {marketClock?.market_open ? 'Live Price' : 'Closing Price'}
                  </span>
                  <div className="text-right font-mono tabular-nums">
                    <div className="text-slate-800">
                      {price > 0 ? formatCurrency(price, { market }) : '—'}
                    </div>
                    {isUS && price > 0 && (
                      <div className="text-[10px] text-slate-400">
                        {formatUsdInr(price, usdInrRate)}
                      </div>
                    )}
                  </div>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">Order Total</span>
                  <div className="text-right font-mono tabular-nums">
                    <div className="text-sm font-semibold text-slate-900">
                      {formatCurrency(orderTotal, { market })}
                    </div>
                    {isUS && (
                      <div className="text-[10px] text-slate-500">
                        {formatUsdInr(orderTotal, usdInrRate)}
                      </div>
                    )}
                  </div>
                </div>
                <div className="border-t border-slate-900/[0.06] pt-2 flex items-center justify-between">
                  <span className="flex items-center gap-1 text-slate-500">
                    <Wallet className="h-3 w-3" />
                    Est. Cash After
                  </span>
                  <div className="text-right font-mono tabular-nums">
                    <div className={projectedCash < 0 ? 'text-rose-600' : 'text-slate-800'}>
                      {formatCurrency(projectedCash, { market })}
                    </div>
                    {isUS && (
                      <div className="text-[10px] text-slate-400">
                        {formatUsdInr(projectedCash, usdInrRate)}
                      </div>
                    )}
                  </div>
                </div>
                {estimatedRealizedPnl !== null && (
                  <div className="flex items-center justify-between">
                    <span className="text-slate-500">Est. Realized P&amp;L</span>
                    <div className="text-right font-mono tabular-nums">
                      <div
                        className={`font-semibold ${
                          estimatedRealizedPnl >= 0 ? 'text-emerald-600' : 'text-rose-600'
                        }`}
                      >
                        {formatCurrency(estimatedRealizedPnl, { market, signed: true })}
                      </div>
                      {isUS && (
                        <div className="text-[10px] text-slate-400">
                          {formatUsdInr(estimatedRealizedPnl, usdInrRate, { signed: true })}
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </div>
            </VelocityTiltCard>

            {validationError && (
              <div className="animate-badge-pop flex items-center gap-2 rounded-xl bg-rose-500/10 border border-rose-500/25 px-3 py-2 text-xs text-rose-700">
                <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                <span>{validationError}</span>
              </div>
            )}
          </form>
        </div>

        <div className="mt-4 pt-3 border-t border-slate-900/[0.07]">
          <ProgressMorphButton
            form="velox-trade-form"
            status={submitStatus}
            disabled={!canSubmit}
            tone={isBuy ? 'emerald' : 'rose'}
            idleLabel={
              isBuy
                ? `Buy ${parsedQty || 0} ${shortTicker(symbol)}`
                : `Sell ${parsedQty || 0} ${shortTicker(symbol)}`
            }
            loadingLabel={isBuy ? 'Placing Buy Order…' : 'Placing Sell Order…'}
            successLabel="Order Filled"
          />

          {position && (
            <div className="mt-2.5 flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5 text-[11px] text-slate-500">
              <span>Current Position</span>
              <span className="font-mono text-slate-700 tabular-nums whitespace-nowrap">
                {position.quantity} sh · Avg {formatCurrency(position.avg_buy_price, { market })}
                {isUS ? ` (${formatUsdInr(position.avg_buy_price, usdInrRate)})` : ''}
              </span>
            </div>
          )}
        </div>
      </aside>
    </SpotlightCard>
  );
}

function round2(n) {
  return Math.round(n * 100) / 100;
}
