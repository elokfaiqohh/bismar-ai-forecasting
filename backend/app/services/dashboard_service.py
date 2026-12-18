"""Business Intelligence Dashboard aggregation service."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Literal

import pandas as pd
from sqlalchemy.orm import Session

from app.services.dataset_service import load_active_dataset_frame

METRIC_DISCLAIMER = (
    "Metrik dihitung dari dataset aktif dalam satuan kuantitas unit (bukan revenue/omzet). "
    "transaction_row_count menghitung jumlah baris transaksi CSV tervalidasi, tanpa zero-filling hari tanpa transaksi."
)


def _normalize_text_series(series: pd.Series, fallback: str) -> pd.Series:
    cleaned = series.fillna(fallback).astype(str).str.strip()
    return cleaned.replace("", fallback)


def _apply_filters(
    df: pd.DataFrame,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
) -> pd.DataFrame:
    filtered = df.copy()
    filtered["Tanggal"] = pd.to_datetime(filtered["Tanggal"], errors="coerce").dt.normalize()
    filtered["Kuantitas"] = pd.to_numeric(filtered["Kuantitas"], errors="coerce")
    filtered = filtered.dropna(subset=["Tanggal", "Kuantitas"])
    filtered["Kategori_clean"] = _normalize_text_series(filtered["Kategori"], "Tidak Dikategorikan")
    filtered["Satuan_clean"] = _normalize_text_series(filtered["Satuan"], "-")
    filtered["Produk_clean"] = _normalize_text_series(filtered["Nama_Barang"], "Produk Tanpa Nama")

    if start_date is not None:
        filtered = filtered[filtered["Tanggal"] >= pd.Timestamp(start_date)]
    if end_date is not None:
        filtered = filtered[filtered["Tanggal"] <= pd.Timestamp(end_date)]
    if category is not None and category.strip():
        filtered = filtered[filtered["Kategori_clean"] == category.strip()]
    return filtered


def _primary_label(series: pd.Series, fallback: str) -> str:
    non_empty = [str(v).strip() for v in series if str(v).strip()]
    if not non_empty:
        return fallback
    mode_vals = pd.Series(non_empty).mode()
    return str(mode_vals.iloc[0]) if not mode_vals.empty else non_empty[0]


def get_dashboard_overview(
    db: Session,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    storage_dir: Path | None = None,
) -> dict[str, Any]:
    active, df = load_active_dataset_frame(db, storage_dir=storage_dir)
    if active is None or df is None:
        return {
            "has_active_dataset": False,
            "active_dataset": None,
            "filters": {
                "start_date": start_date.isoformat() if start_date else None,
                "end_date": end_date.isoformat() if end_date else None,
                "category": category,
                "available_categories": [],
            },
            "kpis": None,
            "notes": "Belum ada dataset aktif. Aktifkan versi dataset terlebih dahulu di Dataset Management.",
        }

    available_categories = sorted(
        _normalize_text_series(df["Kategori"], "Tidak Dikategorikan").unique().tolist()
    )
    report = active.validation_report or {}
    filtered = _apply_filters(df, start_date=start_date, end_date=end_date, category=category)

    if filtered.empty:
        kpis = {
            "total_quantity": 0.0,
            "transaction_row_count": 0,
            "unique_products": 0,
            "unique_categories": 0,
            "active_days": 0,
            "date_min": None,
            "date_max": None,
        }
    else:
        kpis = {
            "total_quantity": float(filtered["Kuantitas"].sum()),
            "transaction_row_count": int(len(filtered)),
            "unique_products": int(filtered["Produk_clean"].nunique()),
            "unique_categories": int(filtered["Kategori_clean"].nunique()),
            "active_days": int(filtered["Tanggal"].nunique()),
            "date_min": filtered["Tanggal"].min().date().isoformat(),
            "date_max": filtered["Tanggal"].max().date().isoformat(),
        }

    is_demo = bool(report.get("is_demo")) or report.get("dataset_type") == "demo"
    notes = METRIC_DISCLAIMER
    if is_demo:
        notes = (
            "Mode Preview: menampilkan data sintetis demo (bukan data penjualan aktual PT Indo Bismar). "
            + METRIC_DISCLAIMER
        )
    return {
        "has_active_dataset": True,
        "active_dataset": {
            "id": active.id,
            "version_name": active.version_name,
            "source_filename": active.source_filename,
            "row_count": active.row_count,
            "created_at": active.created_at,
            "date_min": report.get("date_min"),
            "date_max": report.get("date_max"),
            "is_demo": is_demo,
            "dataset_type": "demo" if is_demo else str(report.get("dataset_type", "user")),
        },
        "filters": {
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None,
            "category": category,
            "available_categories": available_categories,
        },
        "kpis": kpis,
        "notes": notes,
    }


def get_sales_trend(
    db: Session,
    granularity: Literal["daily", "monthly"] = "daily",
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    storage_dir: Path | None = None,
) -> dict[str, Any]:
    active, df = load_active_dataset_frame(db, storage_dir=storage_dir)
    if active is None or df is None:
        return {
            "has_active_dataset": False,
            "granularity": granularity,
            "points": [],
            "notes": "Belum ada dataset aktif.",
        }

    filtered = _apply_filters(df, start_date=start_date, end_date=end_date, category=category)
    if filtered.empty:
        return {
            "has_active_dataset": True,
            "granularity": granularity,
            "points": [],
            "notes": METRIC_DISCLAIMER,
        }

    if granularity == "monthly":
        filtered["period"] = filtered["Tanggal"].dt.strftime("%Y-%m")
    else:
        filtered["period"] = filtered["Tanggal"].dt.strftime("%Y-%m-%d")

    grouped = (
        filtered.groupby("period", as_index=False)
        .agg(
            total_quantity=("Kuantitas", "sum"),
            transaction_row_count=("Kuantitas", "count"),
        )
        .sort_values("period")
    )

    points = [
        {
            "period": str(row["period"]),
            "total_quantity": float(row["total_quantity"]),
            "transaction_row_count": int(row["transaction_row_count"]),
        }
        for _, row in grouped.iterrows()
    ]

    return {
        "has_active_dataset": True,
        "granularity": granularity,
        "points": points,
        "notes": METRIC_DISCLAIMER,
    }


def get_top_products(
    db: Session,
    limit: int = 10,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    storage_dir: Path | None = None,
) -> dict[str, Any]:
    active, df = load_active_dataset_frame(db, storage_dir=storage_dir)
    if active is None or df is None:
        return {
            "has_active_dataset": False,
            "limit": limit,
            "items": [],
        }

    filtered = _apply_filters(df, start_date=start_date, end_date=end_date, category=category)
    if filtered.empty:
        return {
            "has_active_dataset": True,
            "limit": limit,
            "items": [],
        }

    grouped = (
        filtered.groupby("Produk_clean", as_index=False)
        .agg(
            total_quantity=("Kuantitas", "sum"),
            transaction_row_count=("Kuantitas", "count"),
            category=("Kategori_clean", lambda s: _primary_label(s, "Tidak Dikategorikan")),
            unit=("Satuan_clean", lambda s: _primary_label(s, "-")),
        )
        .sort_values(["total_quantity", "Produk_clean"], ascending=[False, True])
        .head(limit)
    )

    items = [
        {
            "rank": idx + 1,
            "product_name": str(row["Produk_clean"]),
            "category": str(row["category"]),
            "unit": str(row["unit"]),
            "total_quantity": float(row["total_quantity"]),
            "transaction_row_count": int(row["transaction_row_count"]),
        }
        for idx, (_, row) in enumerate(grouped.iterrows())
    ]

    return {
        "has_active_dataset": True,
        "limit": limit,
        "items": items,
    }


def get_category_distribution(
    db: Session,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    storage_dir: Path | None = None,
) -> dict[str, Any]:
    active, df = load_active_dataset_frame(db, storage_dir=storage_dir)
    if active is None or df is None:
        return {
            "has_active_dataset": False,
            "total_quantity": 0.0,
            "items": [],
        }

    filtered = _apply_filters(df, start_date=start_date, end_date=end_date, category=category)
    if filtered.empty:
        return {
            "has_active_dataset": True,
            "total_quantity": 0.0,
            "items": [],
        }

    total_quantity = float(filtered["Kuantitas"].sum())
    grouped = (
        filtered.groupby("Kategori_clean", as_index=False)
        .agg(
            total_quantity=("Kuantitas", "sum"),
            transaction_row_count=("Kuantitas", "count"),
        )
        .sort_values(["total_quantity", "Kategori_clean"], ascending=[False, True])
    )

    items = [
        {
            "category": str(row["Kategori_clean"]),
            "total_quantity": float(row["total_quantity"]),
            "percentage": float((row["total_quantity"] / total_quantity) * 100.0) if total_quantity > 0 else 0.0,
            "transaction_row_count": int(row["transaction_row_count"]),
        }
        for _, row in grouped.iterrows()
    ]

    return {
        "has_active_dataset": True,
        "total_quantity": total_quantity,
        "items": items,
    }
