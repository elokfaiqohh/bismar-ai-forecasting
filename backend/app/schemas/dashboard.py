from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class ActiveDatasetInfo(BaseModel):
    id: int
    version_name: str
    source_filename: str
    row_count: int
    created_at: datetime
    date_min: str | None = None
    date_max: str | None = None
    is_demo: bool = False
    dataset_type: str = "user"


class DashboardFiltersInfo(BaseModel):
    start_date: str | None = None
    end_date: str | None = None
    category: str | None = None
    available_categories: list[str] = []


class DashboardKpis(BaseModel):
    total_quantity: float
    transaction_row_count: int
    unique_products: int
    unique_categories: int
    active_days: int
    date_min: str | None = None
    date_max: str | None = None


class DashboardOverviewResponse(BaseModel):
    has_active_dataset: bool
    active_dataset: ActiveDatasetInfo | None = None
    filters: DashboardFiltersInfo
    kpis: DashboardKpis | None = None
    notes: str


class SalesTrendPoint(BaseModel):
    period: str
    total_quantity: float
    transaction_row_count: int


class DashboardSalesTrendResponse(BaseModel):
    has_active_dataset: bool
    granularity: Literal["daily", "monthly"]
    points: list[SalesTrendPoint]
    notes: str


class TopProductItem(BaseModel):
    rank: int
    product_name: str
    category: str
    unit: str
    total_quantity: float
    transaction_row_count: int


class DashboardTopProductsResponse(BaseModel):
    has_active_dataset: bool
    limit: int
    items: list[TopProductItem]


class CategoryDistributionItem(BaseModel):
    category: str
    total_quantity: float
    percentage: float
    transaction_row_count: int


class DashboardCategoryDistributionResponse(BaseModel):
    has_active_dataset: bool
    total_quantity: float
    items: list[CategoryDistributionItem]
