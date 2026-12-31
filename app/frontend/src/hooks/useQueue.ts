import { useCallback, useEffect, useRef, useState } from 'react'

import { r18Api } from '@/api/r18'
import type { DownloadQueueItem } from '@/types/types'

const ACTIVE_POLL_MS = 5_000
const IDLE_POLL_MS = 30_000

function hasActiveItems(items: DownloadQueueItem[]): boolean {
  return items.some((i) => i.status === 'pending' || i.status === 'processing')
}

export function useQueue(): {
  items: DownloadQueueItem[]
  pendingCount: number
  clearDone: (includeFailed?: boolean) => Promise<void>
  clearFailed: () => Promise<void>
  refresh: () => void
} {
  const [items, setItems] = useState<DownloadQueueItem[]>([])
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const activeRef = useRef(false)
  const inFlightRef = useRef(false)
  const itemsRef = useRef(items)

  const fetch = useCallback(async () => {
    if (!activeRef.current || inFlightRef.current) return
    if (timerRef.current) clearTimeout(timerRef.current)
    inFlightRef.current = true
    try {
      const next = await r18Api.getQueue()
      if (activeRef.current) {
        itemsRef.current = next
        setItems(next)
      }
    } catch {
      // Keep the last known queue during transient request failures.
    } finally {
      inFlightRef.current = false
      if (activeRef.current) {
        // A completed request starts the next interval, so slow responses never overlap.
        const delay = document.hidden ? IDLE_POLL_MS : hasActiveItems(itemsRef.current) ? ACTIVE_POLL_MS : IDLE_POLL_MS
        timerRef.current = setTimeout(() => { void fetch() }, delay)
      }
    }
  }, [])

  useEffect(() => {
    activeRef.current = true
    void fetch()
    const onVisibilityChange = () => {
      if (!document.hidden) void fetch()
    }
    document.addEventListener('visibilitychange', onVisibilityChange)
    return () => {
      activeRef.current = false
      if (timerRef.current) clearTimeout(timerRef.current)
      document.removeEventListener('visibilitychange', onVisibilityChange)
    }
  }, [fetch])

  const clearDone = useCallback(async (includeFailed = false) => {
    await r18Api.clearDoneQueue(includeFailed)
    fetch()
  }, [fetch])

  const clearFailed = useCallback(async () => {
    await r18Api.clearFailedQueue()
    fetch()
  }, [fetch])

  const pendingCount = items.filter((i) => i.status === 'pending' || i.status === 'processing').length

  return { items, pendingCount, clearDone, clearFailed, refresh: fetch }
}
