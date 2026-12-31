/**
 * 3D Scene Viewer:
 * Canvas container with OrbitControls, top-down view animation,
 * lighting, venue geometry, pedestrian capsules, and density heatmap.
 */
import { useEffect, useRef } from 'react'
import { Canvas } from '@react-three/fiber'
import { OrbitControls } from '@react-three/drei'
import type { OrbitControls as OrbitControlsImpl } from 'three-stdlib'
import * as THREE from 'three'
import { useStore } from '../store/appStore'
import { VenueScene } from './VenueScene'
import { PedestrianLayer } from './PedestrianLayer'
import { DensityHeatmap } from './DensityHeatmap'
import type { VenueConfig } from '../types/telemetry'

interface SceneViewerProps {
  venue: VenueConfig
}

function CameraRig({ venue }: { venue: VenueConfig }) {
  const topDownView = useStore(s => s.topDownView)
  const controlsRef = useRef<OrbitControlsImpl>(null)

  const cx = venue.floor_width_m / 2
  const cz = venue.floor_depth_m / 2

  useEffect(() => {
    if (!controlsRef.current) return
    const controls = controlsRef.current

    if (topDownView) {
      // Top-down orthographic-style perspective directly overhead
      controls.object.position.set(cx, 40, cz)
      controls.target.set(cx, 0, cz)
    } else {
      // Perspective isometric angle
      controls.object.position.set(cx, 28, cz + 25)
      controls.target.set(cx, 0, cz)
    }
    controls.update()
  }, [topDownView, cx, cz])

  return (
    <OrbitControls
      ref={controlsRef}
      target={[cx, 0, cz]}
      maxPolarAngle={Math.PI / 2 - 0.05} // don't go below floor
      minDistance={5}
      maxDistance={80}
      enableDamping
      dampingFactor={0.08}
    />
  )
}

export function SceneViewer({ venue }: SceneViewerProps) {
  const cx = venue.floor_width_m / 2
  const cz = venue.floor_depth_m / 2

  return (
    <div className="h-full w-full bg-slate-950">
      <Canvas
        shadows
        camera={{
          position: [cx, 28, cz + 25],
          fov: 45,
          near: 0.1,
          far: 200,
        }}
        gl={{
          antialias: true,
          toneMapping: THREE.ACESFilmicToneMapping,
        }}
      >
        <CameraRig venue={venue} />
        <VenueScene venue={venue} />
        <PedestrianLayer />
        <DensityHeatmap venue={venue} />
      </Canvas>
    </div>
  )
}
