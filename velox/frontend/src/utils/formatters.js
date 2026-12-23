export const DEFAULT_USD_INR = 92.85;

export function formatCurrency(
  value,
  { market = 'IN', signed = false, decimals = 2 } = {}
) {
  const num = Number(value ?? 0);
  const isUS = String(market).toUpperCase() === 'US';
  const symbol = isUS ? '$' : '₹';
  const locale = isUS ? 'en-US' : 'en-IN';

  if (!Number.isFinite(num)) return `${symbol}0.00`;

  const abs = Math.abs(num);
  const formatted = abs.toLocaleString(locale, {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });

  if (signed) {
    if (num > 0) return `+${symbol}${formatted}`;
    if (num < 0) return `-${symbol}${formatted}`;
    return `${symbol}${formatted}`;
  }

  return num < 0 ? `-${symbol}${formatted}` : `${symbol}${formatted}`;
}

export function formatINR(value, options = {}) {
  return formatCurrency(value, { ...options, market: 'IN' });
}

export function formatUsdInr(
  usdValue,
  usdInrRate = DEFAULT_USD_INR,
  { signed = false, approx = true, decimals } = {}
) {
  const num = Number(usdValue ?? 0);
  const rate = Number(usdInrRate) > 0 ? Number(usdInrRate) : DEFAULT_USD_INR;
  const inr = num * rate;
  if (!Number.isFinite(inr)) return approx ? '≈ ₹0' : '₹0';
  const resolvedDecimals =
    decimals !== undefined ? decimals : Math.abs(inr) > 0 && Math.abs(inr) < 1000 ? 2 : 0;
  const formatted = formatCurrency(inr, {
    market: 'IN',
    signed,
    decimals: resolvedDecimals,
  });
  return approx ? `≈ ${formatted}` : formatted;
}

export function formatPercent(value, { signed = true } = {}) {
  const num = Number(value ?? 0);
  if (!Number.isFinite(num)) return '0.00%';
  const prefix = signed && num > 0 ? '+' : '';
  return `${prefix}${num.toFixed(2)}%`;
}

export function formatVolume(vol, market = 'IN') {
  const num = Number(vol ?? 0);
  if (!Number.isFinite(num) || num <= 0) return '—';
  if (String(market).toUpperCase() === 'US') {
    if (num >= 1e9) return `${(num / 1e9).toFixed(2)}B`;
    if (num >= 1e6) return `${(num / 1e6).toFixed(2)}M`;
    if (num >= 1e3) return `${(num / 1e3).toFixed(1)}K`;
    return num.toLocaleString('en-US');
  }
  if (num >= 1e7) return `${(num / 1e7).toFixed(2)} Cr`;
  if (num >= 1e5) return `${(num / 1e5).toFixed(2)} L`;
  if (num >= 1e3) return `${(num / 1e3).toFixed(1)}K`;
  return num.toLocaleString('en-IN');
}

function upperAmPm(str) {
  return String(str || '').replace(/\b(am|pm)\b/gi, (m) => m.toUpperCase());
}

export function formatTimestampMarket(isoString, market = 'IN') {
  if (!isoString) return '—';
  const isUS = String(market).toUpperCase() === 'US';
  try {
    const date = new Date(isoString);
    if (isUS) {
      return date.toLocaleString('en-US', {
        timeZone: 'America/New_York',
        day: '2-digit',
        month: 'short',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false,
      });
    }
    return upperAmPm(
      date.toLocaleString('en-IN', {
        timeZone: 'Asia/Kolkata',
        day: '2-digit',
        month: 'short',
        hour: 'numeric',
        minute: '2-digit',
        second: '2-digit',
        hour12: true,
      })
    );
  } catch {
    return isoString;
  }
}

export function formatTimestampIST(isoString) {
  return formatTimestampMarket(isoString, 'IN');
}

export function formatTimestampDual(isoString, market = 'IN') {
  const primary = formatTimestampMarket(isoString, market);
  if (String(market).toUpperCase() !== 'US' || primary === '—') {
    return { primary, ist: null };
  }
  return {
    primary: `${primary} ET`,
    ist: `${formatTimestampMarket(isoString, 'IN')} IST`,
  };
}

export function shortTicker(symbol) {
  if (!symbol) return '';
  return symbol.replace(/\.(NS|BO)$/i, '');
}

export function formatChartTimeMarket(unixSeconds, market = 'IN') {
  const isUS = String(market).toUpperCase() === 'US';
  const date = new Date(Number(unixSeconds) * 1000);
  if (!isUS) {
    return upperAmPm(
      date.toLocaleString('en-IN', {
        timeZone: 'Asia/Kolkata',
        day: '2-digit',
        month: 'short',
        hour: 'numeric',
        minute: '2-digit',
        hour12: true,
      })
    );
  }
  const etStr = date.toLocaleString('en-US', {
    timeZone: 'America/New_York',
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
  const istStr = upperAmPm(
    date.toLocaleTimeString('en-IN', {
      timeZone: 'Asia/Kolkata',
      hour: 'numeric',
      minute: '2-digit',
      hour12: true,
    })
  );
  return `${etStr} ET · ${istStr} IST`;
}

export function formatChartTickMarket(unixSeconds, tickMarkType, market = 'IN') {
  const isUS = String(market).toUpperCase() === 'US';
  const tz = isUS ? 'America/New_York' : 'Asia/Kolkata';
  const loc = isUS ? 'en-US' : 'en-IN';
  const date = new Date(Number(unixSeconds) * 1000);
  if (tickMarkType <= 2) {
    return date.toLocaleDateString(loc, {
      timeZone: tz,
      day: '2-digit',
      month: 'short',
    });
  }
  if (!isUS) {
    return upperAmPm(
      date.toLocaleTimeString(loc, {
        timeZone: tz,
        hour: 'numeric',
        minute: '2-digit',
        hour12: true,
      })
    );
  }
  return date.toLocaleTimeString(loc, {
    timeZone: tz,
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
}

export function formatChartTimeIST(unixSeconds) {
  return formatChartTimeMarket(unixSeconds, 'IN');
}

export function formatChartTickIST(unixSeconds, tickMarkType) {
  return formatChartTickMarket(unixSeconds, tickMarkType, 'IN');
}
