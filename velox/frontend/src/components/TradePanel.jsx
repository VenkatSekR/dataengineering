import { useEffect, useState } from 'react';
import { AlertCircle, ArrowDownRight, ArrowUpRight, Clock, Wallet, Zap } from 'lucide-react';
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
  intradayPosition,
  marketClock,
  onExecuteTrade,
}) {
  const [product, setProduct] = useState('DELIVERY');
  const [side, setSide] = useState('BUY');
  const [qtyInput, setQtyInput] = useState('1');
  const [submitStatus, setSubmitStatus] = useState('idle');

  const isUS = market === 'US';
  const isIntraday = product === 'INTRADAY';
  const leverage = isIntraday ? (isUS ? 4 : 5) : 1;
  const price = Number(quote?.price ?? 0);

  const productOptions = [
    { value: 'DELIVERY', label: 'Delivery (1x)', fullWidth: true },
    {
      value: 'INTRADAY',
      label: `Intraday (${isUS ? '4x' : '5x'})`,
      icon: <Zap className="h-3 w-3" />,
      fullWidth: true,
    },
  ];

  const activePos = isIntraday ? intradayPosition : position;
  const heldQty = Number(activePos?.quantity ?? 0);
  const posDir = activePos?.direction || 'LONG';

  const isClosingOrCovering =
    isIntraday && activePos
      ? (posDir === 'LONG' && side === 'SELL') || (posDir === 'SHORT' && side === 'BUY')
      : !isIntraday && side === 'SELL';

  const calcEstCharges = (qtyVal) => {
    const tot = round2(Math.max(0, qtyVal) * price);
    if (!isIntraday || tot <= 0) return 0;
    if (isUS) {
      const regFee = side === 'SELL' && tot >= 50 ? Math.max(0.02, tot * 0.00003) : 0;
      return round2(tot * 0.0002 + regFee);
    }
    const brok = Math.min(20, tot * 0.0003);
    const stt = side === 'SELL' ? tot * 0.00025 : 0;
    const exch = tot * 0.0000307;
    const gst = (brok + exch) * 0.18;
    const stamp = side === 'BUY' ? tot * 0.00003 : 0;
    return round2(brok + stt + exch + gst + stamp);
  };

  let maxMarginQty = 0;
  if (price > 0) {
    if (isUS) {
      maxMarginQty = Math.floor(((cashBalance * leverage) / price) * 1000) / 1000;
      while (
        maxMarginQty > 0 &&
        round2(round2(maxMarginQty * price) / leverage) + calcEstCharges(maxMarginQty) >
          cashBalance + 0.001
      ) {
        maxMarginQty = Math.max(0, Math.floor((maxMarginQty - 0.001) * 1000) / 1000);
      }
    } else {
      maxMarginQty = Math.floor((cashBalance * leverage) / price);
      if (isIntraday && maxMarginQty > 0) {
        while (
          maxMarginQty > 0 &&
          round2(round2(maxMarginQty * price) / leverage) + calcEstCharges(maxMarginQty) >
            cashBalance + 0.001
        ) {
          maxMarginQty -= 1;
        }
      }
    }
  }
  const maxAllowedQty = isClosingOrCovering ? heldQty : maxMarginQty;

  useEffect(() => {
    if (isClosingOrCovering && heldQty > 0 && Number(qtyInput) > heldQty) {
      setQtyInput(String(heldQty));
    }
  }, [symbol, side, product, heldQty, isClosingOrCovering]);

  const parsedQty = isUS
    ? Math.max(0, Math.round((Number(qtyInput) || 0) * 10000) / 10000)
    : Math.max(0, Math.floor(Number(qtyInput) || 0));
  const orderTotal = round2(parsedQty * price);
  const marginRequired = isIntraday ? round2(orderTotal / leverage) : orderTotal;
  const estCharges = calcEstCharges(parsedQty);

  const isBuy = side === 'BUY';
  const exceedsMargin = !isClosingOrCovering && marginRequired + estCharges > cashBalance + 0.001;
  const exceedsShares = isClosingOrCovering && parsedQty > heldQty + 1e-6;
  const invalidQty = isUS ? parsedQty < 0.001 : parsedQty <= 0;
  const noPrice = price <= 0;

  let validationError = '';
  if (noPrice) {
    validationError = 'Waiting for live quote price.';
  } else if (invalidQty) {
    validationError = isUS ? 'Enter at least 0.001 shares.' : 'Enter at least 1 share.';
  } else if (exceedsMargin) {
    validationError = `Requires ${formatCurrency(marginRequired + estCharges, { market })} margin; available ${formatCurrency(cashBalance, { market })}.`;
  } else if (exceedsShares) {
    validationError = `Only ${heldQty} ${isIntraday ? `${posDir} ` : ''}share${heldQty === 1 ? '' : 's'} open in ${shortTicker(symbol)}.`;
  }

  const canSubmit =
    submitStatus !== 'loading' && !noPrice && !invalidQty && !exceedsMargin && !exceedsShares;

  const handleQuickFill = (pct) => {
    const cap = isClosingOrCovering ? heldQty : maxMarginQty;
    if (isUS) {
      const target = Math.floor(cap * pct * 1000) / 1000;
      setQtyInput(String(Math.max(target, cap > 0 ? 0.001 : 0)));
    } else {
      const target = Math.floor(cap * pct);
      setQtyInput(String(Math.max(target, cap > 0 ? 1 : 0)));
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!canSubmit) return;
    setSubmitStatus('loading');
    try {
      const ok = await onExecuteTrade({ ticker: symbol, side, quantity: parsedQty, product });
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

  const estAvgPrice = Number(activePos?.avg_entry_price ?? activePos?.avg_buy_price ?? 0);
  const estimatedRealizedPnl =
    isClosingOrCovering && activePos && parsedQty > 0
      ? round2(
          (posDir === 'SHORT' ? estAvgPrice - price : price - estAvgPrice) * parsedQty -
            estCharges
        )
      : null;

  const releasedMargin =
    isClosingOrCovering && isIntraday && heldQty > 0
      ? round2(Number(activePos?.margin_blocked || 0) * Math.min(1, parsedQty / heldQty))
      : 0;

  const projectedCash = !isClosingOrCovering
    ? cashBalance - (marginRequired + estCharges)
    : isIntraday
      ? cashBalance + releasedMargin + (estimatedRealizedPnl ?? 0)
      : cashBalance + orderTotal - estCharges;

  const actionVerb = isIntraday
    ? isClosingOrCovering
      ? posDir === 'SHORT'
        ? `Cover Short ${parsedQty || 0}`
        : `Exit Long ${parsedQty || 0}`
      : isBuy
        ? `MIS Long ${parsedQty || 0}`
        : `MIS Short ${parsedQty || 0}`
    : isBuy
      ? `Buy ${parsedQty || 0}`
      : `Sell ${parsedQty || 0}`;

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

          <div className="mt-3 space-y-2.5">
            <SquashSegmentedControl
              size="sm"
              className="w-full"
              options={productOptions}
              value={product}
              onChange={setProduct}
            />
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
              inputMode={isUS ? 'decimal' : 'numeric'}
              min={isUS ? '0.001' : '1'}
              step={isUS ? 'any' : '1'}
              label={isUS ? 'Shares (Fractional OK)' : 'Shares (Qty)'}
              value={qtyInput}
              onChange={(e) => setQtyInput(e.target.value)}
              rightAddon={isClosingOrCovering ? `Open ${heldQty}` : `Max ${maxAllowedQty}`}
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
                  <span className="text-slate-500">
                    {isIntraday ? 'Notional Value' : 'Order Total'}
                  </span>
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
                {isIntraday && (
                  <>
                    <div className="flex items-center justify-between">
                      <span className="text-indigo-700 font-medium">
                        {isClosingOrCovering ? 'Margin Released' : `Margin Blocked (${leverage}x)`}
                      </span>
                      <div className="text-right font-mono font-semibold text-indigo-700 tabular-nums">
                        {formatCurrency(isClosingOrCovering ? releasedMargin : marginRequired, {
                          market,
                        })}
                      </div>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-slate-500">Est. Intraday Fee</span>
                      <span className="font-mono text-slate-700 tabular-nums">
                        {formatCurrency(estCharges, { market })}
                      </span>
                    </div>
                  </>
                )}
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
            idleLabel={`${actionVerb} ${shortTicker(symbol)}`}
            loadingLabel={isIntraday ? 'Executing MIS Order…' : isBuy ? 'Placing Buy Order…' : 'Placing Sell Order…'}
            successLabel="Order Filled"
          />

          {isIntraday && (
            <div className="mt-2 flex items-center justify-between text-[10px] text-indigo-700 bg-indigo-500/[0.07] border border-indigo-500/20 rounded-lg px-2.5 py-1.5">
              <span className="inline-flex items-center gap-1 font-medium">
                <Clock className="h-3 w-3" />
                Auto Square-Off
              </span>
              <span className="font-mono">
                {isUS ? '3:50 PM ET (1:20 AM IST)' : '3:15 PM IST'}
              </span>
            </div>
          )}

          {activePos && (
            <div className="mt-2 flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5 text-[11px] text-slate-500">
              <span>{isIntraday ? `Open MIS ${posDir}` : 'Current Position'}</span>
              <span className="font-mono text-slate-700 tabular-nums whitespace-nowrap">
                {activePos.quantity} sh · Avg {formatCurrency(estAvgPrice, { market })}
                {isUS ? ` (${formatUsdInr(estAvgPrice, usdInrRate)})` : ''}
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
