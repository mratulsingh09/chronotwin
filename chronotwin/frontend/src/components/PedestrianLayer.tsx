/**
 * Pedestrian agents rendered as InstancedMesh capsules.
 * Interpolated between telemetry packets for smooth 60 fps motion.
 * Occluded tracks render semi-transparent.
 * Optional trailing lines show recent path history.
 */
import { useRef, useMemo, useEffect } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import { useStore } from '../store/appStore'

const MAX_AGENTS = 600
const TRAIL_LENGTH = 12
const AGENT_HEIGHT = 1.75
const AGENT_RADIUS = 0.2
const LERP_FACTOR = 0.18  // interpolation speed

// Capsule approximation: cylinder + two hemispheres
function makeCapsuleGeometry(radius: number, height: number): THREE.CapsuleGeometry {
  return new THREE.CapsuleGeometry(radius, height, 4, 8)
}

type TrailPoint = { x: number; z: number }

export function PedestrianLayer() {
  const showTrails = useStore(s => s.showTrails)
  const packet = useStore(s => s.packet)

  const meshRef = useRef<THREE.InstancedMesh>(null)
  const dummy = useMemo(() => new THREE.Object3D(), [])

  // Current interpolated positions keyed by track id
  const posMap = useRef<Map<number, { x: number; z: number; vx: number; vz: number; occ: boolean }>>(new Map())
  // Trail history
  const trailMap = useRef<Map<number, TrailPoint[]>>(new Map())
  const sceneRef = useRef<THREE.Group>(null)

  const geometry = useMemo(() => makeCapsuleGeometry(AGENT_RADIUS, AGENT_HEIGHT - AGENT_RADIUS * 2), [])
  const material = useMemo(() => new THREE.MeshStandardMaterial({
    color: '#60a5fa',
    roughness: 0.4,
    metalness: 0.1,
  }), [])

  // Update position targets when new packet arrives
  useEffect(() => {
    if (!packet) return
    const incomingIds = new Set(packet.tracks.map(t => t.id))

    // Remove stale tracks
    for (const id of posMap.current.keys()) {
      if (!incomingIds.has(id)) {
        posMap.current.delete(id)
        trailMap.current.delete(id)
      }
    }

    // Update / add tracks
    for (const t of packet.tracks) {
      posMap.current.set(t.id, { x: t.x, z: t.z, vx: t.vx, vz: t.vz, occ: t.occluded })
    }
  }, [packet])

  useFrame(() => {
    const mesh = meshRef.current
    if (!mesh || !packet) return

    const tracks = packet.tracks
    const count = Math.min(tracks.length, MAX_AGENTS)
    mesh.count = count

    for (let i = 0; i < count; i++) {
      const t = tracks[i]
      const cur = posMap.current.get(t.id)

      let ix = t.x, iz = t.z
      if (cur) {
        // Smooth interpolation
        ix = cur.x + (t.x - cur.x) * LERP_FACTOR
        iz = cur.z + (t.z - cur.z) * LERP_FACTOR
        cur.x = ix
        cur.z = iz
      }

      dummy.position.set(ix, AGENT_HEIGHT / 2, iz)
      dummy.updateMatrix()
      mesh.setMatrixAt(i, dummy.matrix)

      // Per-instance color: occluded = grey, normal = blue
      if (t.occluded) {
        mesh.setColorAt(i, new THREE.Color('#94a3b8'))
      } else {
        mesh.setColorAt(i, new THREE.Color('#60a5fa'))
      }

      // Update trail
      if (showTrails) {
        const trail = trailMap.current.get(t.id) ?? []
        trail.push({ x: ix, z: iz })
        if (trail.length > TRAIL_LENGTH) trail.shift()
        trailMap.current.set(t.id, trail)
      }
    }

    mesh.instanceMatrix.needsUpdate = true
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true
  })

  return (
    <group ref={sceneRef}>
      <instancedMesh
        ref={meshRef}
        args={[geometry, material, MAX_AGENTS]}
        castShadow
      />
    </group>
  )
}
