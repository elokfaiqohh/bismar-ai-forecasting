import { getJson, postJson } from './apiClient'
import type { ForecastHistoryResponse, ForecastResponse, ModelStatusResponse } from '../types/api'

export function getModelStatus(signal?: AbortSignal): Promise<ModelStatusResponse> {
  return getJson<ModelStatusResponse>('/api/model/status', signal)
}

export function generateForecast(horizon: number, signal?: AbortSignal): Promise<ForecastResponse> {
  return postJson<ForecastResponse, { horizon: number }>('/api/model/forecast', { horizon }, signal)
}

export function getForecastHistory(signal?: AbortSignal): Promise<ForecastHistoryResponse> {
  return getJson<ForecastHistoryResponse>('/api/model/forecast/history?limit=10', signal)
}

export function getLatestForecast(signal?: AbortSignal): Promise<ForecastResponse> {
  return getJson<ForecastResponse>('/api/model/forecast/history/latest', signal)
}

export function getForecastById(id: number, signal?: AbortSignal): Promise<ForecastResponse> {
  return getJson<ForecastResponse>(`/api/model/forecast/history/${id}`, signal)
}
