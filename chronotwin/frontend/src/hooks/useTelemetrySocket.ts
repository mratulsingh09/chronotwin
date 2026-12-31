/**
 * WebSocket hook with exponential backoff reconnect.
 * Parses TelemetryPacket messages and feeds them to the store.
 */
import { useEffect, useRef, useCallback } from 'react'
import { useStore } from '../store/appStore'

const WS_URL = import.meta.env.VITE_WS_URL ?? 'ws://localhost:8000/ws/telemetry'
const INITIAL_DELAY = 500
const MAX_DELAY = 30_000
const BACKOFF_FACTOR = 1.5

export function useTelemetrySocket(): void {
  const setPacket = useStore(s => s.setPacket)
  const setStatus = useStore(s => s.setConnectionStatus)
  const setLatency = useStore(s => s.setLatency)
  const setFps = useStore(s => s.setFps)

  const wsRef = useRef<WebSocket | null>(null)
  const delayRef = useRef(INITIAL_DELAY)
  const retryRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const lastMsgRef = useRef<number>(0)
  const fpsCountRef = useRef<number>(0)
  const fpsTimerRef = useRef<ReturnType<typeof setInterval> | null>(null)

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return

    setStatus('connecting')
    const ws = new WebSocket(WS_URL)
    wsRef.current = ws

    ws.onopen = () => {
      setStatus('connected')
      delayRef.current = INITIAL_DELAY
    }

    ws.onmessage = (event: MessageEvent<string>) => {
      try {
        const now = performance.now()
        const packet = JSON.parse(event.data)
        const serverTs = packet.ts * 1000 // server Unix ts → ms
        setLatency(Math.round(Date.now() - serverTs))
        setPacket(packet)
        lastMsgRef.current = now
        fpsCountRef.current++
      } catch {
        // malformed packet — ignore
      }
    }

    ws.onerror = () => {
      setStatus('error')
    }

    ws.onclose = () => {
      setStatus('disconnected')
      wsRef.current = null
      // Exponential backoff
      const delay = delayRef.current
      delayRef.current = Math.min(delay * BACKOFF_FACTOR, MAX_DELAY)
      retryRef.current = setTimeout(connect, delay)
    }
  }, [setPacket, setStatus, setLatency])

  useEffect(() => {
    connect()

    // FPS meter: count messages per second
    fpsTimerRef.current = setInterval(() => {
      setFps(fpsCountRef.current)
      fpsCountRef.current = 0
    }, 1000)

    return () => {
      if (retryRef.current) clearTimeout(retryRef.current)
      if (fpsTimerRef.current) clearInterval(fpsTimerRef.current)
      wsRef.current?.close()
    }
  }, [connect])
}
