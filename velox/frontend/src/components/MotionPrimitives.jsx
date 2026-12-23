import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Check } from 'lucide-react';

/**
 * 1. MagneticButton: Subtly pulls toward the pointer on hover and springs back on leave.
 */
export function MagneticButton({
  children,
  className = '',
  strength = 0.24,
  disabled = false,
  ...props
}) {
  const btnRef = useRef(null);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const [hovering, setHovering] = useState(false);

  const handlePointerMove = (e) => {
    if (disabled || e.pointerType === 'touch') return;
    const el = btnRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const dx = (e.clientX - (rect.left + rect.width / 2)) * strength;
    const dy = (e.clientY - (rect.top + rect.height / 2)) * strength;
    setHovering(true);
    setOffset({
      x: Math.max(-7, Math.min(7, dx)),
      y: Math.max(-5, Math.min(5, dy)),
    });
  };

  const reset = () => {
    setHovering(false);
    setOffset({ x: 0, y: 0 });
  };

  return (
    <button
      ref={btnRef}
      disabled={disabled}
      onPointerMove={handlePointerMove}
      onPointerLeave={reset}
      onPointerCancel={reset}
      style={{
        transform: `translate3d(${offset.x}px, ${offset.y}px, 0)`,
        transition: hovering
          ? 'transform 120ms cubic-bezier(0.22, 1, 0.36, 1)'
          : 'transform 380ms cubic-bezier(0.22, 1, 0.36, 1)',
      }}
      className={className}
      {...props}
    >
      {children}
    </button>
  );
}

/**
 * 2. VelocityTiltCard: Subtle 3D tilt driven by pointer velocity & position.
 */
export function VelocityTiltCard({ children, className = '', maxTilt = 3.5 }) {
  const cardRef = useRef(null);
  const lastPosRef = useRef({ x: 0, y: 0, t: 0 });
  const [tilt, setTilt] = useState({ rx: 0, ry: 0, active: false });

  const handlePointerMove = (e) => {
    if (e.pointerType === 'touch') return;
    const el = cardRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const now = performance.now();
    const dt = Math.max(8, now - lastPosRef.current.t);
    const vx = (e.clientX - lastPosRef.current.x) / dt;
    const vy = (e.clientY - lastPosRef.current.y) / dt;
    lastPosRef.current = { x: e.clientX, y: e.clientY, t: now };

    const nx = (e.clientX - rect.left) / rect.width - 0.5;
    const ny = (e.clientY - rect.top) / rect.height - 0.5;

    const ry = Math.max(-maxTilt, Math.min(maxTilt, nx * maxTilt * 1.4 + vx * 1.1));
    const rx = Math.max(-maxTilt, Math.min(maxTilt, -ny * maxTilt * 1.4 - vy * 1.1));

    setTilt({ rx, ry, active: true });
  };

  const reset = () => setTilt({ rx: 0, ry: 0, active: false });

  return (
    <div
      ref={cardRef}
      onPointerMove={handlePointerMove}
      onPointerLeave={reset}
      onPointerCancel={reset}
      style={{
        transform: `perspective(900px) rotateX(${tilt.rx.toFixed(2)}deg) rotateY(${tilt.ry.toFixed(2)}deg)`,
        transition: tilt.active
          ? 'transform 130ms ease-out'
          : 'transform 420ms cubic-bezier(0.22, 1, 0.36, 1)',
        willChange: 'transform',
      }}
      className={className}
    >
      {children}
    </div>
  );
}

/**
 * 3. SquashSegmentedControl: Segmented toggle whose indicator squashes/stretches during glide.
 */
export function SquashSegmentedControl({
  options,
  value,
  onChange,
  className = '',
  activeTone = 'light', // 'light' | 'buy' | 'sell'
  size = 'md',
}) {
  const containerRef = useRef(null);
  const itemRefs = useRef(new Map());
  const [indicator, setIndicator] = useState({ left: 0, width: 0, squashing: false });
  const prevValueRef = useRef(value);
  const squashTimerRef = useRef(null);

  const measure = () => {
    const container = containerRef.current;
    const activeEl = itemRefs.current.get(value);
    if (!container || !activeEl) return;
    const cRect = container.getBoundingClientRect();
    const aRect = activeEl.getBoundingClientRect();
    const isSwitch = prevValueRef.current !== value;
    prevValueRef.current = value;

    setIndicator({
      left: aRect.left - cRect.left,
      width: aRect.width,
      squashing: isSwitch,
    });

    if (isSwitch) {
      clearTimeout(squashTimerRef.current);
      squashTimerRef.current = setTimeout(() => {
        setIndicator((prev) => ({ ...prev, squashing: false }));
      }, 170);
    }
  };

  useLayoutEffect(() => {
    measure();
  }, [value, options.length]);

  useEffect(() => {
    const obs = new ResizeObserver(measure);
    if (containerRef.current) obs.observe(containerRef.current);
    return () => {
      obs.disconnect();
      clearTimeout(squashTimerRef.current);
    };
  }, [value]);

  const pillColor =
    activeTone === 'buy'
      ? 'bg-emerald-500/15 border border-emerald-500/35 shadow-[0_4px_14px_rgba(16,185,129,0.16)]'
      : activeTone === 'sell'
        ? 'bg-rose-500/15 border border-rose-500/35 shadow-[0_4px_14px_rgba(244,63,94,0.16)]'
        : 'bg-white border border-slate-900/10 shadow-[0_2px_8px_rgba(15,23,42,0.08)]';

  return (
    <div
      ref={containerRef}
      className={`relative inline-flex items-center rounded-xl bg-slate-900/[0.055] p-1 border border-slate-900/[0.06] ${className}`}
    >
      <div
        aria-hidden="true"
        style={{
          width: `${indicator.width}px`,
          transform: `translate3d(${indicator.left}px, 0, 0) scaleX(${
            indicator.squashing ? 1.12 : 1
          }) scaleY(${indicator.squashing ? 0.88 : 1})`,
          transition:
            'transform 300ms cubic-bezier(0.22, 1, 0.36, 1), width 260ms cubic-bezier(0.22, 1, 0.36, 1), background-color 220ms ease',
        }}
        className={`pointer-events-none absolute top-1 bottom-1 left-0 rounded-lg ${pillColor}`}
      />
      {options.map((opt) => {
        const active = opt.value === value;
        return (
          <button
            key={opt.value}
            ref={(el) => {
              if (el) itemRefs.current.set(opt.value, el);
              else itemRefs.current.delete(opt.value);
            }}
            type="button"
            onClick={() => onChange(opt.value)}
            className={`relative z-10 flex items-center justify-center gap-1.5 rounded-lg font-medium select-none transition-transform duration-150 active:scale-95 ${
              size === 'sm' ? 'px-2.5 py-1 text-xs' : 'px-3.5 py-1.5 text-xs'
            } ${opt.fullWidth ? 'flex-1' : ''} ${
              active
                ? activeTone === 'buy'
                  ? 'text-emerald-700 font-semibold'
                  : activeTone === 'sell'
                    ? 'text-rose-700 font-semibold'
                    : 'text-slate-900 font-semibold'
                : 'text-slate-500 hover:text-slate-800'
            }`}
          >
            {opt.icon}
            <span>{opt.label}</span>
            {opt.badge !== undefined && (
              <span
                className={`rounded-full px-1.5 py-0.5 text-[10px] font-mono ${
                  active ? 'bg-slate-900/10 text-slate-800' : 'bg-slate-900/[0.06] text-slate-500'
                }`}
              >
                {opt.badge}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}

/**
 * 4. TapPillGlide: Measured gliding highlight pill behind tapped stock preset pills.
 */
export function TapPillGlide({ items, activeKey, onSelect, renderContent }) {
  const trackRef = useRef(null);
  const pillRefs = useRef(new Map());
  const [glide, setGlide] = useState({ left: 0, width: 0, visible: false, squashing: false });
  const prevKeyRef = useRef(activeKey);
  const timerRef = useRef(null);

  const updatePosition = () => {
    const track = trackRef.current;
    const target = pillRefs.current.get(activeKey);
    if (!track || !target) {
      setGlide((g) => ({ ...g, visible: false }));
      return;
    }
    const isChange = prevKeyRef.current !== activeKey;
    prevKeyRef.current = activeKey;

    setGlide({
      left: target.offsetLeft,
      width: target.offsetWidth,
      visible: true,
      squashing: isChange,
    });

    if (isChange) {
      clearTimeout(timerRef.current);
      timerRef.current = setTimeout(() => {
        setGlide((g) => ({ ...g, squashing: false }));
      }, 180);
    }
  };

  useLayoutEffect(() => {
    updatePosition();
  }, [activeKey, items]);

  useEffect(() => {
    const obs = new ResizeObserver(updatePosition);
    if (trackRef.current) obs.observe(trackRef.current);
    return () => {
      obs.disconnect();
      clearTimeout(timerRef.current);
    };
  }, [activeKey]);

  return (
    <div
      ref={trackRef}
      className="no-scrollbar relative flex flex-nowrap items-center gap-1.5 overflow-x-auto rounded-full bg-slate-900/[0.045] p-1 border border-slate-900/[0.06] sm:overflow-visible"
    >
      {glide.visible && (
        <div
          aria-hidden="true"
          style={{
            width: `${glide.width}px`,
            transform: `translate3d(${glide.left}px, 0, 0) scaleX(${
              glide.squashing ? 1.09 : 1
            }) scaleY(${glide.squashing ? 0.91 : 1})`,
            transition:
              'transform 320ms cubic-bezier(0.22, 1, 0.36, 1), width 280ms cubic-bezier(0.22, 1, 0.36, 1)',
          }}
          className="pointer-events-none absolute top-1 bottom-1 left-0 rounded-full bg-white border border-slate-900/[0.09] shadow-[0_2px_10px_rgba(15,23,42,0.08)]"
        />
      )}
      {items.map((item) => {
        const active = item.symbol === activeKey;
        return (
          <button
            key={item.symbol}
            ref={(el) => {
              if (el) pillRefs.current.set(item.symbol, el);
              else pillRefs.current.delete(item.symbol);
            }}
            type="button"
            onClick={() => onSelect(item.symbol)}
            className={`relative z-10 flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition-colors duration-200 active:scale-95 ${
              active ? 'text-slate-900 font-semibold' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            {renderContent(item, active)}
          </button>
        );
      })}
    </div>
  );
}

/**
 * 5. HoldToConfirmButton: Press-and-hold confirmation with smooth fill progress.
 */
export function HoldToConfirmButton({
  onConfirm,
  disabled = false,
  durationMs = 1000,
  idleLabel = 'Hold to Confirm',
  holdingLabel = 'Keep Holding…',
  doneLabel = 'Confirmed',
  className = '',
}) {
  const [progress, setProgress] = useState(0);
  const [state, setState] = useState('idle'); // 'idle' | 'holding' | 'done' | 'hint'
  const rafRef = useRef(null);
  const startRef = useRef(0);
  const hintTimerRef = useRef(null);

  const cancelHold = () => {
    if (rafRef.current) cancelAnimationFrame(rafRef.current);
    if (state === 'holding') {
      const elapsed = performance.now() - startRef.current;
      setProgress(0);
      if (elapsed < durationMs) {
        setState('hint');
        clearTimeout(hintTimerRef.current);
        hintTimerRef.current = setTimeout(() => setState('idle'), 1100);
      } else {
        setState('idle');
      }
    }
  };

  const startHold = () => {
    if (disabled || state === 'done') return;
    setState('holding');
    startRef.current = performance.now();

    const tick = (now) => {
      const pct = Math.min(100, ((now - startRef.current) / durationMs) * 100);
      setProgress(pct);
      if (pct >= 100) {
        setState('done');
        onConfirm?.();
        setTimeout(() => {
          setState('idle');
          setProgress(0);
        }, 1200);
        return;
      }
      rafRef.current = requestAnimationFrame(tick);
    };
    rafRef.current = requestAnimationFrame(tick);
  };

  useEffect(
    () => () => {
      cancelAnimationFrame(rafRef.current);
      clearTimeout(hintTimerRef.current);
    },
    []
  );

  return (
    <button
      type="button"
      disabled={disabled}
      onPointerDown={startHold}
      onPointerUp={cancelHold}
      onPointerLeave={cancelHold}
      onPointerCancel={cancelHold}
      className={`relative overflow-hidden select-none rounded-xl px-4 py-2.5 text-xs font-semibold transition-transform duration-150 active:scale-[0.98] disabled:opacity-40 ${className}`}
    >
      <span
        aria-hidden="true"
        style={{ width: `${progress}%` }}
        className="pointer-events-none absolute inset-y-0 left-0 bg-rose-500/25 transition-none"
      />
      <span className="relative z-10 flex items-center justify-center gap-1.5">
        {state === 'done' ? (
          <>
            <Check className="h-3.5 w-3.5" />
            <span>{doneLabel}</span>
          </>
        ) : state === 'holding' ? (
          <span>{holdingLabel}</span>
        ) : state === 'hint' ? (
          <span>Press &amp; Hold 1s</span>
        ) : (
          <span>{idleLabel}</span>
        )}
      </span>
    </button>
  );
}

/**
 * 6. ProgressMorphButton: Morphs from CTA button -> progress bar -> filled checkmark state.
 */
export function ProgressMorphButton({
  status = 'idle', // 'idle' | 'loading' | 'success'
  disabled = false,
  type = 'submit',
  form,
  idleLabel,
  loadingLabel = 'Executing…',
  successLabel = 'Order Filled',
  tone = 'emerald', // 'emerald' | 'rose'
  onClick,
}) {
  const isSuccess = status === 'success';
  const isLoading = status === 'loading';

  const toneClasses = isSuccess
    ? 'bg-emerald-600 text-white shadow-[0_8px_24px_rgba(5,150,105,0.25)]'
    : disabled
      ? 'bg-slate-900/[0.06] text-slate-400 border border-slate-900/[0.06] cursor-not-allowed'
      : tone === 'rose'
        ? 'bg-rose-600 hover:bg-rose-500 text-white shadow-[0_10px_28px_rgba(225,29,72,0.24)]'
        : 'bg-emerald-600 hover:bg-emerald-500 text-white shadow-[0_10px_28px_rgba(5,150,105,0.24)]';

  return (
    <MagneticButton
      type={type}
      form={form}
      onClick={onClick}
      disabled={disabled || isLoading}
      className={`relative overflow-hidden min-h-[46px] w-full rounded-xl py-3 text-sm font-semibold tracking-tight transition-all duration-300 ${
        isLoading ? 'scale-[0.985]' : ''
      } ${toneClasses}`}
    >
      {isLoading && (
        <span
          aria-hidden="true"
          className="animate-progress-sweep pointer-events-none absolute inset-y-0 left-0 w-1/2 bg-gradient-to-r from-transparent via-white/35 to-transparent"
        />
      )}
      <span className="relative z-10 flex items-center justify-center gap-2">
        {isSuccess ? (
          <>
            <Check className="h-4 w-4" />
            <span>{successLabel}</span>
          </>
        ) : isLoading ? (
          <span>{loadingLabel}</span>
        ) : (
          <span>{idleLabel}</span>
        )}
      </span>
    </MagneticButton>
  );
}
