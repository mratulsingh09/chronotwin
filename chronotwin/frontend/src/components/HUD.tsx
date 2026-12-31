/**
 * Glassmorphic HUD overlay:
 * - Live headcount & connection status
 * - Per-zone density bars with green/amber/red indicators
 * - Time-To-Congestion (TTC) countdowns & confidence
 * - Streaming alert feed
 * - Telemetry FPS & network latency
 */
import { useStore } from '../store/appStore'

const STATUS_COLOR_MAP: Record<string, string> = {
  NORMAL: '#22c55e',
  WARNING: '#f59e0b',
  CRITICAL: '#ef4444',
}

export function HUD() {
  const packet = useStore(s => s.packet)
  const connStatus = useStore(s => s.connectionStatus)
  const fps = useStore(s => s.fps)
  const latencyMs = useStore(s => s.latencyMs)
  const alerts = useStore(s => s.alerts)
  const clearAlerts = useStore(s => s.clearAlerts)

  const totalHeadcount = packet?.tracks.length ?? 0
  const zones = packet?.zones ?? []

  return (
    <div className="pointer-events-none absolute inset-0 flex flex-col justify-between p-4 font-sans text-white select-none">
      {/* Top Bar */}
      <div className="flex items-start justify-between">
        {/* Brand & Overview */}
        <div className="pointer-events-auto flex flex-col gap-1 rounded-xl bg-slate-900/80 p-4 shadow-xl backdrop-blur-md border border-slate-700/50">
          <div className="flex items-center gap-3">
            <div className="h-3 w-3 rounded-full bg-cyan-400 shadow-[0_0_8px_#22d3ee] animate-pulse" />
            <span className="text-lg font-bold tracking-wider text-slate-100">
              CHRONOTWIN <span className="text-xs font-normal text-cyan-400">3D TWIN</span>
            </span>
          </div>
          <p className="text-xs text-slate-400">See the crowd before it becomes a crisis</p>

          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-3xl font-extrabold text-cyan-300">{totalHeadcount}</span>
            <span className="text-xs uppercase tracking-wider text-slate-400">Active Persons</span>
          </div>
        </div>

        {/* Telemetry Stats & Connection */}
        <div className="pointer-events-auto flex items-center gap-2 rounded-xl bg-slate-900/80 px-4 py-2 text-xs shadow-xl backdrop-blur-md border border-slate-700/50">
          <div className="flex items-center gap-1.5">
            <div
              className={`h-2.5 w-2.5 rounded-full ${
                connStatus === 'connected'
                  ? 'bg-emerald-500 shadow-[0_0_6px_#10b981]'
                  : connStatus === 'connecting'
                  ? 'bg-amber-400 animate-ping'
                  : 'bg-rose-500'
              }`}
            />
            <span className="font-semibold capitalize text-slate-300">{connStatus}</span>
          </div>
          <span className="text-slate-600">|</span>
          <span className="text-slate-300">
            <strong className="text-cyan-400">{fps}</strong> Hz
          </span>
          <span className="text-slate-600">|</span>
          <span className="text-slate-300">
            <strong className="text-cyan-400">{latencyMs}</strong> ms
          </span>
        </div>
      </div>

      {/* Center Left: Zone Density & Time-to-Congestion */}
      <div className="pointer-events-auto my-auto w-80 flex flex-col gap-2 rounded-xl bg-slate-900/85 p-4 shadow-2xl backdrop-blur-md border border-slate-700/50">
        <div className="flex items-center justify-between border-b border-slate-700/50 pb-2">
          <span className="text-xs font-semibold tracking-wider uppercase text-slate-400">
            Zone Intelligence
          </span>
          <span className="text-[10px] text-slate-500">Thresholds: 2.0 / 4.0 p/m²</span>
        </div>

        <div className="flex flex-col gap-3 pt-1">
          {zones.length === 0 ? (
            <div className="text-xs text-slate-500 py-2">Awaiting telemetry stream...</div>
          ) : (
            zones.map(z => {
              const statusColor = STATUS_COLOR_MAP[z.status] ?? '#22c55e'
              // Percentage towards critical threshold (4.0 p/m2)
              const pct = Math.min((z.density / 4.0) * 100, 100)

              return (
                <div key={z.id} className="flex flex-col gap-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium text-slate-200">{z.label}</span>
                    <span className="font-mono text-[11px]" style={{ color: statusColor }}>
                      {z.density.toFixed(2)} p/m² ({z.count})
                    </span>
                  </div>

                  {/* Progress bar */}
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                    <div
                      className="h-full transition-all duration-300"
                      style={{
                        width: `${pct}%`,
                        backgroundColor: statusColor,
                      }}
                    />
                  </div>

                  {/* Forecast Time-to-Congestion */}
                  {z.ttc !== null ? (
                    <div className="flex items-center justify-between text-[10px] text-amber-300">
                      <span>TTC Estimate:</span>
                      <span className="font-mono font-bold">
                        {z.ttc}s ({(z.confidence * 100).toFixed(0)}% conf)
                      </span>
                    </div>
                  ) : (
                    <div className="text-[10px] text-slate-500">Inflow stable</div>
                  )}
                </div>
              )
            })
          )}
        </div>
      </div>

      {/* Bottom Alert Feed */}
      {alerts.length > 0 && (
        <div className="pointer-events-auto flex max-h-32 w-96 flex-col gap-1.5 overflow-y-auto rounded-xl bg-slate-900/90 p-3 shadow-2xl backdrop-blur-md border border-slate-700/60">
          <div className="flex items-center justify-between border-b border-slate-800 pb-1">
            <span className="text-[11px] font-semibold text-rose-400">Live Crowd Alerts</span>
            <button
              onClick={clearAlerts}
              className="text-[10px] text-slate-400 hover:text-white"
            >
              Clear
            </button>
          </div>
          {alerts.slice(0, 5).map(a => (
            <div
              key={a.id}
              className={`rounded px-2 py-1 text-[11px] border-l-2 ${
                a.severity === 'critical'
                  ? 'bg-rose-950/60 text-rose-200 border-rose-500'
                  : 'bg-amber-950/60 text-amber-200 border-amber-500'
              }`}
            >
              {a.message}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
