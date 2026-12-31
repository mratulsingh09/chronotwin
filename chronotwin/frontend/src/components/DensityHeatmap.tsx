/**
 * Density Heatmap overlay projected onto the venue floor.
 * Renders a dynamic canvas texture based on live track positions.
 */
import { useRef, useEffect } from 'react'
import * as THREE from 'three'
import { useStore } from '../store/appStore'
import type { VenueConfig } from '../types/telemetry'

interface HeatmapProps {
  venue: VenueConfig
}

export function DensityHeatmap({ venue }: HeatmapProps) {
  const showHeatmap = useStore(s => s.showHeatmap)
  const packet = useStore(s => s.packet)

  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const textureRef = useRef<THREE.CanvasTexture | null>(null)

  const W = venue.floor_width_m
  const D = venue.floor_depth_m
  const RES = 256

  useEffect(() => {
    const canvas = document.createElement('canvas')
    canvas.width = RES
    canvas.height = RES
    canvasRef.current = canvas
    const texture = new THREE.CanvasTexture(canvas)
    textureRef.current = texture
  }, [])

  useEffect(() => {
    if (!showHeatmap || !canvasRef.current || !textureRef.current || !packet) return

    const canvas = canvasRef.current
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    // Clear canvas
    ctx.clearRect(0, 0, RES, RES)

    // Draw radial gradients for each track
    for (const t of packet.tracks) {
      const px = (t.x / W) * RES
      const py = (t.z / D) * RES
      const radius = 24

      const grad = ctx.createRadialGradient(px, py, 2, px, py, radius)
      grad.addColorStop(0, 'rgba(239, 68, 68, 0.45)')   // Red centre
      grad.addColorStop(0.5, 'rgba(245, 158, 11, 0.25)') // Amber mid
      grad.addColorStop(1, 'rgba(34, 197, 94, 0.0)')    // Faded green edge

      ctx.fillStyle = grad
      ctx.beginPath()
      ctx.arc(px, py, radius, 0, Math.PI * 2)
      ctx.fill()
    }

    textureRef.current.needsUpdate = true
  }, [packet, showHeatmap, W, D])

  if (!showHeatmap || !textureRef.current) return null

  return (
    <mesh position={[W / 2, 0.02, D / 2]} rotation={[-Math.PI / 2, 0, 0]}>
      <planeGeometry args={[W, D]} />
      <meshBasicMaterial
        map={textureRef.current}
        transparent
        opacity={0.8}
        blending={THREE.AdditiveBlending}
        depthWrite={false}
      />
    </mesh>
  )
}
