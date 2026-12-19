import { getJson, postJson } from './apiClient'
import type {
  DatasetActivationResponse,
  DatasetHistoryResponse,
  DatasetListResponse,
  DatasetPreviewResponse,
  DatasetSummaryResponse,
  DatasetUploadRequest,
  DatasetVersionItem,
  DemoDatasetListResponse,
} from '../types/api'

export function listDatasets(signal?: AbortSignal): Promise<DatasetListResponse> {
  return getJson<DatasetListResponse>('/api/datasets', signal)
}

export function listDemoDatasets(signal?: AbortSignal): Promise<DemoDatasetListResponse> {
  return getJson<DemoDatasetListResponse>('/api/datasets/demo', signal)
}

export function activateDemoDataset(
  demoKey: string,
  signal?: AbortSignal,
): Promise<DatasetActivationResponse> {
  return postJson<DatasetActivationResponse, Record<string, never>>(
    `/api/datasets/demo/${encodeURIComponent(demoKey)}/activate`,
    {},
    signal,
  )
}

export function uploadDataset(
  payload: DatasetUploadRequest,
  signal?: AbortSignal,
): Promise<DatasetVersionItem> {
  return postJson<DatasetVersionItem, DatasetUploadRequest>('/api/datasets/upload', payload, signal)
}

export function getDatasetPreview(
  versionId: number,
  signal?: AbortSignal,
): Promise<DatasetPreviewResponse> {
  return getJson<DatasetPreviewResponse>(`/api/datasets/${versionId}/preview`, signal)
}

export function getDatasetSummary(
  versionId: number,
  signal?: AbortSignal,
): Promise<DatasetSummaryResponse> {
  return getJson<DatasetSummaryResponse>(`/api/datasets/${versionId}/summary`, signal)
}

export function activateDataset(
  versionId: number,
  confirm: boolean,
  signal?: AbortSignal,
): Promise<DatasetActivationResponse> {
  return postJson<DatasetActivationResponse, { confirm: boolean }>(
    `/api/datasets/${versionId}/activate`,
    { confirm },
    signal,
  )
}

export function listDatasetHistory(signal?: AbortSignal): Promise<DatasetHistoryResponse> {
  return getJson<DatasetHistoryResponse>('/api/datasets/history', signal)
}
