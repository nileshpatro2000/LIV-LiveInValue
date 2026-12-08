import { useEffect, useRef } from 'react'
import { useLocation } from 'react-router-dom'
import { recordPageView } from './endpoints'

export function usePageViewTracking(propertyId?: string, enabled = true): void {
  const location = useLocation()
  const lastRecordedKey = useRef<string | null>(null)

  useEffect(() => {
    if (!enabled) return

    const eventKey = `${location.key}:${propertyId ?? 'portal'}`
    if (lastRecordedKey.current === eventKey) return
    lastRecordedKey.current = eventKey

    void recordPageView(propertyId).catch((error: unknown) => {
      const detail = error instanceof Error ? error.message : 'Unknown request error'
      console.error(`Page view tracking failed: ${detail}`)
    })
  }, [enabled, location.key, propertyId])
}
