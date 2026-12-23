import { useRef, useState } from 'react';
import { Lock, ShieldCheck, Zap } from 'lucide-react';
import { ProgressMorphButton, VelocityTiltCard } from './MotionPrimitives';

const OTP_LENGTH = 6;

export default function LockScreen({ onUnlocked }) {
  const [digits, setDigits] = useState(Array(OTP_LENGTH).fill(''));
  const [customMode, setCustomMode] = useState(false);
  const [customPin, setCustomPin] = useState('');
  const [error, setError] = useState('');
  const [status, setStatus] = useState('idle'); // 'idle' | 'loading' | 'success'
  const inputRefs = useRef([]);

  const submitPin = async (pinValue) => {
    const cleaned = pinValue.trim();
    if (!cleaned || status === 'loading') return;
    setError('');
    setStatus('loading');
    try {
      const res = await fetch('/api/auth/login', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pin: cleaned }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setStatus('idle');
        setError(data.detail || 'Invalid PIN.');
        if (!customMode) {
          setDigits(Array(OTP_LENGTH).fill(''));
          inputRefs.current[0]?.focus();
        }
        return;
      }
      setStatus('success');
      setTimeout(() => onUnlocked(), 220);
    } catch {
      setStatus('idle');
      setError('Cannot reach Velox backend.');
    }
  };

  const handleDigitChange = (idx, rawVal) => {
    const cleaned = rawVal.replace(/\D/g, '');
    if (!cleaned) {
      const next = [...digits];
      next[idx] = '';
      setDigits(next);
      return;
    }

    // Paste or multi-digit autofill -> fill across boxes & auto-submit
    if (cleaned.length > 1) {
      const next = Array(OTP_LENGTH).fill('');
      for (let i = 0; i < Math.min(OTP_LENGTH, cleaned.length); i++) {
        next[i] = cleaned[i];
      }
      setDigits(next);
      const focusIdx = Math.min(OTP_LENGTH - 1, cleaned.length);
      inputRefs.current[focusIdx]?.focus();
      if (next.every((d) => d !== '')) {
        submitPin(next.join(''));
      }
      return;
    }

    const next = [...digits];
    next[idx] = cleaned;
    setDigits(next);

    // OTP Auto Advance
    if (idx < OTP_LENGTH - 1) {
      inputRefs.current[idx + 1]?.focus();
    } else if (next.every((d) => d !== '')) {
      submitPin(next.join(''));
    }
  };

  const handleKeyDown = (idx, e) => {
    if (e.key === 'Backspace' && !digits[idx] && idx > 0) {
      const next = [...digits];
      next[idx - 1] = '';
      setDigits(next);
      inputRefs.current[idx - 1]?.focus();
    } else if (e.key === 'ArrowLeft' && idx > 0) {
      inputRefs.current[idx - 1]?.focus();
    } else if (e.key === 'ArrowRight' && idx < OTP_LENGTH - 1) {
      inputRefs.current[idx + 1]?.focus();
    }
  };

  const handlePaste = (e) => {
    const pasted = e.clipboardData.getData('text').replace(/\D/g, '');
    if (!pasted) return;
    e.preventDefault();
    const next = Array(OTP_LENGTH).fill('');
    for (let i = 0; i < Math.min(OTP_LENGTH, pasted.length); i++) {
      next[i] = pasted[i];
    }
    setDigits(next);
    if (next.every((d) => d !== '')) {
      submitPin(next.join(''));
    } else {
      inputRefs.current[Math.min(OTP_LENGTH - 1, pasted.length)]?.focus();
    }
  };

  const activePin = customMode ? customPin : digits.join('');
  const canSubmit = customMode ? Boolean(customPin.trim()) : digits.every((d) => d !== '');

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
              <span className="animate-badge-pop rounded-full bg-emerald-500/12 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-700 border border-emerald-500/25">
                Protected
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Enter your 6-digit PIN for India &amp; US paper trading
            </p>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              submitPin(activePin);
            }}
            className="mt-6 space-y-4"
          >
            {customMode ? (
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  type="password"
                  autoComplete="current-password"
                  value={customPin}
                  onChange={(e) => setCustomPin(e.target.value)}
                  placeholder="Enter custom PIN"
                  className="glass-input w-full rounded-2xl py-3.5 pl-10 pr-4 text-base font-mono text-slate-900 placeholder:font-sans placeholder:text-slate-400"
                />
              </div>
            ) : (
              <div className="grid grid-cols-6 gap-2" onPaste={handlePaste}>
                {digits.map((digit, idx) => (
                  <input
                    key={idx}
                    ref={(el) => {
                      inputRefs.current[idx] = el;
                    }}
                    type="password"
                    inputMode="numeric"
                    maxLength={6}
                    autoComplete={idx === 0 ? 'one-time-code' : 'off'}
                    aria-label={`PIN digit ${idx + 1}`}
                    value={digit}
                    onChange={(e) => handleDigitChange(idx, e.target.value)}
                    onKeyDown={(e) => handleKeyDown(idx, e)}
                    className={`glass-input h-12 w-full rounded-xl text-center text-base font-mono font-semibold text-slate-900 transition-all duration-150 ${
                      digit ? 'border-emerald-500/40 bg-white' : ''
                    }`}
                  />
                ))}
              </div>
            )}

            {error && (
              <div className="animate-badge-pop rounded-xl bg-rose-500/10 border border-rose-500/25 px-3 py-2 text-xs text-rose-700 text-center">
                {error}
              </div>
            )}

            <ProgressMorphButton
              status={status}
              disabled={!canSubmit}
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

            <div className="text-center">
              <button
                type="button"
                onClick={() => {
                  setCustomMode((m) => !m);
                  setError('');
                }}
                className="underline-sweep text-[11px] font-medium text-slate-500 hover:text-slate-800"
              >
                {customMode ? 'Use 6-digit PIN boxes' : 'Using a custom text PIN?'}
              </button>
            </div>
          </form>
        </div>
      </VelocityTiltCard>
    </div>
  );
}
