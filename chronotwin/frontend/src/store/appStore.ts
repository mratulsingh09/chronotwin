/**
 * Zustand store for ChronoTwin application state.
 * Single source of truth for telemetry, UI toggles, and connection status.
 */
import { create } from 'zustand'
import type { TelemetryPacket, AppMode, VenueConfig } from '../types/telemetry'

export type ConnectionStatus = 'connecting' | 'connected' | 'disconnected' | 'error'

interface Alert {
  id: string
  ts: number
  zone: string
  message: string
  severity: 'warning' | 'critical'
}

interface AppState {
  // Telemetry
  packet: TelemetryPacket | null
  prevPacket: TelemetryPacket | null
  connectionStatus: ConnectionStatus
  latencyMs: number
  fps: number
  venue: VenueConfig | null

  // UI toggles
  showHeatmap: boolean
  showTrails: boolean
  topDownView: boolean
  mode: AppMode

  // Alerts
  alerts: Alert[]

  // Actions
  setPacket: (p: TelemetryPacket) => void
  setConnectionStatus: (s: ConnectionStatus) => void
  setLatency: (ms: number) => void
  setFps: (fps: number) => void
  setVenue: (v: VenueConfig) => void
  setShowHeatmap: (v: boolean) => void
  setShowTrails: (v: boolean) => void
  setTopDownView: (v: boolean) => void
  setMode: (m: AppMode) => void
  pushAlert: (a: Omit<Alert, 'id'>) => void
  clearAlerts: () => void
}

export const useStore = create<AppState>((set, get) => ({
  packet: null,
  prevPacket: null,
  connectionStatus: 'disconnected',
  latencyMs: 0,
  fps: 0,
  venue: null,

  showHeatmap: false,
  showTrails: true,
  topDownView: false,
  mode: 'REPLAY',

  alerts: [],

  setPacket: (p) => {
    const prev = get().packet
    // Detect new CRITICAL zones and push alerts
    const prevZoneMap = new Map(prev?.zones.map(z => [z.id, z.status]) ?? [])
    const newAlerts: Omit<Alert, 'id'>[] = []
    for (const zone of p.zones) {
      const prevStatus = prevZoneMap.get(zone.id)
      if (zone.status === 'CRITICAL' && prevStatus !== 'CRITICAL') {
        newAlerts.push({
          ts: p.ts,
          zone: zone.label,
          message: `${zone.label} reached CRITICAL density (${zone.density.toFixed(1)} p/m²)`,
          severity: 'critical',
        })
      } else if (zone.status === 'WARNING' && prevStatus === 'NORMAL') {
        newAlerts.push({
          ts: p.ts,
          zone: zone.label,
          message: `${zone.label} entered WARNING state (${zone.density.toFixed(1)} p/m²)`,
          severity: 'warning',
        })
      }
    }
    set(state => ({
      prevPacket: state.packet,
      packet: p,
      mode: p.mode,
      alerts: newAlerts.length > 0
        ? [
            ...newAlerts.map(a => ({ ...a, id: `${a.zone}-${a.ts}` })),
            ...state.alerts,
          ].slice(0, 20) // keep last 20 alerts
        : state.alerts,
    }))
  },
  setConnectionStatus: (s) => set({ connectionStatus: s }),
  setLatency: (ms) => set({ latencyMs: ms }),
  setFps: (fps) => set({ fps }),
  setVenue: (v) => set({ venue: v }),
  setShowHeatmap: (v) => set({ showHeatmap: v }),
  setShowTrails: (v) => set({ showTrails: v }),
  setTopDownView: (v) => set({ topDownView: v }),
  setMode: (m) => set({ mode: m }),
  pushAlert: (a) => set(state => ({
    alerts: [{ ...a, id: `${a.zone}-${a.ts}` }, ...state.alerts].slice(0, 20),
  })),
  clearAlerts: () => set({ alerts: [] }),
}))
