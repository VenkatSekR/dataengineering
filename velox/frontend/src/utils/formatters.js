export function formatINR(value, { signed = false, decimals = 2 } = {}) {
  const num = Number(value ?? 0);
  if (!Number.isFinite(num)) return '₹0.00';

  const abs = Math.abs(num);
  const formatted = abs.toLocaleString('en-IN', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });

  if (signed) {
    if (num > 0) return `+₹${formatted}`;
    if (num < 0) return `-₹${formatted}`;
    return `₹${formatted}`;
  }

  return num < 0 ? `-₹${formatted}` : `₹${formatted}`;
}

export function formatPercent(value, { signed = true } = {}) {
  const num = Number(value ?? 0);
  if (!Number.isFinite(num)) return '0.00%';
  const prefix = signed && num > 0 ? '+' : '';
  return `${prefix}${num.toFixed(2)}%`;
}

export function formatVolume(vol) {
  const num = Number(vol ?? 0);
  if (!Number.isFinite(num) || num <= 0) return '—';
  if (num >= 1e7) return `${(num / 1e7).toFixed(2)} Cr`;
  if (num >= 1e5) return `${(num / 1e5).toFixed(2)} L`;
  if (num >= 1e3) return `${(num / 1e3).toFixed(1)}K`;
  return num.toLocaleString('en-IN');
}

export function formatTimestampIST(isoString) {
  if (!isoString) return '—';
  try {
    const date = new Date(isoString);
    return date.toLocaleString('en-IN', {
      timeZone: 'Asia/Kolkata',
      day: '2-digit',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
    });
  } catch {
    return isoString;
  }
}

export function shortTicker(symbol) {
  if (!symbol) return '';
  return symbol.replace(/\.NS$/i, '');
}

export function formatChartTimeIST(unixSeconds) {
  const date = new Date(Number(unixSeconds) * 1000);
  return date.toLocaleString('en-IN', {
    timeZone: 'Asia/Kolkata',
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
}

export function formatChartTickIST(unixSeconds, tickMarkType) {
  const date = new Date(Number(unixSeconds) * 1000);
  if (tickMarkType <= 2) {
    return date.toLocaleDateString('en-IN', {
      timeZone: 'Asia/Kolkata',
      day: '2-digit',
      month: 'short',
    });
  }
  return date.toLocaleTimeString('en-IN', {
    timeZone: 'Asia/Kolkata',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
}
