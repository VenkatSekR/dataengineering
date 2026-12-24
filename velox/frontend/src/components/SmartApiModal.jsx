import { useEffect, useState } from 'react';
import { Activity, PlugZap, ShieldCheck, Unplug, X } from 'lucide-react';
import { FloatingInput, ProgressMorphButton } from './MotionPrimitives';

export default function SmartApiModal({
  open,
  status,
  onClose,
  onConnect,
  onDisconnect,
}) {
  const [apiKey, setApiKey] = useState('');
  const [clientId, setClientId] = useState('');
  const [mpin, setMpin] = useState('');
  const [totpSecret, setTotpSecret] = useState('');
  const [connectState, setConnectState] = useState('idle');
  const [disconnecting, setDisconnecting] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [exiting, setExiting] = useState(false);

  useEffect(() => {
    if (open) {
      setExiting(false);
      setErrorMsg('');
      setConnectState('idle');
    }
  }, [open]);

  if (!open && !exiting) return null;

  const isConnected = Boolean(status?.connected);
  const isConfigured = Boolean(status?.configured);
  const wsConnected = Boolean(status?.ws_connected);

  const handleClose = () => {
    if (exiting) return;
    setExiting(true);
    setTimeout(() => {
      setExiting(false);
      onClose();
    }, 150);
  };

  const hasAllTyped = Boolean(
    apiKey.trim() && clientId.trim() && mpin.trim() && totpSecret.trim()
  );
  const canConnect = connectState !== 'loading' && (hasAllTyped || isConfigured);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!canConnect) return;
    setErrorMsg('');
    setConnectState('loading');
    try {
      const res = await onConnect({
        api_key: apiKey.trim() || undefined,
        client_id: clientId.trim() || undefined,
        mpin: mpin.trim() || undefined,
        totp_secret: totpSecret.trim() || undefined,
      });
      if (res?.ok) {
        setConnectState('success');
        setApiKey('');
        setMpin('');
        setTotpSecret('');
        setTimeout(() => {
          setConnectState('idle');
          handleClose();
        }, 900);
      } else {
        setConnectState('idle');
        setErrorMsg(res?.error || 'SmartAPI login failed.');
      }
    } catch {
      setConnectState('idle');
      setErrorMsg('Network error connecting SmartAPI.');
    }
  };

  const handleDisconnect = async (clearCredentials = false) => {
    if (disconnecting) return;
    setDisconnecting(true);
    setErrorMsg('');
    try {
      await onDisconnect(clearCredentials);
    } finally {
      setDisconnecting(false);
    }
  };

  return (
    <div
      onClick={(e) => {
        if (e.target === e.currentTarget) handleClose();
      }}
      className={`fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-slate-900/25 backdrop-blur-md p-0 sm:p-4 transition-opacity duration-150 ${
        exiting ? 'opacity-0' : 'opacity-100'
      }`}
    >
      <div
        className={`glass-panel w-full max-w-md rounded-t-3xl sm:rounded-3xl p-5 sm:p-6 ${
          exiting ? 'animate-sheet-exit' : 'animate-sheet-enter'
        }`}
      >
        <div className="mx-auto mb-3 h-1 w-10 rounded-full bg-slate-900/15 sm:hidden" />

        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div
              className={`flex h-9 w-9 items-center justify-center rounded-xl border ${
                isConnected
                  ? 'bg-emerald-500/12 border-emerald-500/25 text-emerald-600'
                  : 'bg-sky-500/12 border-sky-500/25 text-sky-600'
              }`}
            >
              <PlugZap className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-base font-semibold text-slate-900">
                Angel One SmartAPI (NSE)
              </h3>
              <p className="text-xs text-slate-500">
                Real-time NSE WebSocket &amp; historical feed · Paper trading only
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={handleClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-900/[0.06] hover:text-slate-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Live Status Summary */}
        <div className="mt-4 glass-subpanel rounded-2xl p-3.5 text-xs space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="text-slate-500">Session Status</span>
            <span
              className={`animate-badge-pop inline-flex items-center gap-1.5 font-semibold ${
                isConnected ? 'text-emerald-600' : 'text-slate-600'
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  isConnected ? 'bg-emerald-500 animate-pulse' : 'bg-slate-400'
                }`}
              />
              {isConnected
                ? wsConnected
                  ? 'Connected · WebSocket Streaming'
                  : 'Connected · REST Feed'
                : isConfigured
                  ? 'Saved (Disconnected)'
                  : 'Using Yahoo Finance'}
            </span>
          </div>

          {status?.client_id_masked && (
            <div className="flex items-center justify-between">
              <span className="text-slate-500">Client ID</span>
              <span className="font-mono text-slate-800">{status.client_id_masked}</span>
            </div>
          )}

          {isConnected && (
            <div className="flex items-center justify-between">
              <span className="text-slate-500">Live Ticks / Subscribed</span>
              <span className="inline-flex items-center gap-1 font-mono text-slate-700">
                <Activity className="h-3 w-3 text-emerald-600" />
                {status?.tick_count ?? 0} ticks · {status?.subscribed_count ?? 0} NSE
                {status?.last_tick_at ? ` (${status.last_tick_at})` : ''}
              </span>
            </div>
          )}

          {status?.last_error && !isConnected && (
            <div className="text-[11px] text-rose-600 pt-1">{status.last_error}</div>
          )}
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-3">
          <FloatingInput
            id="smartapi-key"
            type="password"
            label={isConfigured ? 'SmartAPI Key (leave blank to reuse saved)' : 'SmartAPI Key'}
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
          />

          <div className="grid grid-cols-2 gap-2.5">
            <FloatingInput
              id="smartapi-client"
              type="text"
              autoCapitalize="characters"
              label={isConfigured ? 'Client ID (saved)' : 'Client ID'}
              value={clientId}
              onChange={(e) => setClientId(e.target.value)}
            />
            <FloatingInput
              id="smartapi-mpin"
              type="password"
              inputMode="numeric"
              label={isConfigured ? 'MPIN (saved)' : 'MPIN'}
              value={mpin}
              onChange={(e) => setMpin(e.target.value)}
            />
          </div>

          <FloatingInput
            id="smartapi-totp"
            type="password"
            label={
              isConfigured
                ? 'TOTP Secret Key (saved)'
                : 'TOTP Base32 Secret Key (from Angel One Enable TOTP)'
            }
            value={totpSecret}
            onChange={(e) => setTotpSecret(e.target.value)}
          />

          <div className="flex items-start gap-2 rounded-xl bg-emerald-500/[0.06] border border-emerald-500/15 px-3 py-2 text-[11px] text-slate-600">
            <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-emerald-600 mt-0.5" />
            <span>
              Stored strictly locally &amp; gitignored (`smartapi_config.json`). Zero real-money
              orders are placed — used strictly as Velox’s **IN NSE** live quote &amp; chart feed.
            </span>
          </div>

          {errorMsg && (
            <div className="rounded-xl bg-rose-500/10 border border-rose-500/25 px-3 py-2 text-xs text-rose-700">
              {errorMsg}
            </div>
          )}

          <div className="flex flex-col gap-2 pt-1">
            <ProgressMorphButton
              status={connectState}
              disabled={!canConnect}
              tone="emerald"
              idleLabel={
                isConnected
                  ? 'Reconnect / Update SmartAPI'
                  : isConfigured && !hasAllTyped
                    ? 'Connect with Saved SmartAPI'
                    : 'Connect Angel One SmartAPI'
              }
              loadingLabel="Signing in & Starting WebSocket…"
              successLabel="SmartAPI Connected"
            />

            {(isConnected || isConfigured) && (
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  disabled={disconnecting || !isConnected}
                  onClick={() => handleDisconnect(false)}
                  className="glass-pill flex items-center justify-center gap-1.5 rounded-xl py-2 text-xs font-medium text-slate-700 disabled:opacity-40"
                >
                  <Unplug className="h-3.5 w-3.5" />
                  <span>Pause Feed</span>
                </button>
                <button
                  type="button"
                  disabled={disconnecting}
                  onClick={() => handleDisconnect(true)}
                  className="glass-pill rounded-xl py-2 text-xs font-medium text-rose-600 disabled:opacity-40"
                >
                  Clear Keys
                </button>
              </div>
            )}
          </div>
        </form>
      </div>
    </div>
  );
}
