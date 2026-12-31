/**
 * ChronoTwin: Real-Time CCTV-to-3D Crowd Intelligence
 * Main application shell.
 */
import { useEffect, useState } from 'react'
import { useStore } from '../src/store/appStore'
import { useTelemetrySocket } from '../src/hooks/useTelemetrySocket'
import { SceneViewer } from '../src/components/SceneViewer'
import { HUD } from '../src/components/HUD'
import { ControlPanel } from '../src/components/ControlPanel'
import type { VenueConfig } from '../src/types/telemetry'

// Fallback embedded venue config matching data/venue_config.json
const DEFAULT_VENUE: VenueConfig = {
  venue_id: 'demo_station',
  name: 'Demo Transit Hub',
  floor_width_m: 40.0,
  floor_depth_m: 30.0,
  zones: [
    {
      id: 'concourse',
      label: 'Main Concourse',
      area_m2: 400.0,
      capacity: 200,
      polygon: [[0, 0], [20, 0], [20, 20], [0, 20]],
    },
    {
      id: 'gate_a',
      label: 'Gate A',
      area_m2: 50.0,
      capacity: 60,
      polygon: [[20, 0], [30, 0], [30, 10], [20, 10]],
    },
    {
      id: 'gate_b',
      label: 'Gate B',
      area_m2: 50.0,
      capacity: 60,
      polygon: [[20, 10], [30, 10], [30, 20], [20, 20]],
    },
    {
      id: 'entrance',
      label: 'Main Entrance',
      area_m2: 100.0,
      capacity: 80,
      polygon: [[0, 20], [20, 20], [20, 30], [0, 30]],
    },
  ],
  gates: [
    { id: 'gate_north', label: 'North Gate', position: [10, 0], direction: [0, 1] },
    { id: 'gate_south', label: 'South Gate', position: [10, 30], direction: [0, -1] },
    { id: 'gate_east', label: 'East Gate', position: [30, 15], direction: [-1, 0] },
  ],
  walls: [
    { from: [0, 0], to: [30, 0] },
    { from: [30, 0], to: [30, 20] },
    { from: [30, 20], to: [20, 20] },
    { from: [20, 20], to: [20, 30] },
    { from: [20, 30], to: [0, 30] },
    { from: [0, 30], to: [0, 0] },
  ],
  pillars: [
    { center: [10, 10], radius: 0.5 },
    { center: [10, 20], radius: 0.5 },
  ],
}

export default function App() {
  const [venue] = useState<VenueConfig>(DEFAULT_VENUE)
  const storeSetVenue = useStore(s => s.setVenue)

  // Start WebSocket connection with exponential backoff
  useTelemetrySocket()

  useEffect(() => {
    storeSetVenue(venue)
  }, [venue, storeSetVenue])

  return (
    <div className="relative h-screen w-screen overflow-hidden bg-slate-950">
      {/* 3D Scene Viewport */}
      <SceneViewer venue={venue} />

      {/* Glassmorphic Heads-Up Display */}
      <HUD />

      {/* Interactive Control Panel */}
      <ControlPanel />
    </div>
  )
}
