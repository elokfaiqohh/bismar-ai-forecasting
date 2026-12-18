import { useCallback, useEffect, useState } from 'react'
import { ApiError } from '../services/apiClient'
import { getHealth } from '../services/healthService'
import type { ApiState, HealthResponse } from '../types/api'

function formatHealthError(reason: unknown): string {
  if (reason instanceof ApiError) return reason.message
  if (reason instanceof Error && reason.message.trim()) return reason.message
  return 'Terjadi kesalahan saat menghubungi backend.'
}

export function useHealth() {
  const [state, setState] = useState<ApiState>('loading')
  const [data, setData] = useState<HealthResponse>()
  const [error, setError] = useState<string>()
  const [refreshKey, setRefreshKey] = useState(0)
  const refresh = useCallback(() => setRefreshKey((value) => value + 1), [])

  useEffect(() => {
    const controller = new AbortController()
    setState('loading')
    setError(undefined)
    getHealth(controller.signal).then((result) => {
      setData(result)
      setState('connected')
    }).catch((reason: unknown) => {
      if (reason instanceof DOMException && reason.name === 'AbortError') return
      setError(formatHealthError(reason))
      setState('unavailable')
    })
    return () => controller.abort()
  }, [refreshKey])

  return { state, data, error, refresh }
}
