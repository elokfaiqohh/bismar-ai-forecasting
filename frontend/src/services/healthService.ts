import { getJson } from './apiClient'
import type { HealthResponse } from '../types/api'

export const getHealth = (signal?: AbortSignal) => getJson<HealthResponse>('/api/health', signal)
