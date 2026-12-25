import { useCallback, useEffect, useRef, useState } from 'react';
import { AlertTriangle, X } from 'lucide-react';
import {
  FloatingInput,
  HoldToConfirmButton,
  SquashSegmentedControl,
} from './MotionPrimitives';
import { DEFAULT_USD_INR, formatCurrency, formatUsdInr } from '../utils/formatters';

const IN_BALANCE_PRESETS = [100000, 500000, 1000000];
const US_BALANCE_PRESETS = [10000, 50000, 100000];

const SCOPE_OPTIONS = [
  { value: 'human', label: 'My Account', fullWidth: true },
  { value: 'bots', label: 'AI + Python', fullWidth: true },
  { value: 'all', label: 'All 3', fullWidth: true },
];

export default function ResetModal({
  open,
  market = 'IN',
  usdInrRate = DEFAULT_USD_INR,
  initialScope = 'all',
  lockedScope = null,
  onClose,
  onConfirm,
}) {
  const presets = market === 'US' ? US_BALANCE_PRESETS : IN_BALANCE_PRESETS;
  const [balance, setBalance] = useState('100000');
  const [scope, setScope] = useState(lockedScope || initialScope);
  const [submitting, setSubmitting] = useState(false);
  const [exiting, setExiting] = useState(false);
  const exitTimerRef = useRef(null);

  const handleClose = useCallback(() => {
    if (exiting) return;
    setExiting(true);
    clearTimeout(exitTimerRef.current);
    exitTimerRef.current = setTimeout(() => {
      setExiting(false);
      onClose();
    }, 150);
  }, [exiting, onClose]);

  useEffect(() => {
    if (open) {
      clearTimeout(exitTimerRef.current);
      setExiting(false);
      setScope(lockedScope || initialScope);
      setBalance('100000');
    }
  }, [open, initialScope, lockedScope, market]);

  useEffect(() => {
    if (!open) return undefined;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') handleClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, handleClose]);

  useEffect(() => () => clearTimeout(exitTimerRef.current), []);

  if (!open && !exiting) return null;

  const effectiveScope = lockedScope || scope;
  const parsedBalance = Number(balance);
  const valid = Number.isFinite(parsedBalance) && parsedBalance >= 1;

  const handleConfirm = async () => {
    if (!valid || submitting) return;
    setSubmitting(true);
    try {
      await onConfirm(parsedBalance, effectiveScope);
      handleClose();
    } finally {
      setSubmitting(false);
    }
  };

  const modalTitle =
    lockedScope === 'human'
      ? `Reset My ${market === 'US' ? 'US' : 'NSE'} Portfolio`
      : lockedScope === 'bots'
        ? `Reset ${market === 'US' ? 'US' : 'NSE'} AI & Python Bots`
        : `Reset ${market === 'US' ? 'US' : 'India NSE'} Simulation`;

  const modalSubtitle =
    lockedScope === 'human'
      ? 'Resets only your personal holdings, cash balance & trades (bots stay untouched).'
      : lockedScope === 'bots'
        ? 'Resets AI Agent & Python Quant bots only (your personal portfolio stays untouched).'
        : 'Clears open positions and order history for selected accounts.';

  return (
    <div
      onClick={(e) => {
        if (e.target === e.currentTarget) handleClose();
      }}
      className={`fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-slate-900/25 backdrop-blur-md p-0 sm:p-4 transition-opacity duration-150 ${
        exiting ? 'opacity-0' : 'opacity-100'
      }`}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={modalTitle}
        className={`glass-panel w-full max-w-md max-h-[90dvh] overflow-y-auto rounded-t-3xl sm:rounded-3xl p-5 sm:p-6 ${
          exiting ? 'animate-sheet-exit' : 'animate-sheet-enter'
        }`}
      >
        {/* Mobile bottom-sheet drag handle */}
        <div className="mx-auto mb-3 h-1 w-10 rounded-full bg-slate-900/15 sm:hidden" />

        <div className="flex items-start justify-between">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-rose-500/12 border border-rose-500/25">
              <AlertTriangle className="h-4 w-4 text-rose-600" />
            </div>
            <div>
              <h3 className="text-base font-semibold text-slate-900">
                {modalTitle}
              </h3>
              <p className="text-xs text-slate-500">
                {modalSubtitle}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={handleClose}
            aria-label="Close modal"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-900/[0.06] hover:text-slate-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-4 space-y-3.5">
          {!lockedScope && (
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1.5">
                What to Reset
              </label>
              <SquashSegmentedControl
                size="sm"
                className="w-full"
                options={SCOPE_OPTIONS}
                value={scope}
                onChange={setScope}
              />
            </div>
          )}

          <FloatingInput
            id="reset-balance"
            type="number"
            inputMode="numeric"
            min="1"
            step="1000"
            label={`Starting Virtual Cash (${market === 'US' ? '$' : '₹'})`}
            value={balance}
            onChange={(e) => setBalance(e.target.value)}
            rightAddon={market === 'US' ? 'USD' : 'INR'}
          />

          {market === 'US' && valid && (
            <div className="text-[11px] font-mono text-slate-500 px-1 -mt-1.5">
              Indian Rupee equivalent: <span className="font-semibold text-slate-700">{formatUsdInr(parsedBalance, usdInrRate)}</span>
            </div>
          )}

          <div className="grid grid-cols-3 gap-2">
            {presets.map((amt) => (
              <button
                key={amt}
                type="button"
                onClick={() => setBalance(String(amt))}
                className="glass-pill min-h-[40px] sm:min-h-0 rounded-lg py-2 sm:py-1.5 text-xs font-mono text-slate-700"
              >
                <div>{formatCurrency(amt, { market, decimals: 0 })}</div>
                {market === 'US' && (
                  <div className="text-[9px] text-slate-400">
                    {formatUsdInr(amt, usdInrRate)}
                  </div>
                )}
              </button>
            ))}
          </div>

          <div className="flex items-center justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={handleClose}
              className="glass-pill min-h-[42px] sm:min-h-0 rounded-xl px-4 py-2 text-xs font-medium text-slate-700"
            >
              Cancel
            </button>
            <HoldToConfirmButton
              disabled={!valid || submitting}
              durationMs={850}
              onConfirm={handleConfirm}
              idleLabel="Hold to Reset"
              holdingLabel="Keep Holding…"
              doneLabel="Reset Complete"
              className="min-h-[42px] sm:min-h-0 bg-rose-600 text-white hover:bg-rose-500 shadow-[0_8px_22px_rgba(225,29,72,0.25)]"
            />
          </div>
        </div>
      </div>
    </div>
  );
}
