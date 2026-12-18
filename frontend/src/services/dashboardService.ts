import { getJson } from './apiClient'
import type {
  DashboardCategoryDistributionResponse,
  DashboardOverviewResponse,
  DashboardSalesTrendResponse,
  DashboardTopProductsResponse,
} from '../types/api'

export interface DashboardQueryParams {
  startDate?: string
  endDate?: string
  category?: string
  granularity?: 'daily' | 'monthly'
  limit?: number
}

function buildQuery(params: DashboardQueryParams, includeGranularity = false, includeLimit = false): string {
  const search = new URLSearchParams()
  if (params.startDate) search.set('start_date', params.startDate)
  if (params.endDate) search.set('end_date', params.endDate)
  if (params.category) search.set('category', params.category)
  if (includeGranularity && params.granularity) search.set('granularity', params.granularity)
  if (includeLimit && params.limit) search.set('limit', String(params.limit))
  const qs = search.toString()
  return qs ? `?${qs}` : ''
}

export function getDashboardOverview(
  params: DashboardQueryParams,
  signal?: AbortSignal,
): Promise<DashboardOverviewResponse> {
  return getJson<DashboardOverviewResponse>(`/api/dashboard/overview${buildQuery(params)}`, signal)
}

export function getDashboardSalesTrend(
  params: DashboardQueryParams,
  signal?: AbortSignal,
): Promise<DashboardSalesTrendResponse> {
  return getJson<DashboardSalesTrendResponse>(
    `/api/dashboard/sales-trend${buildQuery(params, true, false)}`,
    signal,
  )
}

export function getDashboardTopProducts(
  params: DashboardQueryParams,
  signal?: AbortSignal,
): Promise<DashboardTopProductsResponse> {
  return getJson<DashboardTopProductsResponse>(
    `/api/dashboard/top-products${buildQuery(params, false, true)}`,
    signal,
  )
}

export function getDashboardCategoryDistribution(
  params: DashboardQueryParams,
  signal?: AbortSignal,
): Promise<DashboardCategoryDistributionResponse> {
  return getJson<DashboardCategoryDistributionResponse>(
    `/api/dashboard/category-distribution${buildQuery(params)}`,
    signal,
  )
}
