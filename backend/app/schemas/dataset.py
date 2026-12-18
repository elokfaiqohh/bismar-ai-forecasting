from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class DatasetUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: str = Field(min_length=1, max_length=255)
    csv_content: str = Field(min_length=1)
    version_name: str | None = Field(default=None, max_length=120)
    mode: Literal["replace", "append"] = "replace"


class DatasetActivateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: bool = False


class DatasetVersionItem(BaseModel):
    id: int
    version_name: str
    source_filename: str
    row_count: int
    is_active: bool
    created_at: datetime
    validation_report: dict[str, Any]


class DatasetListResponse(BaseModel):
    active_dataset_id: int | None
    total_versions: int
    versions: list[DatasetVersionItem]


class DatasetPreviewResponse(BaseModel):
    version_id: int
    version_name: str
    columns: list[str]
    rows: list[dict[str, Any]]
    total_rows: int
    preview_count: int


class DatasetSummaryResponse(BaseModel):
    version_id: int
    version_name: str
    source_filename: str
    is_active: bool
    row_count: int
    created_at: datetime
    validation_report: dict[str, Any]


class DatasetActivationResponse(BaseModel):
    activated_version: DatasetVersionItem
    previous_active_id: int | None


class DatasetHistoryEntry(BaseModel):
    version_id: int
    version_name: str
    action: str
    timestamp: str
    note: str


class DatasetHistoryResponse(BaseModel):
    entries: list[DatasetHistoryEntry]
