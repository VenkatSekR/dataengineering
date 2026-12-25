import { useEffect, useMemo, useState } from 'react';
import {
  Activity,
  Bot,
  Cpu,
  KeyRound,
  PlugZap,
  RefreshCw,
  RotateCcw,
  Sparkles,
} from 'lucide-react';
import AnimatedNumber from './AnimatedNumber';
import {
  MagneticButton,
  ScrollReveal,
  SpotlightCard,
  SquashSegmentedControl,
  TactileCheckWell,
  TactileProgressBar,
  VelocityTiltCard,
} from './MotionPrimitives';
import { formatTimestampDual } from '../utils/formatters';

const EVENT_FILTERS = [
  { value: 'ALL', label: 'All Events' },
  { value: 'GEMINI', label: 'Gemini AI' },
  { value: 'SMARTAPI', label: 'SmartAPI' },
  { value: 'ARENA', label: 'Bot Runs' },
];

export default function MonitorView({
  market = 'IN',
  telemetry,
  onRefreshTelemetry,
  onResetTelemetry,
  onOpenSmartApi,
  onNavigateArena,
}) {
  const [eventFilter, setEventFilter] = useState('ALL');
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    onRefreshTelemetry?.();
  }, [onRefreshTelemetry]);

  const g = telemetry?.gemini || {};
  const s = telemetry?.smartapi || {};
  const sLive = s.live || {};
  const sEndpoints = s.endpoints || {};
  const runsByMarket = telemetry?.runs || {};
  const combinedRuns = telemetry?.runs_combined || {};
  const modelsList = g.models_list || [];
  const events = telemetry?.events || [];

  const aiIntra = combinedRuns.ai?.INTRADAY || { total: 0, success: 0, failed: 0, orders_executed: 0, success_rate_pct: 100 };
  const aiInter = combinedRuns.ai?.INTERDAY || { total: 0, success: 0, failed: 0, orders_executed: 0, success_rate_pct: 100 };
  const pyIntra = combinedRuns.python?.INTRADAY || { total: 0, success: 0, failed: 0, orders_executed: 0, success_rate_pct: 100 };
  const pyInter = combinedRuns.python?.INTERDAY || { total: 0, success: 0, failed: 0, orders_executed: 0, success_rate_pct: 100 };

  const totalIntraRuns = Number(aiIntra.total || 0) + Number(pyIntra.total || 0);
  const totalInterRuns = Number(aiInter.total || 0) + Number(pyInter.total || 0);

  const filteredEvents = useMemo(() => {
    if (eventFilter === 'ALL') return events;
    return events.filter((ev) => ev.service === eventFilter);
  }, [events, eventFilter]);

  const handleRefresh = async () => {
    setRefreshing(true);
    try {
      await onRefreshTelemetry?.();
    } finally {
      setRefreshing(false);
    }
  };

  return (
    <div className="flex flex-col gap-3.5 sm:gap-4">
      {/* 0. Top Monitor Control Strip */}
      <div className="glass-panel rounded-2xl px-4 py-3 sm:px-5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#0066FF]/12 border border-[#0066FF]/25">
            <Activity className="h-4 w-4 text-[#0066FF]" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-sm sm:text-base font-semibold text-slate-900">
                API Utilization &amp; Bot Telemetry
              </h1>
              <span className="rounded-full bg-[#0066FF]/10 border border-[#0066FF]/25 px-2 py-0.5 text-[10px] font-semibold text-[#0055D6]">
                Live Monitor
              </span>
            </div>
            <p className="text-[11px] text-slate-500">
              Gemini AI Key quota, Angel One SmartAPI stream health &amp; Intraday vs. Interday bot runs
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <MagneticButton
            type="button"
            onClick={onNavigateArena}
            className="glass-pill flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-medium text-slate-700"
          >
            <Bot className="h-3.5 w-3.5 text-[#0066FF]" />
            <span>Open Arena</span>
          </MagneticButton>
          <MagneticButton
            type="button"
            onClick={handleRefresh}
            className="glass-pill flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-medium text-slate-700"
          >
            <RefreshCw className={`h-3.5 w-3.5 text-[#0066FF] ${refreshing ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </MagneticButton>
          <MagneticButton
            type="button"
            onClick={onResetTelemetry}
            className="rounded-xl bg-rose-500/10 border border-rose-500/25 flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-500/15 spring-transition"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span>Reset Counters</span>
          </MagneticButton>
        </div>
      </div>

      {/* 1. Top Utilization Summary KPIs */}
      <section className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {/* Gemini AI Calls & Success Rate */}
        <ScrollReveal index={0}>
          <VelocityTiltCard maxTilt={3.0} className="h-full">
            <div className="glass-panel rounded-2xl p-4 sm:p-5 h-full flex flex-col justify-between gap-2.5">
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span className="inline-flex items-center gap-1.5 font-medium text-slate-700">
                  <KeyRound className="h-3.5 w-3.5 text-[#0066FF]" />
                  Gemini AI API Calls
                </span>
                <TactileCheckWell
                  checked={Boolean(g.configured)}
                  tone={g.configured ? 'blue' : 'amber'}
                  size="sm"
                />
              </div>

              <div>
                <div className="flex items-baseline gap-2">
                  <span className="text-2xl font-semibold tracking-tight text-slate-900 tabular-nums">
                    <AnimatedNumber value={g.total_calls ?? 0} decimals={0} currency={false} />
                  </span>
                  <span className="text-xs text-slate-500">calls</span>
                  <span className="text-xs font-mono font-semibold text-[#0066FF]">
                    {g.success_rate_pct ?? 100}% OK
                  </span>
                </div>
                <div className="mt-2">
                  <TactileProgressBar percent={g.success_rate_pct ?? 100} tone="blue" />
                </div>
              </div>

              <div className="flex items-center justify-between text-[11px] font-mono text-slate-500">
                <span>
                  <span className="text-emerald-600 font-semibold">{g.success_calls ?? 0}</span> ok ·{' '}
                  <span className="text-rose-600 font-semibold">{g.failed_calls ?? 0}</span> fail
                </span>
                <span>{g.avg_latency_ms ? `${g.avg_latency_ms} ms` : '—'}</span>
              </div>
            </div>
          </VelocityTiltCard>
        </ScrollReveal>

        {/* Gemini Tokens & Daily Rate Limit */}
        <ScrollReveal index={1}>
          <VelocityTiltCard maxTilt={3.0} className="h-full">
            <div className="glass-panel rounded-2xl p-4 sm:p-5 h-full flex flex-col justify-between gap-2.5">
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span className="inline-flex items-center gap-1.5 font-medium text-slate-700">
                  <Sparkles className="h-3.5 w-3.5 text-[#0066FF]" />
                  Gemini Tokens &amp; Today
                </span>
                <span className="rounded-full bg-[#0066FF]/10 px-2 py-0.5 text-[10px] font-mono font-semibold text-[#0055D6]">
                  429s: {g.rate_limited_429 ?? 0}
                </span>
              </div>

              <div>
                <div className="text-2xl font-semibold tracking-tight text-slate-900 tabular-nums">
                  {Number(g.total_tokens || 0).toLocaleString('en-IN')}{' '}
                  <span className="text-xs font-normal text-slate-500">tokens</span>
                </div>
                <div className="mt-1 text-[11px] font-mono text-slate-500">
                  In: {Number(g.prompt_tokens || 0).toLocaleString()} · Out:{' '}
                  {Number(g.output_tokens || 0).toLocaleString()}
                </div>
              </div>

              <div className="flex items-center justify-between text-[11px] text-slate-500 border-t border-slate-900/[0.06] pt-2">
                <span>Today (PT reset)</span>
                <span className="font-mono font-semibold text-slate-800">
                  {g.today_calls ?? 0} calls ({g.today_success ?? 0} ok / {g.today_failed ?? 0} fail)
                </span>
              </div>
            </div>
          </VelocityTiltCard>
        </ScrollReveal>

        {/* Angel One SmartAPI Utilization */}
        <ScrollReveal index={2}>
          <VelocityTiltCard maxTilt={3.0} className="h-full">
            <div className="glass-panel rounded-2xl p-4 sm:p-5 h-full flex flex-col justify-between gap-2.5">
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span className="inline-flex items-center gap-1.5 font-medium text-slate-700">
                  <PlugZap className="h-3.5 w-3.5 text-[#0066FF]" />
                  Angel One SmartAPI
                </span>
                <button
                  type="button"
                  onClick={onOpenSmartApi}
                  className={`rounded-full px-2 py-0.5 text-[10px] font-semibold border ${
                    sLive.ws_connected
                      ? 'bg-[#0066FF]/12 text-[#0055D6] border-[#0066FF]/30'
                      : 'bg-slate-900/[0.05] text-slate-500 border-slate-900/[0.08]'
                  }`}
                >
                  {sLive.ws_connected ? 'WS LIVE' : sLive.connected ? 'CONNECTED' : 'OFFLINE'}
                </button>
              </div>

              <div>
                <div className="flex items-baseline gap-2">
                  <span className="text-2xl font-semibold tracking-tight text-slate-900 tabular-nums">
                    {Number(sLive.tick_count || 0).toLocaleString('en-IN')}
                  </span>
                  <span className="text-xs font-medium text-slate-500">WS ticks</span>
                </div>
                <div className="mt-2">
                  <TactileProgressBar percent={s.success_rate_pct ?? 100} tone="blue" />
                </div>
              </div>

              <div className="flex items-center justify-between text-[11px] font-mono text-slate-500">
                <span>
                  REST: {s.success_calls ?? 0}/{s.total_calls ?? 0} ({s.success_rate_pct ?? 100}%)
                </span>
                <span>{sLive.subscribed_count ?? 0} symbols</span>
              </div>
            </div>
          </VelocityTiltCard>
        </ScrollReveal>

        {/* Bot Execution Cycles (Intraday vs Interday) */}
        <ScrollReveal index={3}>
          <VelocityTiltCard maxTilt={3.0} className="h-full">
            <div className="glass-panel rounded-2xl p-4 sm:p-5 h-full flex flex-col justify-between gap-2.5">
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span className="inline-flex items-center gap-1.5 font-medium text-slate-700">
                  <Bot className="h-3.5 w-3.5 text-[#0066FF]" />
                  AI + Python Quant Runs
                </span>
                <span className="font-mono text-[10px] text-slate-500">IN + US</span>
              </div>

              <div className="flex items-baseline justify-between gap-2">
                <div>
                  <div className="text-[10px] uppercase tracking-wider text-slate-400">
                    Intraday (MIS)
                  </div>
                  <div className="text-xl font-semibold text-[#0066FF] tabular-nums">
                    {totalIntraRuns}
                  </div>
                </div>
                <div className="text-right">
                  <div className="text-[10px] uppercase tracking-wider text-slate-400">
                    Interday (Swing)
                  </div>
                  <div className="text-xl font-semibold text-slate-900 tabular-nums">
                    {totalInterRuns}
                  </div>
                </div>
              </div>

              <div className="text-[11px] font-mono text-slate-500 border-t border-slate-900/[0.06] pt-2 flex justify-between">
                <span>AI: {aiIntra.total}i / {aiInter.total}d</span>
                <span>PyQ: {pyIntra.total}i / {pyInter.total}d</span>
              </div>
            </div>
          </VelocityTiltCard>
        </ScrollReveal>
      </section>

      {/* 2. Intraday vs. Interday Bot Run Breakdown (AI Agent & Python Quant Separately) */}
      <ScrollReveal index={1}>
        <section className="grid grid-cols-1 gap-3.5 lg:grid-cols-2">
          {[
            {
              id: 'ai',
              title: 'Velox AI Agent · Run Telemetry',
              subtitle: 'Gemini research + institutional rules execution stats',
              icon: <Sparkles className="h-4 w-4 text-[#0066FF]" />,
              intra: aiIntra,
              inter: aiInter,
            },
            {
              id: 'python',
              title: 'Python Quant · Run Telemetry',
              subtitle: 'Deterministic EMA20/50 + VWAP + RSI execution stats',
              icon: <Cpu className="h-4 w-4 text-amber-600" />,
              intra: pyIntra,
              inter: pyInter,
            },
          ].map((bot) => (
            <SpotlightCard key={bot.id}>
              <div className="glass-panel rounded-2xl p-4 sm:p-5 space-y-3.5 h-full">
                <div className="flex items-center justify-between pb-3 border-b border-slate-900/[0.07]">
                  <div className="flex items-center gap-2.5">
                    <div className="neo-well flex h-9 w-9 items-center justify-center rounded-xl">
                      {bot.icon}
                    </div>
                    <div>
                      <h2 className="text-sm font-semibold text-slate-900">{bot.title}</h2>
                      <p className="text-[11px] text-slate-500">{bot.subtitle}</p>
                    </div>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  {[
                    { key: 'INTRADAY', label: 'Intraday (MIS)', data: bot.intra },
                    { key: 'INTERDAY', label: 'Interday (Swing / CNC)', data: bot.inter },
                  ].map((mode) => (
                    <div key={mode.key} className="glass-subpanel rounded-2xl p-3.5 space-y-2.5">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold text-slate-800">{mode.label}</span>
                        <span className="rounded-full bg-[#0066FF]/10 px-2 py-0.5 text-[10px] font-mono font-semibold text-[#0055D6]">
                          {mode.data.success_rate_pct ?? 100}% ok
                        </span>
                      </div>

                      <div className="flex items-baseline justify-between">
                        <div className="text-2xl font-semibold text-slate-900 tabular-nums">
                          {mode.data.total ?? 0}{' '}
                          <span className="text-[11px] font-normal text-slate-500">runs</span>
                        </div>
                        <div className="text-[11px] font-mono text-slate-600">
                          {mode.data.orders_executed ?? 0} orders filled
                        </div>
                      </div>

                      <TactileProgressBar
                        percent={mode.data.success_rate_pct ?? 100}
                        tone={mode.data.failed > 0 ? 'amber' : 'blue'}
                        height="h-2"
                      />

                      <div className="flex items-center justify-between text-[11px] font-mono text-slate-500">
                        <span>
                          Success: <strong className="text-emerald-600">{mode.data.success ?? 0}</strong> ·
                          Fail: <strong className="text-rose-600">{mode.data.failed ?? 0}</strong>
                        </span>
                      </div>
                    </div>
                  ))}
                </div>

                {/* IN vs US Per-Market Breakdown */}
                <div className="grid grid-cols-2 gap-2.5 text-[11px] pt-1">
                  {['IN', 'US'].map((mktCode) => {
                    const mData = runsByMarket?.[mktCode]?.[bot.id] || {};
                    const iTot = mData.INTRADAY?.total ?? 0;
                    const dTot = mData.INTERDAY?.total ?? 0;
                    return (
                      <div
                        key={mktCode}
                        className="flex items-center justify-between rounded-xl bg-slate-900/[0.04] px-3 py-2 border border-white/70"
                      >
                        <span className="font-semibold text-slate-700">
                          {mktCode === 'IN' ? '🇮🇳 India NSE' : '🇺🇸 US 23/5'}
                        </span>
                        <span className="font-mono text-slate-600">
                          {iTot} intra · {dTot} inter
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            </SpotlightCard>
          ))}
        </section>
      </ScrollReveal>

      {/* 3. Gemini Model Router Utilization & SmartAPI Endpoints Breakdown */}
      <ScrollReveal index={2}>
        <section className="grid grid-cols-1 gap-3.5 lg:grid-cols-12">
          {/* Gemini Per-Model Table */}
          <SpotlightCard className="lg:col-span-7">
            <div className="glass-panel rounded-2xl p-4 sm:p-5 h-full space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-900/[0.07]">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">
                    Gemini Model Router Utilization
                  </h2>
                  <p className="text-[11px] text-slate-500">
                    Weighted round-robin calls, RPD headroom &amp; cooldown state
                  </p>
                </div>
                {g.last_model && (
                  <span className="rounded-full bg-[#0066FF]/10 px-2.5 py-1 text-[10px] font-mono font-semibold text-[#0055D6]">
                    Last: {g.last_model}
                  </span>
                )}
              </div>

              {modelsList.length === 0 ? (
                <div className="py-10 text-center text-xs text-slate-500">
                  No Gemini API calls recorded in this telemetry window yet. Run an AI cycle in Arena to populate live model stats.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[560px] text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-900/[0.07] text-[10px] uppercase tracking-wider text-slate-400">
                        <th className="py-2 pr-3 font-medium">Model</th>
                        <th className="py-2 px-2 text-right font-medium">Today / Cap</th>
                        <th className="py-2 px-2 text-right font-medium">Success %</th>
                        <th className="py-2 px-2 text-right font-medium">429s</th>
                        <th className="py-2 px-2 text-right font-medium">Latency</th>
                        <th className="py-2 pl-2 text-right font-medium">State</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-900/[0.06]">
                      {modelsList.map((m) => (
                        <tr key={m.model} className="hover:bg-slate-900/[0.025]">
                          <td className="py-2.5 pr-3">
                            <div className="font-mono font-semibold text-slate-900">{m.model}</div>
                            <div className="mt-1 w-32">
                              <TactileProgressBar
                                percent={m.daily_utilization_pct}
                                tone={m.daily_utilization_pct >= 80 ? 'rose' : 'blue'}
                                height="h-1.5"
                              />
                            </div>
                          </td>
                          <td className="py-2.5 px-2 text-right font-mono text-slate-700 tabular-nums">
                            {m.daily_calls}/{m.rpd_limit_hint}
                            <div className="text-[10px] text-slate-400">All: {m.calls}</div>
                          </td>
                          <td className="py-2.5 px-2 text-right font-mono tabular-nums">
                            <span className={m.success_rate_pct >= 80 ? 'text-emerald-600 font-semibold' : 'text-rose-600 font-semibold'}>
                              {m.success_rate_pct}%
                            </span>
                            <div className="text-[10px] text-slate-400">
                              {m.success}✓ / {m.failed}✕
                            </div>
                          </td>
                          <td className="py-2.5 px-2 text-right font-mono text-amber-700 tabular-nums">
                            {m.rate_limited_429}
                          </td>
                          <td className="py-2.5 px-2 text-right font-mono text-slate-600 tabular-nums">
                            {m.avg_latency_ms ? `${m.avg_latency_ms}ms` : '—'}
                          </td>
                          <td className="py-2.5 pl-2 text-right">
                            {m.cooldown_remaining_sec > 0 ? (
                              <span className="rounded-md bg-amber-500/15 px-2 py-0.5 text-[10px] font-mono font-semibold text-amber-700">
                                Cool {m.cooldown_remaining_sec}s
                              </span>
                            ) : (
                              <span className="rounded-md bg-[#0066FF]/12 px-2 py-0.5 text-[10px] font-semibold text-[#0055D6]">
                                Ready
                              </span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </SpotlightCard>

          {/* Angel One SmartAPI Endpoint Stats */}
          <SpotlightCard className="lg:col-span-5">
            <div className="glass-panel rounded-2xl p-4 sm:p-5 h-full space-y-3">
              <div className="flex items-center justify-between pb-3 border-b border-slate-900/[0.07]">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">
                    Angel One SmartAPI Endpoints
                  </h2>
                  <p className="text-[11px] text-slate-500">
                    History throttle: 0.36s lock (~2.78 / 3.0 req/s cap)
                  </p>
                </div>
                <span className="font-mono text-[10px] text-slate-500">
                  {sLive.client_id_masked || 'Not linked'}
                </span>
              </div>

              <div className="space-y-2.5">
                {[
                  { key: 'login', label: 'Session Login (TOTP)' },
                  { key: 'quotes_rest', label: 'Batch Market Quotes (REST)' },
                  { key: 'history_candles', label: 'Historical Candles (1m/5m/1D)' },
                  { key: 'scrip_master', label: 'NSE Scrip Master Sync' },
                ].map((ep) => {
                  const stats = sEndpoints[ep.key] || { calls: 0, success: 0, failed: 0, success_rate_pct: 100, avg_latency_ms: 0 };
                  return (
                    <div key={ep.key} className="glass-subpanel rounded-xl p-3 space-y-1.5 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-medium text-slate-800">{ep.label}</span>
                        <span className="font-mono text-[11px] text-slate-600">
                          {stats.calls} calls · {stats.avg_latency_ms ? `${stats.avg_latency_ms}ms` : '—'}
                        </span>
                      </div>
                      <TactileProgressBar
                        percent={stats.success_rate_pct ?? 100}
                        tone={stats.failed > 0 ? 'amber' : 'blue'}
                        height="h-1.5"
                      />
                      <div className="flex items-center justify-between text-[10px] font-mono text-slate-500">
                        <span>
                          {stats.success} ok · {stats.failed} failed ({stats.success_rate_pct}%)
                        </span>
                        {stats.last_error ? (
                          <span className="text-rose-600 truncate max-w-[160px]">{stats.last_error}</span>
                        ) : null}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </SpotlightCard>
        </section>
      </ScrollReveal>

      {/* 4. Recent API & Bot Telemetry Stream */}
      <ScrollReveal index={3}>
        <SpotlightCard>
          <section className="glass-panel rounded-2xl p-4 sm:p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-900/[0.07]">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">Recent Utilization Feed</h2>
                <p className="text-[11px] text-slate-500">
                  Latest Gemini, Angel One SmartAPI, and Bot Run events
                </p>
              </div>
              <SquashSegmentedControl
                size="sm"
                options={EVENT_FILTERS}
                value={eventFilter}
                onChange={setEventFilter}
              />
            </div>

            {filteredEvents.length === 0 ? (
              <div className="py-8 text-center text-xs text-slate-500">
                No telemetry events recorded yet for this filter.
              </div>
            ) : (
              <div className="space-y-1.5 max-h-[340px] overflow-y-auto pr-1">
                {filteredEvents.map((ev, idx) => {
                  const ts = formatTimestampDual(ev.timestamp, market);
                  const badgeCls =
                    ev.status === 'OK'
                      ? 'bg-[#0066FF]/10 text-[#0055D6] border-[#0066FF]/25'
                      : ev.status === '429'
                        ? 'bg-amber-500/15 text-amber-700 border-amber-500/30'
                        : 'bg-rose-500/12 text-rose-700 border-rose-500/25';
                  return (
                    <div
                      key={`${ev.timestamp}-${idx}`}
                      className="glass-subpanel rounded-xl px-3 py-2 flex flex-wrap items-center justify-between gap-2 text-xs"
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="rounded-md bg-slate-900/[0.06] px-1.5 py-0.5 text-[10px] font-mono font-semibold text-slate-700">
                          {ev.service}
                        </span>
                        <span className="font-medium text-slate-900 truncate">{ev.label}</span>
                        <span className={`rounded-md px-1.5 py-0.5 text-[10px] font-mono font-semibold border ${badgeCls}`}>
                          {ev.status}
                        </span>
                        {ev.detail && (
                          <span className="text-[11px] text-slate-500 truncate max-w-[320px]">
                            {ev.detail}
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-3 font-mono text-[10px] text-slate-400 whitespace-nowrap">
                        {ev.latency_ms !== null && ev.latency_ms !== undefined && (
                          <span>{ev.latency_ms}ms</span>
                        )}
                        <span>{ts.ist || ts.primary}</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        </SpotlightCard>
      </ScrollReveal>
    </div>
  );
}
