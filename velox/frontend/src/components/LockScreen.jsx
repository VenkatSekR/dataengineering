import { useState } from 'react';
import { Lock, ShieldCheck, Zap } from 'lucide-react';
import { ProgressMorphButton, VelocityTiltCard } from './MotionPrimitives';

export default function LockScreen({ onUnlocked }) {
  const [pin, setPin] = useState('');
  const [error, setError] = useState('');
  const [status, setStatus] = useState('idle'); // 'idle' | 'loading' | 'success'

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!pin.trim() || status === 'loading') return;
    setError('');
    setStatus('loading');
    try {
      const res = await fetch('/api/auth/login', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pin }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setStatus('idle');
        setError(data.detail || 'Invalid PIN.');
        return;
      }
      setStatus('success');
      setPin('');
      setTimeout(() => onUnlocked(), 240);
    } catch {
      setStatus('idle');
      setError('Cannot reach Velox backend.');
    }
  };

  return (
    <div className="velox-bg safe-area-shell flex items-center justify-center px-4">
      <VelocityTiltCard maxTilt={3} className="w-full max-w-sm">
        <div className="glass-panel rounded-3xl p-6 sm:p-7">
          <div className="flex flex-col items-center text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-emerald-500/20 via-emerald-400/15 to-sky-400/20 border border-emerald-500/25 shadow-sm">
              <Zap className="h-5 w-5 text-emerald-600" />
            </div>
            <div className="mt-3 flex items-center gap-2">
              <h1 className="text-xl font-semibold tracking-tight text-slate-900">Velox</h1>
              <span className="rounded-full bg-emerald-500/12 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-700 border border-emerald-500/25">
                Protected
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Enter your terminal PIN to access live NSE paper trading
            </p>
          </div>

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <div>
              <label htmlFor="velox-pin" className="sr-only">
                Terminal PIN
              </label>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  id="velox-pin"
                  type="password"
                  inputMode="numeric"
                  autoComplete="current-password"
                  value={pin}
                  onChange={(e) => setPin(e.target.value)}
                  placeholder="Enter PIN"
                  className="glass-input w-full rounded-2xl py-3.5 pl-10 pr-4 text-base font-mono tracking-[0.25em] text-slate-900 placeholder:tracking-normal placeholder:font-sans placeholder:text-slate-400"
                />
              </div>
            </div>

            {error && (
              <div className="rounded-xl bg-rose-500/10 border border-rose-500/25 px-3 py-2 text-xs text-rose-700 text-center">
                {error}
              </div>
            )}

            <ProgressMorphButton
              status={status}
              disabled={!pin.trim()}
              idleLabel={
                <span className="inline-flex items-center gap-1.5">
                  <ShieldCheck className="h-4 w-4" />
                  Unlock Terminal
                </span>
              }
              loadingLabel="Verifying PIN…"
              successLabel="Unlocked"
              tone="emerald"
            />
          </form>
        </div>
      </VelocityTiltCard>
    </div>
  );
}
