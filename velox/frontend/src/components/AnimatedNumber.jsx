import { useEffect, useRef, useState } from 'react';
import { formatCurrency } from '../utils/formatters';

export default function AnimatedNumber({
  value,
  market = 'IN',
  signed = false,
  decimals = 2,
  currency = true,
  className = '',
}) {
  const target = Number.isFinite(Number(value)) ? Number(value) : 0;
  const [displayValue, setDisplayValue] = useState(target);
  const prevRef = useRef(target);
  const rafRef = useRef(null);

  useEffect(() => {
    const startValue = prevRef.current;
    const diff = target - startValue;
    if (Math.abs(diff) < 0.005) {
      prevRef.current = target;
      setDisplayValue(target);
      return;
    }

    const duration = 320;
    const startTime = performance.now();

    const step = (now) => {
      const elapsed = now - startTime;
      const progress = Math.min(1, elapsed / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      const current = startValue + diff * eased;
      setDisplayValue(current);

      if (progress < 1) {
        rafRef.current = requestAnimationFrame(step);
      } else {
        prevRef.current = target;
        setDisplayValue(target);
      }
    };

    rafRef.current = requestAnimationFrame(step);
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      prevRef.current = target;
    };
  }, [target]);

  return (
    <span className={`tabular-nums ${className}`}>
      {currency
        ? formatCurrency(displayValue, { market, signed, decimals })
        : Math.round(displayValue).toLocaleString('en-IN')}
    </span>
  );
}
