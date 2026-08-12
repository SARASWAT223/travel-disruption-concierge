import { useCallback, useEffect, useRef, useState } from 'react'
import type { WsEvent } from '../types'
import { wsUrl } from '../api'

export function useMemberSocket(memberId: string | null) {
  const [events, setEvents] = useState<WsEvent[]>([])
  const [connected, setConnected] = useState(false)
  const [lastEvent, setLastEvent] = useState<WsEvent | null>(null)
  const wsRef = useRef<WebSocket | null>(null)

  const clearEvents = useCallback(() => {
    setEvents([])
    setLastEvent(null)
  }, [])

  useEffect(() => {
    if (!memberId) return
    let closed = false
    let retry: number | undefined

    const connect = () => {
      const ws = new WebSocket(wsUrl(memberId))
      wsRef.current = ws
      ws.onopen = () => {
        if (!closed) setConnected(true)
      }
      ws.onclose = () => {
        setConnected(false)
        if (!closed) retry = window.setTimeout(connect, 1500)
      }
      ws.onmessage = (msg) => {
        try {
          const event = JSON.parse(msg.data) as WsEvent
          setLastEvent(event)
          setEvents((prev) => [...prev, event].slice(-100))
        } catch {
          /* ignore */
        }
      }
    }

    connect()
    return () => {
      closed = true
      if (retry) window.clearTimeout(retry)
      wsRef.current?.close()
    }
  }, [memberId])

  return { events, lastEvent, connected, clearEvents }
}
