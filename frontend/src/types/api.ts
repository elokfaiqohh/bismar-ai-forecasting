export interface HealthResponse {
  status: string
  service: string
  dependencies?: {
    database?: 'connected' | 'unavailable' | 'not_configured' | string
    model_artifacts?: 'available' | 'not_available' | string
    model?: string
  }
}

export type ApiState = 'loading' | 'connected' | 'unavailable'

export interface ModelingReadiness {
  daily_observations: number
  modeling_rows_after_warmup: number
  ready_for_feature_pipeline: boolean
  note?: string
}

export interface DatasetValidationReport {
  status?: string
  mode?: 'replace' | 'append' | string
  columns?: string[]
  missing_expected_columns?: string[]
  raw_row_count?: number
  valid_row_count?: number
  rejected_row_count?: number
  skipped_duplicate_count?: number
  date_min?: string
  date_max?: string
  total_quantity?: number
  unique_dates?: number
  unique_products?: number
  unique_categories?: number
  transaction_types?: Record<string, number>
  modeling_readiness?: ModelingReadiness
  dataset_type?: 'demo' | 'user' | string
  is_demo?: boolean
  source_label?: string
}

export interface DatasetVersionItem {
  id: number
  version_name: string
  source_filename: string
  row_count: number
  is_active: boolean
  created_at: string
  validation_report: DatasetValidationReport
}

export interface DatasetListResponse {
  active_dataset_id: number | null
  total_versions: number
  versions: DatasetVersionItem[]
}

export interface DatasetPreviewResponse {
  version_id: number
  version_name: string
  columns: string[]
  rows: Record<string, unknown>[]
  total_rows: number
  preview_count: number
}

export interface DatasetSummaryResponse {
  version_id: number
  version_name: string
  source_filename: string
  is_active: boolean
  row_count: number
  created_at: string
  validation_report: DatasetValidationReport
}

export interface DatasetActivationResponse {
  activated_version: DatasetVersionItem
  previous_active_id: number | null
}

export interface DatasetHistoryEntry {
  version_id: number
  version_name: string
  action: string
  timestamp: string
  note: string
}

export interface DatasetHistoryResponse {
  entries: DatasetHistoryEntry[]
}

export interface DemoDatasetItem {
  key: string
  filename: string
  version_name: string
  description: string
  available: boolean
  row_count: number
  date_min: string | null
  date_max: string | null
  download_url: string
}

export interface DemoDatasetListResponse {
  demos: DemoDatasetItem[]
}

export interface DatasetUploadRequest {
  filename: string
  csv_content: string
  version_name?: string
  mode: 'replace' | 'append'
}

export interface ActiveDatasetInfo {
  id: number
  version_name: string
  source_filename: string
  row_count: number
  created_at: string
  date_min?: string | null
  date_max?: string | null
  is_demo?: boolean
  dataset_type?: string
}

export interface DashboardFiltersInfo {
  start_date?: string | null
  end_date?: string | null
  category?: string | null
  available_categories: string[]
}

export interface DashboardKpis {
  total_quantity: number
  transaction_row_count: number
  unique_products: number
  unique_categories: number
  active_days: number
  date_min?: string | null
  date_max?: string | null
}

export interface DashboardOverviewResponse {
  has_active_dataset: boolean
  active_dataset: ActiveDatasetInfo | null
  filters: DashboardFiltersInfo
  kpis: DashboardKpis | null
  notes: string
}

export interface SalesTrendPoint {
  period: string
  total_quantity: number
  transaction_row_count: number
}

export interface DashboardSalesTrendResponse {
  has_active_dataset: boolean
  granularity: 'daily' | 'monthly'
  points: SalesTrendPoint[]
  notes: string
}

export interface TopProductItem {
  rank: number
  product_name: string
  category: string
  unit: string
  total_quantity: number
  transaction_row_count: number
}

export interface DashboardTopProductsResponse {
  has_active_dataset: boolean
  limit: number
  items: TopProductItem[]
}

export interface CategoryDistributionItem {
  category: string
  total_quantity: number
  percentage: number
  transaction_row_count: number
}

export interface DashboardCategoryDistributionResponse {
  has_active_dataset: boolean
  total_quantity: number
  items: CategoryDistributionItem[]
}

export interface ModelStatusResponse {
  loading_status: string
  model_name: string
  model_type: string
  target: string
  feature_count: number
  artifacts_available: boolean
  ready: boolean
  error: string | null
  forecast_ready?: boolean
  forecast_cadence?: string | null
  forecast_horizon_unit?: string | null
}

export interface ForecastPoint {
  date: string
  day_name: string
  is_operating_day: boolean
  predicted_quantity: number
  forecast_step: number
}

export interface HistoricalPoint {
  date: string
  actual_quantity: number
}

export interface ForecastSummary {
  total_predicted_quantity: number
  average_predicted_quantity: number
  minimum_predicted_quantity: number
  maximum_predicted_quantity: number
  horizon_days: number
  horizon_unit: string
}

export interface ForecastResponse {
  status: 'success'
  forecast_id: number | null
  dataset_id: number
  dataset_name: string
  dataset_is_demo: boolean
  dataset_type?: 'demo' | 'user' | string
  forecast_mode?: 'demo' | 'production' | string
  model_name: string
  model_type: string
  cadence: string
  cadence_note: string
  horizon: number
  horizon_unit: string
  unit: string
  historical: HistoricalPoint[]
  forecast: ForecastPoint[]
  summary: ForecastSummary
  generated_at: string
  notes: string[]
}

export interface ForecastHistoryItem {
  id: number
  dataset_version_id: number
  dataset_name?: string | null
  model_version: string
  horizon_days: number
  status: string
  cadence?: string | null
  forecast_mode?: string | null
  created_at: string
  summary?: Record<string, unknown> | null
}

export interface ForecastHistoryResponse {
  items: ForecastHistoryItem[]
}
