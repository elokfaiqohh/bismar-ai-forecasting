import { getJson } from './apiClient'
export const getModelEvaluation = (signal?: AbortSignal) => getJson<any>('/api/evaluation/model', signal)
export const getExperimentSummary = (signal?: AbortSignal) => getJson<any>('/api/evaluation/experiments/summary', signal)
export const getExperiments = (params: Record<string,string>, signal?: AbortSignal) => {
  const qs = new URLSearchParams(params).toString()
  return getJson<any>(`/api/evaluation/experiments${qs ? `?${qs}` : ''}`, signal)
}
