import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Check, ChevronDown } from 'lucide-react';

/**
 * 1. MagneticButton: Subtly pulls toward the pointer on hover with anticipation press.
 */
export function MagneticButton({
  children,
  className = '',
  strength = 0.22,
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
          ? 'transform 110ms cubic-bezier(0.42, 0, 0.58, 1)'
          : 'transform 280ms cubic-bezier(0.22, 1, 0.36, 1)',
      }}
      className={`active:scale-[0.96] ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}

/**
 * 2. VelocityTiltCard + Spotlight Border: Subtle 3D velocity tilt with cursor spotlight border.
 */
export function VelocityTiltCard({ children, className = '', maxTilt = 3.2 }) {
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

    const relX = e.clientX - rect.left;
    const relY = e.clientY - rect.top;
    el.style.setProperty('--spot-x', `${relX}px`);
    el.style.setProperty('--spot-y', `${relY}px`);

    const nx = relX / rect.width - 0.5;
    const ny = relY / rect.height - 0.5;

    const ry = Math.max(-maxTilt, Math.min(maxTilt, nx * maxTilt * 1.4 + vx * 1.0));
    const rx = Math.max(-maxTilt, Math.min(maxTilt, -ny * maxTilt * 1.4 - vy * 1.0));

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
          ? 'transform 120ms ease-out'
          : 'transform 320ms cubic-bezier(0.22, 1, 0.36, 1)',
        willChange: 'transform',
      }}
      className={`spotlight-wrap rounded-2xl ${className}`}
    >
      {children}
      <div aria-hidden="true" className="spotlight-border" />
    </div>
  );
}

/**
 * 3. SpotlightCard: Lightweight cursor-tracking border glow without tilt (for large charts/tables).
 */
export function SpotlightCard({ children, className = '' }) {
  const ref = useRef(null);

  const handleMove = (e) => {
    if (e.pointerType === 'touch' || !ref.current) return;
    const rect = ref.current.getBoundingClientRect();
    ref.current.style.setProperty('--spot-x', `${e.clientX - rect.left}px`);
    ref.current.style.setProperty('--spot-y', `${e.clientY - rect.top}px`);
  };

  return (
    <div
      ref={ref}
      onPointerMove={handleMove}
      className={`spotlight-wrap rounded-2xl ${className}`}
    >
      {children}
      <div aria-hidden="true" className="spotlight-border" />
    </div>
  );
}

/**
 * 4. SquashSegmentedControl: Squash & stretch glide with anticipation and follow-through (no bounce).
 */
export function SquashSegmentedControl({
  options,
  value,
  onChange,
  className = '',
  activeTone = 'light', // 'light' | 'buy' | 'sell' | 'us'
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
      }, 150);
    }
  };

  const optionsKey = options
    .map((o) => `${o.value}:${typeof o.label === 'string' ? o.label : ''}:${o.badge ?? ''}`)
    .join('|');

  useLayoutEffect(() => {
    measure();
  }, [value, optionsKey]);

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
        : activeTone === 'us'
          ? 'bg-[#0066FF]/12 border border-[#0066FF]/35 shadow-[0_4px_14px_rgba(0,102,255,0.16)]'
          : 'bg-gradient-to-b from-white to-[#F2F5FA] border border-white shadow-[-2px_-2px_6px_rgba(255,255,255,0.9),2px_4px_10px_rgba(15,23,42,0.1)]';

  return (
    <div
      ref={containerRef}
      className={`relative inline-flex max-w-full overflow-x-auto no-scrollbar items-center rounded-xl bg-[#E3E7F0] p-1 border border-white/75 shadow-[inset_2px_2px_5px_rgba(15,23,42,0.08),inset_-2px_-2px_5px_rgba(255,255,255,0.85)] ${className}`}
    >
      <div
        aria-hidden="true"
        style={{
          width: `${indicator.width}px`,
          transform: `translate3d(${indicator.left}px, 0, 0) scaleX(${
            indicator.squashing ? 1.15 : 1
          }) scaleY(${indicator.squashing ? 0.85 : 1})`,
          transition:
            'transform 250ms cubic-bezier(0.42, 0, 0.58, 1), width 240ms cubic-bezier(0.42, 0, 0.58, 1), background-color 200ms ease',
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
            className={`relative z-10 flex items-center justify-center gap-1.5 rounded-lg font-medium select-none transition-transform duration-100 active:scale-[0.95] ${
              size === 'sm' ? 'px-2.5 py-1 text-xs' : 'px-3.5 py-1.5 text-xs'
            } ${opt.fullWidth ? 'flex-1' : ''} ${
              active
                ? activeTone === 'buy'
                  ? 'text-emerald-700 font-semibold'
                  : activeTone === 'sell'
                    ? 'text-rose-700 font-semibold'
                    : activeTone === 'us'
                      ? 'text-sky-800 font-semibold'
                      : 'text-slate-900 font-semibold'
                : 'text-slate-500 hover:text-slate-800'
            }`}
          >
            {opt.icon}
            <span>{opt.label}</span>
            {opt.badge !== undefined && (
              <span
                key={`${opt.value}-${opt.badge}`}
                className={`animate-badge-pop rounded-full px-1.5 py-0.5 text-[10px] font-mono transition-transform duration-200 ${
                  active
                    ? 'bg-slate-900/10 text-slate-800 delay-[40ms]'
                    : 'bg-slate-900/[0.06] text-slate-500'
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
 * 5. TapPillGlide: Squash & stretch gliding pill behind tapped stock preset pills.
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
      }, 160);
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
              glide.squashing ? 1.12 : 1
            }) scaleY(${glide.squashing ? 0.88 : 1})`,
            transition:
              'transform 260ms cubic-bezier(0.42, 0, 0.58, 1), width 240ms cubic-bezier(0.42, 0, 0.58, 1)',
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
            className={`relative z-10 flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition-colors duration-200 active:scale-[0.95] ${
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
 * 6. HoldToConfirmButton: Press-and-hold confirmation with smooth progress + short-tap hint.
 */
export function HoldToConfirmButton({
  onConfirm,
  disabled = false,
  durationMs = 900,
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
  const doneTimerRef = useRef(null);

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
    if (disabled || state === 'done' || state === 'holding') return;
    setState('holding');
    startRef.current = performance.now();

    const tick = (now) => {
      const pct = Math.min(100, ((now - startRef.current) / durationMs) * 100);
      setProgress(pct);
      if (pct >= 100) {
        setState('done');
        onConfirm?.();
        clearTimeout(doneTimerRef.current);
        doneTimerRef.current = setTimeout(() => {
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
      clearTimeout(doneTimerRef.current);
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
      onKeyDown={(e) => {
        if ((e.key === ' ' || e.key === 'Enter') && !e.repeat) {
          e.preventDefault();
          startHold();
        }
      }}
      onKeyUp={(e) => {
        if (e.key === ' ' || e.key === 'Enter') {
          e.preventDefault();
          cancelHold();
        }
      }}
      className={`relative overflow-hidden select-none rounded-xl px-4 py-2.5 text-xs font-semibold transition-transform duration-100 active:scale-[0.97] disabled:opacity-40 ${className}`}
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
 * 7. ProgressMorphButton: Anticipation press + progress sweep + checkmark confirmation.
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
    ? tone === 'blue'
      ? 'bg-[#0066FF] text-white shadow-[0_8px_24px_rgba(0,102,255,0.28)]'
      : 'bg-emerald-600 text-white shadow-[0_8px_24px_rgba(5,150,105,0.25)]'
    : disabled
      ? 'bg-slate-900/[0.06] text-slate-400 border border-slate-900/[0.06] cursor-not-allowed'
      : tone === 'rose'
        ? 'bg-rose-600 hover:bg-rose-500 text-white shadow-[0_10px_28px_rgba(225,29,72,0.24)]'
        : tone === 'blue'
          ? 'bg-[#0066FF] hover:bg-[#0055D6] text-white shadow-[0_10px_28px_rgba(0,102,255,0.26)]'
          : 'bg-emerald-600 hover:bg-emerald-500 text-white shadow-[0_10px_28px_rgba(5,150,105,0.24)]';

  return (
    <MagneticButton
      type={type}
      form={form}
      onClick={onClick}
      disabled={disabled || isLoading}
      className={`relative overflow-hidden min-h-[46px] w-full rounded-xl py-3 text-sm font-semibold tracking-tight transition-all duration-250 ${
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

/**
 * 8. FloatingInput: Floating label text/number input (16px on mobile to avoid Safari auto-zoom).
 */
export function FloatingInput({
  id,
  label,
  value,
  onChange,
  type = 'text',
  inputMode,
  min,
  step,
  rightAddon,
  className = '',
  ...props
}) {
  const [focused, setFocused] = useState(false);
  const hasValue = value !== undefined && value !== null && String(value).length > 0;
  const raised = focused || hasValue;

  return (
    <div className="relative">
      <input
        id={id}
        type={type}
        inputMode={inputMode}
        min={min}
        step={step}
        value={value}
        onChange={onChange}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        placeholder=" "
        {...props}
        className={`glass-input peer w-full rounded-xl px-3.5 pt-5 pb-2 text-base font-semibold text-slate-900 font-mono tabular-nums ${
          rightAddon ? 'pr-16' : ''
        } ${className}`}
      />
      <label
        htmlFor={id}
        className={`pointer-events-none absolute left-3.5 transition-all duration-200 cubic-bezier(0.22,1,0.36,1) ${
          raised
            ? 'top-1.5 text-[10px] font-medium text-slate-500'
            : 'top-3.5 text-xs font-medium text-slate-400'
        }`}
      >
        {label}
      </label>
      {rightAddon && (
        <div className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[11px] font-mono text-slate-400">
          {rightAddon}
        </div>
      )}
    </div>
  );
}

/**
 * 9. ScrollReveal: Staggered IntersectionObserver reveal as cards enter the viewport.
 */
export function ScrollReveal({ children, index = 0, className = '' }) {
  const ref = useRef(null);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { threshold: 0.06 }
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  return (
    <div
      ref={ref}
      style={{
        transitionDelay: visible ? `${Math.min(index, 6) * 45}ms` : '0ms',
        transition:
          'opacity 280ms cubic-bezier(0.22, 1, 0.36, 1), transform 280ms cubic-bezier(0.22, 1, 0.36, 1)',
        opacity: visible ? 1 : 0,
        transform: visible ? 'translate3d(0, 0, 0)' : 'translate3d(0, 10px, 0)',
      }}
      className={className}
    >
      {children}
    </div>
  );
}

/**
 * 10. AccordionGlide: Smooth CSS grid-row accordion expansion.
 */
export function AccordionGlide({ label, children, defaultOpen = false }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="mt-2">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-500 hover:text-slate-800 transition-colors"
      >
        <ChevronDown
          className={`h-3 w-3 transition-transform duration-200 ${open ? 'rotate-180' : ''}`}
        />
        <span>{label}</span>
      </button>
      <div className="accordion-body" data-open={open}>
        <div className="accordion-inner">{children}</div>
      </div>
    </div>
  );
}

/**
 * 11. TactileToggle: Deep recessed track + convex cap lit from 315° (Cobalt Blue ON state).
 */
export function TactileToggle({
  checked = false,
  onChange,
  label = '',
  size = 'md',
  disabled = false,
}) {
  const isSm = size === 'sm';
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label || 'Toggle'}
      disabled={disabled}
      onClick={() => !disabled && onChange?.(!checked)}
      className={`relative inline-flex shrink-0 items-center rounded-full p-0.5 transition-all duration-250 cubic-bezier(0.42,0,0.58,1) active:scale-[0.95] disabled:opacity-45 ${
        isSm ? 'h-6 w-11' : 'h-7 w-[52px]'
      } ${
        checked
          ? 'bg-gradient-to-b from-[#0052D4] to-[#0A84FF] shadow-[inset_0_2px_6px_rgba(0,25,85,0.45),0_1px_0_rgba(255,255,255,0.9)]'
          : 'bg-[#DCE0EA] shadow-[inset_2.5px_2.5px_5px_rgba(15,23,42,0.16),inset_-2px_-2px_5px_rgba(255,255,255,0.85)]'
      }`}
    >
      <span
        className={`pointer-events-none block rounded-full bg-gradient-to-b from-[#FFFFFF] to-[#EAECEF] shadow-[0_2px_6px_rgba(15,23,42,0.28),inset_0_1px_1px_#FFFFFF] transition-transform duration-250 cubic-bezier(0.42,0,0.58,1) ${
          isSm ? 'h-5 w-5' : 'h-6 w-6'
        } ${
          checked
            ? isSm
              ? 'translate-x-5'
              : 'translate-x-6'
            : 'translate-x-0'
        }`}
      />
    </button>
  );
}

/**
 * 12. TactileCheckWell: Carved rounded well with Cobalt Blue checkmark rising from the recess.
 */
export function TactileCheckWell({ checked = true, tone = 'blue', size = 'sm' }) {
  const dim = size === 'sm' ? 'h-6 w-6 rounded-lg' : 'h-7 w-7 rounded-xl';
  const strokeColor =
    tone === 'rose' ? 'text-rose-600' : tone === 'amber' ? 'text-amber-600' : 'text-[#0066FF]';
  return (
    <span
      className={`inline-flex shrink-0 items-center justify-center bg-[#E4E7F0] shadow-[inset_2.5px_2.5px_5px_rgba(15,23,42,0.14),inset_-2px_-2px_5px_rgba(255,255,255,0.9)] border border-white/70 ${dim}`}
    >
      {checked ? <Check className={`h-3.5 w-3.5 stroke-[2.75] ${strokeColor}`} /> : null}
    </span>
  );
}

/**
 * 13. TactileProgressBar: Carved inset channel filled smoothly with Cobalt Blue bar.
 */
export function TactileProgressBar({ percent = 0, tone = 'blue', height = 'h-2.5' }) {
  const clamped = Math.max(0, Math.min(100, Number(percent) || 0));
  const fill =
    tone === 'rose'
      ? 'from-rose-600 to-rose-400'
      : tone === 'amber'
        ? 'from-amber-600 to-amber-400'
        : 'from-[#0052D4] to-[#0A84FF]';
  return (
    <div
      className={`w-full ${height} overflow-hidden rounded-full bg-[#DFE3ED] p-[2px] shadow-[inset_2px_2px_4px_rgba(15,23,42,0.12),inset_-2px_-2px_4px_rgba(255,255,255,0.88)]`}
    >
      <div
        style={{ width: `${clamped}%` }}
        className={`h-full rounded-full bg-gradient-to-r ${fill} shadow-[0_1px_4px_rgba(0,102,255,0.3)] transition-all duration-300`}
      />
    </div>
  );
}
