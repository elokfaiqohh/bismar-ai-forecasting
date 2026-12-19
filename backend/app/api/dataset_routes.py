from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.database.session import SessionLocal, get_db
from app.schemas.dataset import (
    DatasetActivateRequest,
    DatasetActivationResponse,
    DatasetHistoryResponse,
    DatasetListResponse,
    DatasetPreviewResponse,
    DatasetSummaryResponse,
    DatasetUploadRequest,
    DatasetVersionItem,
)
from app.services.dataset_service import (
    DEMO_DATASETS,
    DatasetValidationError,
    activate_dataset_version,
    create_dataset_version,
    ensure_demo_dataset_active,
    get_dataset_preview,
    get_dataset_summary,
    list_bundled_demo_datasets,
    list_dataset_history,
    list_dataset_versions,
    resolve_bundled_demo_path,
)

router = APIRouter(prefix="/api/datasets", tags=["datasets"])


def _require_db():
    if SessionLocal is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database PostgreSQL belum dikonfigurasi.",
        )
    yield from get_db()


@router.get("", response_model=DatasetListResponse)
def get_datasets(db: Session = Depends(_require_db)) -> dict:
    return list_dataset_versions(db)


@router.get("/demo")
def get_demo_datasets() -> dict:
    """List bundled demo datasets (downloadable, no DB required)."""
    return list_bundled_demo_datasets()


@router.get("/demo/{demo_key}/download")
def download_demo_dataset(demo_key: str):
    resolved = resolve_bundled_demo_path(demo_key)
    if resolved is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demo dataset tidak ditemukan.")
    path, spec = resolved
    return FileResponse(path, media_type="text/csv", filename=spec["filename"])


@router.post("/demo/{demo_key}/activate", response_model=DatasetActivationResponse)
def activate_demo_dataset(demo_key: str, db: Session = Depends(_require_db)) -> dict:
    try:
        return ensure_demo_dataset_active(db=db, key=demo_key)
    except DatasetValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/history", response_model=DatasetHistoryResponse)
def get_datasets_history(db: Session = Depends(_require_db)) -> dict:
    return list_dataset_history(db)


@router.post("/upload", response_model=DatasetVersionItem, status_code=status.HTTP_201_CREATED)
def upload_dataset(payload: DatasetUploadRequest, db: Session = Depends(_require_db)) -> dict:
    try:
        return create_dataset_version(
            db=db,
            filename=payload.filename,
            csv_content=payload.csv_content,
            version_name=payload.version_name,
            mode=payload.mode,
        )
    except DatasetValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.get("/{version_id}/preview", response_model=DatasetPreviewResponse)
def preview_dataset(version_id: int, db: Session = Depends(_require_db)) -> dict:
    preview = get_dataset_preview(db, version_id)
    if preview is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Versi dataset tidak ditemukan.")
    return preview


@router.get("/{version_id}/summary", response_model=DatasetSummaryResponse)
def summary_dataset(version_id: int, db: Session = Depends(_require_db)) -> dict:
    summary = get_dataset_summary(db, version_id)
    if summary is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Versi dataset tidak ditemukan.")
    return summary


@router.post("/{version_id}/activate", response_model=DatasetActivationResponse)
def activate_dataset(
    version_id: int,
    payload: DatasetActivateRequest,
    db: Session = Depends(_require_db),
) -> dict:
    if not payload.confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Aktivasi dataset memerlukan konfirmasi eksplisit (confirm=true).",
        )
    result = activate_dataset_version(db, version_id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Versi dataset tidak ditemukan.")
    return result
