"""Feature engineering service matching the BismarAI modeling pipeline."""

from __future__ import annotations

import math
from datetime import date, datetime
from typing import Any, Sequence

import numpy as np
import pandas as pd

FEATURE_COLUMNS: tuple[str, ...] = (
    "HariMinggu",
    "MingguTahun",
    "Bulan",
    "HariTahun",
    "HariMinggu_sin",
    "HariMinggu_cos",
    "MingguTahun_sin",
    "MingguTahun_cos",
    "Bulan_sin",
    "Bulan_cos",
    "HariTahun_sin",
    "HariTahun_cos",
    "Lag1",
    "Lag2",
    "Lag3",
    "Lag7",
    "Rolling3_mean",
    "Rolling3_std",
    "Rolling7_mean",
    "Rolling7_std",
)

LAGS: tuple[int, ...] = (1, 2, 3, 7)
ROLLING_WINDOWS: tuple[int, ...] = (3, 7)
MIN_HISTORY_OBSERVATIONS: int = max(max(LAGS), max(ROLLING_WINDOWS))


class FeatureEngineeringError(ValueError):
    """Raised when input history or dates fail feature-engineering validation."""


def _normalize_timestamp(value: date | datetime | pd.Timestamp | str) -> pd.Timestamp:
    try:
        ts = pd.Timestamp(value)
    except Exception as exc:
        raise FeatureEngineeringError("invalid_date") from exc
    if pd.isna(ts):
        raise FeatureEngineeringError("invalid_date")
    return ts.normalize()


def build_calendar_features(target_date: date | datetime | pd.Timestamp | str) -> dict[str, float | int]:
    """Compute base and cyclical calendar features using notebook conventions."""
    ts = _normalize_timestamp(target_date)
    hari_minggu = int(ts.dayofweek)
    minggu_tahun = int(ts.isocalendar().week)
    bulan = int(ts.month)
    hari_tahun = int(ts.dayofyear)

    return {
        "HariMinggu": hari_minggu,
        "MingguTahun": minggu_tahun,
        "Bulan": bulan,
        "HariTahun": hari_tahun,
        "HariMinggu_sin": float(math.sin(2.0 * math.pi * hari_minggu / 7.0)),
        "HariMinggu_cos": float(math.cos(2.0 * math.pi * hari_minggu / 7.0)),
        "MingguTahun_sin": float(math.sin(2.0 * math.pi * minggu_tahun / 52.0)),
        "MingguTahun_cos": float(math.cos(2.0 * math.pi * minggu_tahun / 52.0)),
        "Bulan_sin": float(math.sin(2.0 * math.pi * bulan / 12.0)),
        "Bulan_cos": float(math.cos(2.0 * math.pi * bulan / 12.0)),
        "HariTahun_sin": float(math.sin(2.0 * math.pi * hari_tahun / 365.0)),
        "HariTahun_cos": float(math.cos(2.0 * math.pi * hari_tahun / 365.0)),
    }


def _validate_numeric_series(values: Sequence[Any]) -> list[float]:
    cleaned: list[float] = []
    for value in values:
        if isinstance(value, bool):
            raise FeatureEngineeringError("non_numeric_target")
        try:
            num = float(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise FeatureEngineeringError("non_numeric_target") from exc
        if not math.isfinite(num):
            raise FeatureEngineeringError("non_finite_target")
        if num < 0:
            raise FeatureEngineeringError("negative_target")
        cleaned.append(num)
    return cleaned


def build_lag_and_rolling_features(history_values: Sequence[Any]) -> dict[str, float]:
    """Compute lag and sample-std rolling features from chronologically ordered past targets."""
    if len(history_values) < MIN_HISTORY_OBSERVATIONS:
        raise FeatureEngineeringError(
            f"insufficient_history: required>={MIN_HISTORY_OBSERVATIONS}, got={len(history_values)}"
        )

    series = _validate_numeric_series(history_values)
    features: dict[str, float] = {}

    for lag in LAGS:
        features[f"Lag{lag}"] = float(series[-lag])

    for window in ROLLING_WINDOWS:
        window_slice = np.asarray(series[-window:], dtype=float)
        features[f"Rolling{window}_mean"] = float(np.mean(window_slice))
        # Pandas .rolling().std() uses sample standard deviation (ddof=1).
        features[f"Rolling{window}_std"] = float(np.std(window_slice, ddof=1))

    return features


def prepare_daily_history(daily_df: pd.DataFrame) -> pd.DataFrame:
    """Validate and sort an aggregated daily series with columns ['Tanggal', 'Target_Qty']."""
    if not isinstance(daily_df, pd.DataFrame):
        raise FeatureEngineeringError("invalid_history_frame")
    if "Tanggal" not in daily_df.columns or "Target_Qty" not in daily_df.columns:
        raise FeatureEngineeringError("missing_required_columns")
    if daily_df.empty:
        raise FeatureEngineeringError("insufficient_history: empty")

    df = daily_df[["Tanggal", "Target_Qty"]].copy()
    df["Tanggal"] = pd.to_datetime(df["Tanggal"], errors="coerce").dt.normalize()
    if df["Tanggal"].isna().any():
        raise FeatureEngineeringError("invalid_date")
    if df["Tanggal"].duplicated().any():
        raise FeatureEngineeringError("duplicate_dates")

    df["Target_Qty"] = _validate_numeric_series(df["Target_Qty"].tolist())
    df = df.sort_values("Tanggal").reset_index(drop=True)
    return df


def build_feature_row(
    target_date: date | datetime | pd.Timestamp | str,
    history_df: pd.DataFrame,
) -> dict[str, float | int]:
    """Build a single 20-feature dictionary ordered identically to feature_columns.json."""
    ts = _normalize_timestamp(target_date)
    prepared = prepare_daily_history(history_df)
    if len(prepared) < MIN_HISTORY_OBSERVATIONS:
        raise FeatureEngineeringError(
            f"insufficient_history: required>={MIN_HISTORY_OBSERVATIONS}, got={len(prepared)}"
        )

    last_history_date = prepared["Tanggal"].iloc[-1]
    if ts <= last_history_date:
        raise FeatureEngineeringError("target_date_not_after_history")

    calendar_features = build_calendar_features(ts)
    lag_rolling_features = build_lag_and_rolling_features(prepared["Target_Qty"].tolist())
    combined = {**calendar_features, **lag_rolling_features}

    return {name: combined[name] for name in FEATURE_COLUMNS}


def build_modeling_frame(daily_df: pd.DataFrame) -> pd.DataFrame:
    """Reproduce the notebook df_model (260 rows on clean_data_bismar_penjualan.xlsx)."""
    prepared = prepare_daily_history(daily_df)
    df_fe = prepared.copy()

    calendar_rows = [build_calendar_features(ts) for ts in df_fe["Tanggal"]]
    calendar_df = pd.DataFrame(calendar_rows)
    for col in calendar_df.columns:
        df_fe[col] = calendar_df[col].to_numpy()

    for lag in LAGS:
        df_fe[f"Lag{lag}"] = df_fe["Target_Qty"].shift(lag)

    for window in ROLLING_WINDOWS:
        df_fe[f"Rolling{window}_mean"] = df_fe["Lag1"].rolling(window=window, min_periods=window).mean()
        df_fe[f"Rolling{window}_std"] = df_fe["Lag1"].rolling(window=window, min_periods=window).std()

    required_cols = list(FEATURE_COLUMNS) + ["Target_Qty"]
    df_model = df_fe.dropna(subset=required_cols).sort_values("Tanggal").reset_index(drop=True)
    return df_model[["Tanggal", "Target_Qty", *FEATURE_COLUMNS]]


def analyze_observation_cadence(daily_df: pd.DataFrame) -> dict[str, Any]:
    """Summarize observation gaps, missing calendar dates, and zero-fill impact."""
    prepared = prepare_daily_history(daily_df)
    start_date = prepared["Tanggal"].min()
    end_date = prepared["Tanggal"].max()
    full_calendar = pd.date_range(start_date, end_date, freq="D")
    present_dates = set(prepared["Tanggal"])
    missing_dates = [d for d in full_calendar if d not in present_dates]

    gaps = prepared["Tanggal"].diff().dt.days.dropna().astype(int)
    gap_distribution = {int(k): int(v) for k, v in gaps.value_counts().sort_index().items()}

    missing_by_dow = (
        {int(k): int(v) for k, v in pd.Series(missing_dates).dt.dayofweek.value_counts().sort_index().items()}
        if missing_dates
        else {}
    )
    present_by_dow = {
        int(k): int(v) for k, v in prepared["Tanggal"].dt.dayofweek.value_counts().sort_index().items()
    }

    zero_filled = (
        pd.DataFrame({"Tanggal": full_calendar})
        .merge(prepared, on="Tanggal", how="left")
        .fillna({"Target_Qty": 0.0})
    )

    return {
        "date_start": start_date.date().isoformat(),
        "date_end": end_date.date().isoformat(),
        "total_calendar_days": int(len(full_calendar)),
        "transaction_days": int(len(prepared)),
        "missing_calendar_days": int(len(missing_dates)),
        "gap_distribution": gap_distribution,
        "missing_by_dayofweek": missing_by_dow,
        "present_by_dayofweek": present_by_dow,
        "stats_transaction_days_only": {
            "mean": float(prepared["Target_Qty"].mean()),
            "median": float(prepared["Target_Qty"].median()),
            "std": float(prepared["Target_Qty"].std(ddof=1)),
        },
        "stats_calendar_zero_filled": {
            "mean": float(zero_filled["Target_Qty"].mean()),
            "median": float(zero_filled["Target_Qty"].median()),
            "std": float(zero_filled["Target_Qty"].std(ddof=1)),
        },
    }
