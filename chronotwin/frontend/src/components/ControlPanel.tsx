/**
 * Control Panel:
 * - Runtime Mode Switch (LIVE / REPLAY / SIMULATOR)
 * - Surge Stress-Test Controls (Gate selection, intensity slider, duration)
 * - Viewport Toggles (Top-down view, Heatmap overlay, Trails)
 */
import { useState } from 'react'
import { useStore } from '../store/appStore'
import type { AppMode } from '../types/telemetry'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export function ControlPanel() {
  const mode = useStore(s => s.mode)
  const setMode = useStore(s => s.setMode)
  const showHeatmap = useStore(s => s.showHeatmap)
  const setShowHeatmap = useStore(s => s.setShowHeatmap)
  const showTrails = useStore(s => s.showTrails)
  const setShowTrails = useStore(s => s.setShowTrails)
  const topDownView = useStore(s => s.topDownView)
  const setTopDownView = useStore(s => s.setTopDownView)

  // Surge state
  const [gateId, setGateId] = useState('gate_east')
  const [intensity, setIntensity] = useState(0.8)
  const [duration, setDuration] = useState(10)
  const [surgeStatus, setSurgeStatus] = useState<string | null>(null)

  const handleModeChange = async (newMode: AppMode) => {
    try {
      const res = await fetch(`${API_URL}/mode`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mode: newMode }),
      })
      if (res.ok) {
        setMode(newMode)
      }
    } catch {
      // optimistic update fallback
      setMode(newMode)
    }
  }

  const handleTriggerSurge = async () => {
    setSurgeStatus('Triggering surge...')
    try {
      const res = await fetch(`${API_URL}/surge`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          gate_id: gateId,
          intensity,
          duration,
        }),
      })
      const data = await res.json()
      if (res.ok) {
        setSurgeStatus(`Surge active at ${gateId}!`)
      } else {
        setSurgeStatus(data.error ?? 'Failed to trigger surge')
      }
    } catch {
      setSurgeStatus('Network error triggering surge')
    }
    setTimeout(() => setSurgeStatus(null), 4000)
  }

  return (
    <div className="pointer-events-auto absolute bottom-4 right-4 flex w-80 flex-col gap-3 rounded-xl bg-slate-900/90 p-4 font-sans text-xs text-white shadow-2xl backdrop-blur-md border border-slate-700/60">
      {/* Operating Mode Selector */}
      <div className="flex flex-col gap-1.5">
        <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
          Operating Mode
        </label>
        <div className="grid grid-cols-3 gap-1 rounded-lg bg-slate-800 p-1">
          {(['LIVE', 'REPLAY', 'SIMULATOR'] as AppMode[]).map(m => (
            <button
              key={m}
              onClick={() => handleModeChange(m)}
              className={`rounded py-1 font-semibold transition-all ${
                mode === m
                  ? 'bg-cyan-500 text-slate-950 shadow'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              {m}
            </button>
          ))}
        </div>
      </div>

      {/* Visual Toggles */}
      <div className="flex flex-col gap-1.5 border-t border-slate-800 pt-2">
        <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
          Display Controls
        </label>
        <div className="flex items-center justify-between">
          <span className="text-slate-300">Top-Down Camera</span>
          <button
            onClick={() => setTopDownView(!topDownView)}
            className={`h-5 w-9 rounded-full transition-colors ${
              topDownView ? 'bg-cyan-500' : 'bg-slate-700'
            }`}
          >
            <div
              className={`h-4 w-4 rounded-full bg-white transition-transform ${
                topDownView ? 'translate-x-4' : 'translate-x-0.5'
              }`}
            />
          </button>
        </div>

        <div className="flex items-center justify-between">
          <span className="text-slate-300">Density Heatmap</span>
          <button
            onClick={() => setShowHeatmap(!showHeatmap)}
            className={`h-5 w-9 rounded-full transition-colors ${
              showHeatmap ? 'bg-cyan-500' : 'bg-slate-700'
            }`}
          >
            <div
              className={`h-4 w-4 rounded-full bg-white transition-transform ${
                showHeatmap ? 'translate-x-4' : 'translate-x-0.5'
              }`}
            />
          </button>
        </div>

        <div className="flex items-center justify-between">
          <span className="text-slate-300">Agent Trails</span>
          <button
            onClick={() => setShowTrails(!showTrails)}
            className={`h-5 w-9 rounded-full transition-colors ${
              showTrails ? 'bg-cyan-500' : 'bg-slate-700'
            }`}
          >
            <div
              className={`h-4 w-4 rounded-full bg-white transition-transform ${
                showTrails ? 'translate-x-4' : 'translate-x-0.5'
              }`}
            />
          </button>
        </div>
      </div>

      {/* Surge Stress-Test Panel (active in SIMULATOR mode) */}
      <div className="flex flex-col gap-2 border-t border-slate-800 pt-2">
        <div className="flex items-center justify-between">
          <label className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Surge Stress Test
          </label>
          {mode !== 'SIMULATOR' && (
            <span className="text-[9px] text-amber-400">Simulator mode only</span>
          )}
        </div>

        <div className="flex gap-2">
          <select
            value={gateId}
            onChange={e => setGateId(e.target.value)}
            disabled={mode !== 'SIMULATOR'}
            className="flex-1 rounded bg-slate-800 px-2 py-1 text-slate-200 border border-slate-700 disabled:opacity-50"
          >
            <option value="gate_east">Gate East</option>
            <option value="gate_north">Gate North</option>
            <option value="gate_south">Gate South</option>
          </select>
        </div>

        <div className="flex flex-col gap-1">
          <div className="flex justify-between text-[10px] text-slate-400">
            <span>Intensity: {(intensity * 100).toFixed(0)}%</span>
            <span>Duration: {duration}s</span>
          </div>
          <input
            type="range"
            min="0.1"
            max="1.0"
            step="0.05"
            value={intensity}
            onChange={e => setIntensity(parseFloat(e.target.value))}
            disabled={mode !== 'SIMULATOR'}
            className="h-1 w-full accent-cyan-400 disabled:opacity-50"
          />
          <div className="flex items-center justify-between text-[10px] text-slate-400 mt-1">
            <span>Duration (s):</span>
            <input
              type="number"
              min="2"
              max="60"
              value={duration}
              onChange={e => setDuration(Math.max(1, parseInt(e.target.value) || 10))}
              disabled={mode !== 'SIMULATOR'}
              className="w-14 rounded bg-slate-800 px-1 py-0.5 text-center text-slate-200 border border-slate-700 disabled:opacity-50"
            />
          </div>
        </div>

        <button
          onClick={handleTriggerSurge}
          disabled={mode !== 'SIMULATOR'}
          className="rounded bg-rose-600 hover:bg-rose-500 disabled:bg-slate-800 py-1.5 font-bold tracking-wide text-white transition-all disabled:opacity-40"
        >
          Inject Surge
        </button>

        {surgeStatus && (
          <div className="text-center text-[10px] text-cyan-300 animate-pulse">
            {surgeStatus}
          </div>
        )}
      </div>
    </div>
  )
}
