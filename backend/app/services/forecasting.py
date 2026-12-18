"""Recursive forecasting service for BismarAI (Mon-Sat operating cadence)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Literal

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.forecast_run import ForecastRun
from app.services.dataset_service import load_active_dataset_frame
from app.services.feature_engineering import (
    MIN_HISTORY_OBSERVATIONS,
    FeatureEngineeringError,
    build_feature_row,
    prepare_daily_history,
)
from app.services.model_loader import ModelLoader

ObservationCadence = Literal["unresolved", "operating_days_mon_sat", "calendar_daily_zero_filled"]
APPROVED_CADENCE: ObservationCadence = "operating_days_mon_sat"
DAY_NAMES_ID = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]


class ForecastUnavailableError(RuntimeError):
    """Raised when forecasting is requested before observation cadence is approved."""


class ForecastServiceError(ValueError):
    """Raised for user-facing forecast validation/business-rule failures."""

    def __init__(self, message: str, *, code: str, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


@dataclass(frozen=True)
class ForecastStep:
    date: date
    predicted_qty: float
    features: dict[str, float | int]


def generate_future_dates(
    start_date: date,
    horizon: int,
    cadence: ObservationCadence,
) -> list[date]:
    """Generate target forecast dates according to the approved observation cadence."""
    if horizon < 1:
        raise ValueError("horizon must be >= 1")
    if cadence == "unresolved":
        raise ForecastUnavailableError("observation_cadence_unresolved")

    dates: list[date] = []
    current = start_date
    while len(dates) < horizon:
        if cadence == "operating_days_mon_sat" and current.weekday() == 6:
            current += timedelta(days=1)
            continue
        dates.append(current)
        current += timedelta(days=1)
    return dates


def next_operating_day(after_date: date, cadence: ObservationCadence = APPROVED_CADENCE) -> date:
    candidate = after_date + timedelta(days=1)
    while cadence == "operating_days_mon_sat" and candidate.weekday() == 6:
        candidate += timedelta(days=1)
    return candidate


def run_recursive_forecast(
    history_df: pd.DataFrame,
    start_date: date,
    horizon: int,
    predict_fn: Callable[[dict[str, float | int]], float],
    cadence: ObservationCadence = "unresolved",
) -> list[ForecastStep]:
    """Execute recursive multi-step forecasting once an observation cadence is approved."""
    if cadence == "unresolved":
        raise ForecastUnavailableError("observation_cadence_unresolved")

    working_history = prepare_daily_history(history_df)
    target_dates = generate_future_dates(start_date=start_date, horizon=horizon, cadence=cadence)
    steps: list[ForecastStep] = []

    for target_dt in target_dates:
        features = build_feature_row(target_dt, working_history)
        predicted_qty = float(predict_fn(features))
        if not math.isfinite(predicted_qty):
            raise ForecastServiceError(
                "Model menghasilkan prediksi non-finite.",
                code="non_finite_prediction",
                status_code=500,
            )
        if predicted_qty < 0:
            predicted_qty = 0.0
        steps.append(ForecastStep(date=target_dt, predicted_qty=predicted_qty, features=features))
        next_row = pd.DataFrame([{"Tanggal": pd.Timestamp(target_dt), "Target_Qty": predicted_qty}])
        working_history = pd.concat([working_history, next_row], ignore_index=True)

    return steps


def _normalize_active_daily_frame(df: pd.DataFrame) -> pd.DataFrame:
    required = {"Tanggal", "Kuantitas"}
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ForecastServiceError(
            f"Dataset aktif tidak memiliki kolom wajib untuk forecasting: {', '.join(missing)}.",
            code="missing_required_columns",
            status_code=422,
        )
    work = df.copy()
    work["Tanggal"] = pd.to_datetime(work["Tanggal"], errors="coerce").dt.normalize()
    work["Kuantitas"] = pd.to_numeric(work["Kuantitas"], errors="coerce")
    invalid_date = int(work["Tanggal"].isna().sum())
    invalid_qty = int((work["Kuantitas"].isna() | (work["Kuantitas"] < 0) | (~work["Kuantitas"].map(math.isfinite))).sum())
    if invalid_date > 0:
        raise ForecastServiceError(
            f"Dataset aktif memiliki {invalid_date} baris dengan tanggal tidak valid untuk forecasting.",
            code="invalid_dates",
            status_code=422,
        )
    if invalid_qty > 0:
        raise ForecastServiceError(
            f"Dataset aktif memiliki {invalid_qty} baris dengan kuantitas tidak valid (negatif/non-numeric/non-finite).",
            code="invalid_quantities",
            status_code=422,
        )

    daily_df = (
        work.groupby("Tanggal", as_index=False)["Kuantitas"]
        .sum()
        .rename(columns={"Kuantitas": "Target_Qty"})
        .sort_values("Tanggal")
        .reset_index(drop=True)
    )
    if daily_df.empty:
        raise ForecastServiceError(
            "Dataset aktif tidak memiliki observasi harian yang valid.",
            code="empty_history",
            status_code=422,
        )
    if len(daily_df) < MIN_HISTORY_OBSERVATIONS:
        raise ForecastServiceError(
            f"Histori harian tidak cukup untuk forecasting. Dibutuhkan minimal {MIN_HISTORY_OBSERVATIONS} observasi, tersedia {len(daily_df)}.",
            code="insufficient_history",
            status_code=422,
        )
    return daily_df


def generate_forecast_from_active_dataset(
    db: Session,
    model_loader: ModelLoader,
    horizon: int = 7,
    storage_dir: Path | None = None,
) -> dict[str, Any]:
    if not model_loader.ready:
        raise ForecastServiceError(
            "Model forecasting belum siap. Pastikan artefak model tersedia dan berhasil dimuat.",
            code="model_not_ready",
            status_code=503,
        )

    active, df = load_active_dataset_frame(db, storage_dir=storage_dir)
    if active is None or df is None:
        raise ForecastServiceError(
            "Belum ada dataset aktif. Aktifkan dataset terlebih dahulu di Dataset Management.",
            code="no_active_dataset",
            status_code=404,
        )

    report = active.validation_report or {}
    is_demo = bool(report.get("is_demo")) or report.get("dataset_type") == "demo"

    daily_df = _normalize_active_daily_frame(df)
    last_date = pd.Timestamp(daily_df["Tanggal"].max()).date()
    start_date = next_operating_day(last_date, APPROVED_CADENCE)

    try:
        steps = run_recursive_forecast(
            history_df=daily_df,
            start_date=start_date,
            horizon=horizon,
            predict_fn=model_loader.predict,
            cadence=APPROVED_CADENCE,
        )
    except ForecastServiceError:
        raise
    except FeatureEngineeringError as exc:
        raise ForecastServiceError(
            f"Data histori tidak valid untuk feature engineering: {exc}",
            code="feature_engineering_failed",
            status_code=422,
        ) from exc
    except Exception as exc:
        raise ForecastServiceError(
            f"Gagal menghasilkan forecast: {exc}",
            code="forecast_generation_failed",
            status_code=500,
        ) from exc

    historical_tail = daily_df.tail(30).copy()
    historical = [
        {
            "date": pd.Timestamp(row["Tanggal"]).date().isoformat(),
            "actual_quantity": float(row["Target_Qty"]),
        }
        for _, row in historical_tail.iterrows()
    ]

    forecast_points = [
        {
            "date": step.date.isoformat(),
            "day_name": DAY_NAMES_ID[step.date.weekday()],
            "is_operating_day": True,
            "predicted_quantity": float(step.predicted_qty),
            "forecast_step": idx + 1,
        }
        for idx, step in enumerate(steps)
    ]

    values = [p["predicted_quantity"] for p in forecast_points]
    summary = {
        "total_predicted_quantity": float(sum(values)),
        "average_predicted_quantity": float(sum(values) / len(values)) if values else 0.0,
        "minimum_predicted_quantity": float(min(values)) if values else 0.0,
        "maximum_predicted_quantity": float(max(values)) if values else 0.0,
        "horizon_days": horizon,
        "horizon_unit": "operating_days",
    }

    now = datetime.now(timezone.utc)
    model_status = model_loader.status()
    notes = [
        "Cadence forecast: Senin-Sabtu (Minggu dilewati, bukan observasi demand nol).",
        "Forecast bersifat rekursif: prediksi tiap hari operasional ditambahkan ke histori untuk membentuk fitur hari berikutnya.",
        "Model dilatih menggunakan histori penjualan Bismar.",
        "Hasil forecast adalah estimasi, bukan jaminan.",
    ]
    if is_demo:
        notes.extend(
            [
                "Dataset yang digunakan merupakan data sintetis untuk demonstrasi (bukan data penjualan aktual PT Indo Bismar).",
                "Performa model pada dataset sintetis ini belum divalidasi; hasil prediksi bersifat demonstratif.",
            ]
        )
    else:
        notes.append("Performa model pada dataset di luar konteks training aslinya belum tervalidasi.")

    response_payload = {
        "status": "success",
        "forecast_id": None,
        "dataset_id": active.id,
        "dataset_name": active.version_name,
        "dataset_is_demo": is_demo,
        "dataset_type": "demo" if is_demo else "user",
        "forecast_mode": "demo" if is_demo else "production",
        "model_name": str(model_status.get("model_name", "XGBoost + Optuna")),
        "model_type": str(model_status.get("model_type", "XGBRegressor")),
        "cadence": APPROVED_CADENCE,
        "cadence_note": "Forecast hanya hari operasional Senin-Sabtu; Minggu dilewati (bukan nol).",
        "horizon": horizon,
        "horizon_unit": "operating_days",
        "unit": "quantity",
        "historical": historical,
        "forecast": forecast_points,
        "summary": summary,
        "generated_at": now.isoformat(),
        "notes": notes,
    }

    record = ForecastRun(
        dataset_version_id=active.id,
        model_version=str(model_status.get("model_name", "XGBoost + Optuna")),
        horizon_days=horizon,
        status="completed",
        outputs=response_payload,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    response_payload["forecast_id"] = record.id
    response_payload["generated_at"] = now
    return response_payload


def _record_to_forecast_response(record: ForecastRun) -> dict[str, Any]:
    outputs = dict(record.outputs or {})
    # Backward/forward compatible reconstruction.
    response = {
        "status": "success",
        "forecast_id": record.id,
        "dataset_id": outputs.get("dataset_id", record.dataset_version_id),
        "dataset_name": outputs.get("dataset_name", f"Dataset #{record.dataset_version_id}"),
        "dataset_is_demo": bool(outputs.get("dataset_is_demo", False)),
        "dataset_type": outputs.get("dataset_type", "demo" if outputs.get("dataset_is_demo") else "user"),
        "forecast_mode": outputs.get("forecast_mode", "demo" if outputs.get("dataset_is_demo") else "production"),
        "model_name": outputs.get("model_name", record.model_version),
        "model_type": outputs.get("model_type", "XGBRegressor"),
        "cadence": outputs.get("cadence", APPROVED_CADENCE),
        "cadence_note": outputs.get("cadence_note", "Forecast hanya hari operasional Senin-Sabtu; Minggu dilewati (bukan nol)."),
        "horizon": outputs.get("horizon", record.horizon_days),
        "horizon_unit": outputs.get("horizon_unit", "operating_days"),
        "unit": outputs.get("unit", "quantity"),
        "historical": outputs.get("historical", []),
        "forecast": outputs.get("forecast", []),
        "summary": outputs.get("summary") or {
            "total_predicted_quantity": 0.0,
            "average_predicted_quantity": 0.0,
            "minimum_predicted_quantity": 0.0,
            "maximum_predicted_quantity": 0.0,
            "horizon_days": record.horizon_days,
            "horizon_unit": "operating_days",
        },
        "generated_at": outputs.get("generated_at", record.created_at.isoformat() if record.created_at else datetime.now(timezone.utc).isoformat()),
        "notes": outputs.get("notes", []),
    }
    return response


def list_forecast_history(db: Session, limit: int = 20) -> dict[str, Any]:
    records = db.scalars(
        select(ForecastRun).order_by(ForecastRun.created_at.desc(), ForecastRun.id.desc()).limit(limit)
    ).all()
    items = []
    for r in records:
        outputs = r.outputs or {}
        items.append(
            {
                "id": r.id,
                "dataset_version_id": r.dataset_version_id,
                "dataset_name": outputs.get("dataset_name"),
                "model_version": r.model_version,
                "horizon_days": r.horizon_days,
                "status": r.status,
                "cadence": outputs.get("cadence"),
                "forecast_mode": outputs.get("forecast_mode"),
                "created_at": r.created_at,
                "summary": outputs.get("summary"),
            }
        )
    return {"items": items}


def get_forecast_run(db: Session, run_id: int) -> dict[str, Any] | None:
    record = db.get(ForecastRun, run_id)
    if record is None or record.status != "completed":
        return None
    response = _record_to_forecast_response(record)
    # Only return runs that have actual forecast payload.
    if not response.get("forecast"):
        return None
    return response


def get_latest_forecast_run(db: Session, dataset_version_id: int | None = None) -> dict[str, Any] | None:
    stmt = select(ForecastRun).where(ForecastRun.status == "completed")
    if dataset_version_id is not None:
        stmt = stmt.where(ForecastRun.dataset_version_id == dataset_version_id)
    stmt = stmt.order_by(ForecastRun.created_at.desc(), ForecastRun.id.desc())
    for record in db.scalars(stmt).all():
        response = _record_to_forecast_response(record)
        if response.get("forecast"):
            return response
    return None
