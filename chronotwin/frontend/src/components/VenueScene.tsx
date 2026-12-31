/**
 * 3D Venue scene: floor, walls, pillars, gates, zone tiles.
 * All geometry is derived from venue_config.json dimensions.
 */
import { useRef, useMemo } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import { useStore } from '../store/appStore'
import type { VenueConfig } from '../types/telemetry'
import type { ZoneTelemetry } from '../types/telemetry'

const ZONE_COLORS: Record<string, string> = {
  NORMAL: '#22c55e',
  WARNING: '#f59e0b',
  CRITICAL: '#ef4444',
}

interface ZoneTileProps {
  zone: VenueConfig['zones'][0]
  telemetry?: ZoneTelemetry
}

function ZoneTile({ zone, telemetry }: ZoneTileProps) {
  const meshRef = useRef<THREE.Mesh>(null)
  const status = telemetry?.status ?? 'NORMAL'
  const color = new THREE.Color(ZONE_COLORS[status])

  // Compute bounding box from polygon
  const xs = zone.polygon.map(p => p[0])
  const zs = zone.polygon.map(p => p[1])
  const minX = Math.min(...xs)
  const maxX = Math.max(...xs)
  const minZ = Math.min(...zs)
  const maxZ = Math.max(...zs)
  const cx = (minX + maxX) / 2
  const cz = (minZ + maxZ) / 2
  const w = maxX - minX
  const d = maxZ - minZ

  useFrame(({ clock }) => {
    if (!meshRef.current) return
    const mat = meshRef.current.material as THREE.MeshStandardMaterial
    if (status === 'CRITICAL') {
      const pulse = 0.5 + 0.5 * Math.sin(clock.getElapsedTime() * 4)
      mat.emissiveIntensity = pulse * 0.3
    } else {
      mat.emissiveIntensity = 0
    }
  })

  return (
    <mesh ref={meshRef} position={[cx, 0.01, cz]} receiveShadow>
      <boxGeometry args={[w, 0.02, d]} />
      <meshStandardMaterial
        color={color}
        transparent
        opacity={0.35}
        emissive={color}
        emissiveIntensity={0}
        roughness={0.8}
      />
    </mesh>
  )
}

interface VenueSceneProps {
  venue: VenueConfig
}

export function VenueScene({ venue }: VenueSceneProps) {
  const packet = useStore(s => s.packet)
  const zoneMap = useMemo(() => {
    const m = new Map<string, ZoneTelemetry>()
    packet?.zones.forEach(z => m.set(z.id, z))
    return m
  }, [packet])

  const { floor_width_m: W, floor_depth_m: D } = venue

  return (
    <group>
      {/* Floor */}
      <mesh position={[W / 2, 0, D / 2]} receiveShadow>
        <boxGeometry args={[W, 0.1, D]} />
        <meshStandardMaterial color="#1e293b" roughness={0.9} />
      </mesh>

      {/* Zone tiles */}
      {venue.zones.map(zone => (
        <ZoneTile
          key={zone.id}
          zone={zone}
          telemetry={zoneMap.get(zone.id)}
        />
      ))}

      {/* Walls */}
      {venue.walls.map((wall, i) => {
        const dx = wall.to[0] - wall.from[0]
        const dz = wall.to[1] - wall.from[1]
        const len = Math.sqrt(dx * dx + dz * dz)
        const cx = (wall.from[0] + wall.to[0]) / 2
        const cz = (wall.from[1] + wall.to[1]) / 2
        const angle = Math.atan2(dz, dx)
        return (
          <mesh
            key={i}
            position={[cx, 1.0, cz]}
            rotation={[0, -angle, 0]}
            castShadow
          >
            <boxGeometry args={[len, 2.0, 0.2]} />
            <meshStandardMaterial color="#334155" roughness={0.7} />
          </mesh>
        )
      })}

      {/* Pillars */}
      {venue.pillars.map((pillar, i) => (
        <mesh
          key={i}
          position={[pillar.center[0], 1.5, pillar.center[1]]}
          castShadow
        >
          <cylinderGeometry args={[pillar.radius, pillar.radius, 3.0, 12]} />
          <meshStandardMaterial color="#475569" roughness={0.6} />
        </mesh>
      ))}

      {/* Gates */}
      {venue.gates.map(gate => (
        <group key={gate.id} position={[gate.position[0], 0, gate.position[1]]}>
          <mesh position={[0, 1.0, 0]}>
            <boxGeometry args={[2.0, 2.0, 0.3]} />
            <meshStandardMaterial color="#0ea5e9" roughness={0.4} transparent opacity={0.6} />
          </mesh>
        </group>
      ))}

      {/* Soft ambient + directional lighting */}
      <ambientLight intensity={0.4} />
      <directionalLight
        position={[W * 0.5, 20, D * 0.5]}
        intensity={1.0}
        castShadow
        shadow-mapSize={[1024, 1024]}
      />
      <pointLight position={[W * 0.25, 5, D * 0.25]} intensity={0.5} color="#60a5fa" />
      <pointLight position={[W * 0.75, 5, D * 0.75]} intensity={0.5} color="#818cf8" />
    </group>
  )
}
