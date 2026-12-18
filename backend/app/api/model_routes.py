from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database.session import SessionLocal, get_db
from app.schemas.model import (
    ForecastHistoryResponse,
    ForecastRequest,
    ForecastResponse,
    ModelStatusResponse,
    PredictionRequest,
    PredictionResponse,
)
from app.services.forecasting import (
    ForecastServiceError,
    generate_forecast_from_active_dataset,
    get_forecast_run,
    get_latest_forecast_run,
    list_forecast_history,
)
from app.services.model_loader import ModelLoadError


router = APIRouter(prefix="/api/model", tags=["model"])


def _require_db():
    if SessionLocal is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database PostgreSQL belum dikonfigurasi.",
        )
    yield from get_db()


@router.get("/status", response_model=ModelStatusResponse)
def model_status(request: Request) -> dict:
    return request.app.state.model_loader.status()


@router.post("/predict", response_model=PredictionResponse)
def predict(payload: PredictionRequest, request: Request) -> dict:
    loader = request.app.state.model_loader
    if not loader.ready:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Model belum siap untuk inference.")
    try:
        prediction = loader.predict(payload.features)
    except ModelLoadError as exc:
        code = str(exc)
        if code.startswith("missing_features:") or code.startswith("unexpected_features:") or code.startswith("non_numeric_feature:") or code.startswith("non_finite_feature:"):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Fitur harus berisi tepat 20 nilai numerik finite sesuai feature_columns.json.") from exc
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Inference model gagal.") from exc
    model_status = loader.status()
    return {
        "model": model_status["model_name"],
        "target": model_status["target"],
        "prediction": prediction,
        "unit": "quantity",
    }


@router.post("/forecast", response_model=ForecastResponse)
def forecast(payload: ForecastRequest, request: Request, db: Session = Depends(_require_db)) -> dict:
    loader = request.app.state.model_loader
    try:
        return generate_forecast_from_active_dataset(
            db=db,
            model_loader=loader,
            horizon=payload.horizon,
        )
    except ForecastServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/forecast/history", response_model=ForecastHistoryResponse)
def forecast_history(limit: int = 20, db: Session = Depends(_require_db)) -> dict:
    safe_limit = max(1, min(limit, 100))
    return list_forecast_history(db=db, limit=safe_limit)


@router.get("/forecast/history/latest", response_model=ForecastResponse)
def forecast_history_latest(
    dataset_version_id: int | None = None,
    db: Session = Depends(_require_db),
) -> dict:
    result = get_latest_forecast_run(db=db, dataset_version_id=dataset_version_id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Belum ada riwayat forecast yang tersimpan.")
    return result


@router.get("/forecast/history/{run_id}", response_model=ForecastResponse)
def forecast_history_detail(run_id: int, db: Session = Depends(_require_db)) -> dict:
    result = get_forecast_run(db=db, run_id=run_id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Riwayat forecast tidak ditemukan.")
    return result
