from fastapi import APIRouter, Depends, HTTPException, status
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
    DatasetValidationError,
    activate_dataset_version,
    create_dataset_version,
    get_dataset_preview,
    get_dataset_summary,
    list_dataset_history,
    list_dataset_versions,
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
