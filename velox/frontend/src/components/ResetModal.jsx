import { useEffect, useState } from 'react';
import { AlertTriangle, X } from 'lucide-react';
import { HoldToConfirmButton, SquashSegmentedControl } from './MotionPrimitives';
import { formatINR } from '../utils/formatters';

const BALANCE_PRESETS = [100000, 500000, 1000000];

const SCOPE_OPTIONS = [
  { value: 'human', label: 'My Account', fullWidth: true },
  { value: 'bots', label: 'AI + Python', fullWidth: true },
  { value: 'all', label: 'All 3', fullWidth: true },
];

export default function ResetModal({
  open,
  initialScope = 'all',
  onClose,
  onConfirm,
}) {
  const [balance, setBalance] = useState('100000');
  const [scope, setScope] = useState(initialScope);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (open) {
      setScope(initialScope);
    }
  }, [open, initialScope]);

  if (!open) return null;

  const parsedBalance = Number(balance);
  const valid = Number.isFinite(parsedBalance) && parsedBalance >= 1;

  const handleConfirm = async () => {
    if (!valid || submitting) return;
    setSubmitting(true);
    try {
      await onConfirm(parsedBalance, scope);
      onClose();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/25 backdrop-blur-md p-4">
      <div className="glass-panel animate-menu-pop origin-center w-full max-w-md rounded-3xl p-5 sm:p-6">
        <div className="flex items-start justify-between">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-rose-500/12 border border-rose-500/25">
              <AlertTriangle className="h-4 w-4 text-rose-600" />
            </div>
            <div>
              <h3 className="text-base font-semibold text-slate-900">Reset Simulation</h3>
              <p className="text-xs text-slate-500">
                Clears open positions and order history for selected accounts
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-900/[0.06] hover:text-slate-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-4 space-y-3.5">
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

          <div>
            <label htmlFor="reset-balance" className="block text-xs font-medium text-slate-700 mb-1.5">
              Starting Virtual Cash (₹)
            </label>
            <input
              id="reset-balance"
              type="number"
              inputMode="numeric"
              min="1"
              step="1000"
              value={balance}
              onChange={(e) => setBalance(e.target.value)}
              className="glass-input w-full rounded-xl px-3.5 py-2.5 text-base font-mono text-slate-900 tabular-nums"
            />
          </div>

          <div className="grid grid-cols-3 gap-2">
            {BALANCE_PRESETS.map((amt) => (
              <button
                key={amt}
                type="button"
                onClick={() => setBalance(String(amt))}
                className="glass-pill min-h-[40px] sm:min-h-0 rounded-lg py-2 sm:py-1.5 text-xs font-mono text-slate-700"
              >
                {formatINR(amt, { decimals: 0 })}
              </button>
            ))}
          </div>

          <div className="flex items-center justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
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
