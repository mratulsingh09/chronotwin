/** Shared TypeScript types for ChronoTwin telemetry. */

export type AppMode = 'LIVE' | 'REPLAY' | 'SIMULATOR'
export type ZoneStatus = 'NORMAL' | 'WARNING' | 'CRITICAL'

export interface TrackTelemetry {
  id: number
  x: number
  z: number
  vx: number
  vz: number
  occluded: boolean
}

export interface ZoneTelemetry {
  id: string
  label: string
  count: number
  density: number
  status: ZoneStatus
  inflow: number
  ttc: number | null
  confidence: number
}

export interface TelemetryPacket {
  v: number
  ts: number
  mode: AppMode
  tracks: TrackTelemetry[]
  zones: ZoneTelemetry[]
}

export interface VenueZone {
  id: string
  label: string
  polygon: [number, number][]
  area_m2: number
  capacity: number
}

export interface VenueGate {
  id: string
  label: string
  position: [number, number]
  direction: [number, number]
}

export interface VenueWall {
  from: [number, number]
  to: [number, number]
}

export interface VenuePillar {
  center: [number, number]
  radius: number
}

export interface VenueConfig {
  venue_id: string
  name: string
  floor_width_m: number
  floor_depth_m: number
  zones: VenueZone[]
  gates: VenueGate[]
  walls: VenueWall[]
  pillars: VenuePillar[]
}
