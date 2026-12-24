import { useRef, useState } from 'react';
import { ArrowRight, Check, Fingerprint, Lock, Moon, Sun } from 'lucide-react';

const OTP_LENGTH = 6;

/**
 * Tactile Single-Light (315°) Neumorphic Login Screen
 * Inspired by carved crater wells, raised convex discs, step pills, and Cobalt Blue accent rings.
 */
export default function LockScreen({ onUnlocked }) {
  const [digits, setDigits] = useState(Array(OTP_LENGTH).fill(''));
  const [customMode, setCustomMode] = useState(false);
  const [customPin, setCustomPin] = useState('');
  const [darkClay, setDarkClay] = useState(false);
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
      setTimeout(() => onUnlocked(), 480);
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

  const filledCount = customMode
    ? Math.min(6, customPin.trim().length)
    : digits.filter((d) => d !== '').length;
  const activePin = customMode ? customPin : digits.join('');
  const canSubmit = customMode ? Boolean(customPin.trim()) : digits.every((d) => d !== '');
  const activeStep = status === 'success' ? 2 : filledCount > 0 ? 1 : 0;

  const isSuccess = status === 'success';
  const isLoading = status === 'loading';

  const bgShell = darkClay
    ? 'bg-[#1D2128] text-slate-100'
    : 'bg-[#ECEEF3] text-slate-900';

  const cardSurface = darkClay
    ? 'bg-[#222730] border border-white/[0.05] shadow-[-12px_-12px_28px_rgba(255,255,255,0.03),16px_18px_36px_rgba(0,0,0,0.55)]'
    : 'bg-[#EEF0F5] border border-white/85 shadow-[-12px_-12px_26px_rgba(255,255,255,0.92),14px_16px_34px_rgba(15,23,42,0.12)]';

  const craterWell = darkClay
    ? 'bg-[#1B1F27] shadow-[inset_7px_7px_16px_rgba(0,0,0,0.65),inset_-6px_-6px_14px_rgba(255,255,255,0.04)]'
    : 'bg-[#E5E8F0] shadow-[inset_7px_7px_15px_rgba(15,23,42,0.11),inset_-7px_-7px_15px_rgba(255,255,255,0.95)]';

  const raisedDisc = darkClay
    ? 'bg-[#252B35] border border-white/[0.06] shadow-[-5px_-5px_12px_rgba(255,255,255,0.04),6px_8px_16px_rgba(0,0,0,0.55)]'
    : 'bg-[#F3F5FA] border border-white/95 shadow-[-5px_-5px_12px_rgba(255,255,255,0.96),6px_8px_16px_rgba(15,23,42,0.12)]';

  const insetSlot = darkClay
    ? 'bg-[#1B1F27] border border-white/[0.04] text-slate-100 placeholder-slate-500 shadow-[inset_3px_3px_8px_rgba(0,0,0,0.6),inset_-2px_-2px_6px_rgba(255,255,255,0.03)]'
    : 'bg-[#E6E9F1] border border-white/75 text-slate-900 placeholder-slate-400 shadow-[inset_3px_3px_7px_rgba(15,23,42,0.09),inset_-3px_-3px_7px_rgba(255,255,255,0.92)]';

  return (
    <div
      className={`safe-area-shell relative flex min-h-dvh w-full flex-col items-center justify-center px-4 transition-colors duration-300 ${bgShell}`}
    >
      <div className="w-full max-w-[365px] space-y-3">
        {/* Top-right Surface Light/Dark Pill Toggle (mirrors video) */}
        <div className="flex justify-end px-2">
          <button
            type="button"
            onClick={() => setDarkClay((d) => !d)}
            aria-label="Toggle lock surface tone"
            className={`relative inline-flex h-7 w-14 items-center rounded-full p-1 transition-colors duration-250 ${insetSlot}`}
          >
            <span
              className={`flex h-5 w-5 items-center justify-center rounded-full transition-transform duration-250 ${raisedDisc} ${
                darkClay ? 'translate-x-7' : 'translate-x-0'
              }`}
            >
              {darkClay ? (
                <Moon className="h-3 w-3 text-[#0A84FF]" />
              ) : (
                <Sun className="h-3 w-3 text-[#0066FF]" />
              )}
            </span>
          </button>
        </div>

        {/* Main Carved Tactile Card */}
        <div className={`rounded-[2.25rem] p-6 sm:p-7 transition-all duration-300 ${cardSurface}`}>
          {/* Top Segmented Mode Well (6-Digit PIN | Custom PIN) */}
          <div className={`relative mx-auto flex max-w-[235px] items-center rounded-full p-1 ${insetSlot}`}>
            <button
              type="button"
              onClick={() => {
                setCustomMode(false);
                setError('');
              }}
              className={`flex-1 rounded-full py-1.5 text-xs font-semibold transition-all duration-200 ${
                !customMode
                  ? `${raisedDisc} text-[#0066FF]`
                  : darkClay
                    ? 'text-slate-400 hover:text-slate-200'
                    : 'text-slate-500 hover:text-slate-800'
              }`}
            >
              6-Digit PIN
            </button>
            <button
              type="button"
              onClick={() => {
                setCustomMode(true);
                setError('');
              }}
              className={`flex-1 rounded-full py-1.5 text-xs font-semibold transition-all duration-200 ${
                customMode
                  ? `${raisedDisc} text-[#0066FF]`
                  : darkClay
                    ? 'text-slate-400 hover:text-slate-200'
                    : 'text-slate-500 hover:text-slate-800'
              }`}
            >
              Custom PIN
            </button>
          </div>

          {/* Centerpiece Circular Crater + Raised Biometric Disc + Cobalt Blue Ring */}
          <div className="mt-7 flex flex-col items-center">
            <div className={`relative flex h-28 w-28 items-center justify-center rounded-full ${craterWell}`}>
              {/* Animated SVG Cobalt Blue Progress Ring */}
              <svg
                viewBox="0 0 100 100"
                className={`pointer-events-none absolute inset-1.5 h-[calc(100%-12px)] w-[calc(100%-12px)] -rotate-90 ${
                  isLoading ? 'animate-spin' : ''
                }`}
              >
                <circle
                  cx="50"
                  cy="50"
                  r="43"
                  fill="none"
                  stroke={isSuccess || isLoading || filledCount > 0 ? '#0066FF' : 'transparent'}
                  strokeWidth="3"
                  strokeLinecap="round"
                  strokeDasharray="270"
                  strokeDashoffset={
                    isSuccess ? 0 : isLoading ? 185 : Math.max(40, 270 - filledCount * 38)
                  }
                  style={{ transition: 'stroke-dashoffset 280ms cubic-bezier(0.22,1,0.36,1), stroke 220ms ease' }}
                />
              </svg>

              <div
                className={`relative flex h-[70px] w-[70px] items-center justify-center rounded-full transition-transform duration-200 ${raisedDisc} ${
                  isLoading ? 'scale-95' : 'scale-100'
                }`}
              >
                {isSuccess ? (
                  <Check className="h-7 w-7 stroke-[2.5] text-[#0066FF]" />
                ) : (
                  <Fingerprint
                    className={`h-7 w-7 transition-colors duration-200 ${
                      filledCount > 0
                        ? 'text-[#0066FF]'
                        : darkClay
                          ? 'text-slate-200'
                          : 'text-slate-700'
                    }`}
                  />
                )}
              </div>
            </div>

            <h1 className="mt-5 text-2xl font-bold tracking-tight">
              {isSuccess ? "You're in" : 'Welcome back'}
            </h1>
            <p className={`mt-1 text-xs ${darkClay ? 'text-slate-400' : 'text-slate-500'}`}>
              {isSuccess ? 'Signed in securely to Velox' : 'Sign in to your Velox space'}
            </p>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              submitPin(activePin);
            }}
            className="mt-6 space-y-5"
          >
            {customMode ? (
              <div className={`relative flex items-center rounded-full px-4 py-3 ${insetSlot}`}>
                <Lock className="mr-3 h-4 w-4 shrink-0 text-[#0066FF]" />
                <div className="flex-1 min-w-0">
                  <div className="text-[10px] font-medium text-slate-400 leading-none mb-0.5">
                    Terminal PIN
                  </div>
                  <input
                    type="password"
                    autoComplete="current-password"
                    value={customPin}
                    onChange={(e) => setCustomPin(e.target.value)}
                    placeholder="Enter PIN..."
                    className="w-full bg-transparent text-sm font-mono font-semibold outline-none"
                  />
                </div>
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
                    className={`h-12 w-full rounded-2xl text-center text-base font-mono font-bold outline-none transition-all duration-150 focus:ring-2 focus:ring-[#0066FF]/45 ${insetSlot} ${
                      digit ? 'ring-1 ring-[#0066FF]/40' : ''
                    }`}
                  />
                ))}
              </div>
            )}

            {error && (
              <div className="animate-badge-pop rounded-2xl bg-rose-500/12 border border-rose-500/25 px-3 py-2 text-xs text-rose-600 text-center">
                {error}
              </div>
            )}

            {/* Step Dots + Circular Raised Tactile Submit Button */}
            <div className="flex flex-col items-center gap-4 pt-1">
              <div className="flex items-center gap-1.5">
                {[0, 1, 2].map((step) => (
                  <span
                    key={step}
                    className={`h-1.5 rounded-full transition-all duration-250 ${
                      step === activeStep
                        ? 'w-5 bg-[#0066FF]'
                        : darkClay
                          ? 'w-1.5 bg-slate-600'
                          : 'w-1.5 bg-slate-300'
                    }`}
                  />
                ))}
              </div>

              <button
                type="submit"
                disabled={!canSubmit || isLoading}
                aria-label="Unlock Velox Terminal"
                className={`relative flex h-14 w-14 items-center justify-center rounded-full transition-all duration-200 active:scale-95 disabled:opacity-45 ${raisedDisc}`}
              >
                {isLoading && (
                  <span className="pointer-events-none absolute -inset-1 rounded-full border-2 border-transparent border-t-[#0066FF] border-r-[#0066FF] animate-spin" />
                )}
                {isSuccess ? (
                  <Check className="h-5 w-5 stroke-[2.5] text-[#0066FF]" />
                ) : (
                  <ArrowRight
                    className={`h-5 w-5 transition-colors ${
                      canSubmit
                        ? 'text-[#0066FF]'
                        : darkClay
                          ? 'text-slate-400'
                          : 'text-slate-600'
                    }`}
                  />
                )}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
