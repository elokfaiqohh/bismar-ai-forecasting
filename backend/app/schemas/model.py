from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ModelStatusResponse(BaseModel):
    loading_status: str
    model_name: str
    model_type: str
    target: str
    feature_count: int
    artifacts_available: bool
    ready: bool
    error: str | None = None
    forecast_ready: bool = False
    forecast_cadence: str | None = None
    forecast_horizon_unit: str | None = None


class PredictionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    features: dict[str, Any]


class PredictionResponse(BaseModel):
    model: str
    target: str
    prediction: float
    unit: str = "quantity"


class ForecastRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    horizon: int = Field(default=7, ge=1, le=90)


class ForecastPoint(BaseModel):
    date: str
    day_name: str
    is_operating_day: bool = True
    predicted_quantity: float
    forecast_step: int


class HistoricalPoint(BaseModel):
    date: str
    actual_quantity: float


class ForecastSummary(BaseModel):
    total_predicted_quantity: float
    average_predicted_quantity: float
    minimum_predicted_quantity: float
    maximum_predicted_quantity: float
    horizon_days: int
    horizon_unit: Literal["operating_days"] = "operating_days"


class ForecastResponse(BaseModel):
    status: Literal["success"] = "success"
    forecast_id: int | None = None
    dataset_id: int
    dataset_name: str
    dataset_is_demo: bool = False
    dataset_type: Literal["demo", "user"] = "user"
    forecast_mode: Literal["demo", "production"] = "production"
    model_name: str
    model_type: str
    cadence: Literal["operating_days_mon_sat"] = "operating_days_mon_sat"
    cadence_note: str
    horizon: int
    horizon_unit: Literal["operating_days"] = "operating_days"
    unit: str = "quantity"
    historical: list[HistoricalPoint]
    forecast: list[ForecastPoint]
    summary: ForecastSummary
    generated_at: datetime
    notes: list[str] = []


class ForecastHistoryItem(BaseModel):
    id: int
    dataset_version_id: int
    dataset_name: str | None = None
    model_version: str
    horizon_days: int
    status: str
    cadence: str | None = None
    forecast_mode: str | None = None
    created_at: datetime
    summary: dict[str, Any] | None = None


class ForecastHistoryResponse(BaseModel):
    items: list[ForecastHistoryItem]
