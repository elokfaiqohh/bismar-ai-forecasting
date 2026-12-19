"""Dataset ingestion, validation, versioning, and activation service."""

from __future__ import annotations

import io
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.dataset_version import DatasetVersion
from app.services.feature_engineering import MIN_HISTORY_OBSERVATIONS
from app.services.storage import DatasetStorageError, get_dataset_storage

logger = logging.getLogger(__name__)

CORE_REQUIRED_COLUMNS: tuple[str, ...] = (
    "Tanggal",
    "Nama_Barang",
    "Tipe_Transaksi",
    "Kuantitas",
    "Satuan",
    "Kategori",
)

EXPECTED_SOURCE_COLUMNS: tuple[str, ...] = (
    "Tanggal",
    "Nama_Barang",
    "Tipe_Transaksi",
    "Kuantitas",
    "Satuan",
    "DayOfWeek",
    "NamaHari",
    "DayType",
    "TxOrder",
    "TotalPerDay",
    "WaktuRatio",
    "Waktu",
    "Kategori",
)

MAX_PREVIEW_ROWS = 20
DEFAULT_STORAGE_DIR = Path(__file__).resolve().parents[2] / "storage" / "datasets"
# Backend package root (BismarAI/backend) — stable across Render/local CWDs.
BACKEND_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEMO_DATASET_FILENAME = "bismarai_demo_dataset.csv"
DEMO_DATASET_VERSION_NAME = "BismarAI Demo Dataset"
DEMO_DATASET_SOURCE_LABEL = "Bundled synthetic demo (Preview Mode) — bukan data aktual PT Indo Bismar"

DEMO_DATASETS: list[dict[str, str]] = [
    {
        "key": "demo_a",
        "filename": "bismarai_demo_dataset_a.csv",
        "version_name": "Demo Dataset A (Stabil)",
        "source_label": "Demo A (sintetis, pola stabil) — bukan data aktual PT Indo Bismar",
    },
    {
        "key": "demo_b",
        "filename": "bismarai_demo_dataset_b.csv",
        "version_name": "Demo Dataset B (Tren Naik)",
        "source_label": "Demo B (sintetis, tren naik & akhir pekan lebih tinggi) — bukan data aktual PT Indo Bismar",
    },
]


def _resolve_demo_dataset_path(demo_csv_path: Path | None = None, filename: str = DEMO_DATASET_FILENAME) -> Path:
    """Resolve demo CSV from an explicit path or known deployment-safe locations."""
    if demo_csv_path is not None:
        return demo_csv_path

    candidates = [
        BACKEND_ROOT / "data" / filename,  # preferred: bundled with backend (deployed)
        PROJECT_ROOT / filename,  # legacy/local root fallback
        Path.cwd() / filename,  # last-resort CWD fallback
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    # Return preferred path for a clear log message when missing.
    return candidates[0]


class DatasetValidationError(ValueError):
    """Raised when an uploaded dataset fails structural or content validation."""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _is_demo_report(report: dict[str, Any] | None) -> bool:
    report = report or {}
    return report.get("dataset_type") == "demo" or report.get("is_demo") is True


def _serialize_version(record: DatasetVersion) -> dict[str, Any]:
    report = record.validation_report or {}
    return {
        "id": record.id,
        "version_name": record.version_name,
        "source_filename": record.source_filename,
        "row_count": record.row_count,
        "is_active": record.is_active,
        "created_at": record.created_at,
        "validation_report": report,
    }


def parse_and_validate_csv(
    filename: str,
    csv_content: str,
    mode: str = "replace",
) -> tuple[int, dict[str, Any]]:
    row_count, report, _ = _parse_validate_and_frame(filename=filename, csv_content=csv_content, mode=mode)
    return row_count, report


def _parse_validate_and_frame(
    filename: str,
    csv_content: str,
    mode: str = "replace",
) -> tuple[int, dict[str, Any], pd.DataFrame]:
    """Parse raw transaction CSV and produce validation report, stats, and preview."""
    clean_name = filename.strip()
    if not clean_name.lower().endswith(".csv"):
        raise DatasetValidationError("Format file harus .csv.")
    if not csv_content.strip():
        raise DatasetValidationError("File CSV kosong.")

    try:
        df = pd.read_csv(io.StringIO(csv_content))
    except Exception as exc:
        raise DatasetValidationError("File CSV tidak dapat dibaca. Periksa pemisah kolom dan encoding UTF-8.") from exc

    if df.empty:
        raise DatasetValidationError("Dataset tidak memiliki baris data.")

    df.columns = [str(col).strip() for col in df.columns]
    columns = list(df.columns)

    missing_core = [col for col in CORE_REQUIRED_COLUMNS if col not in columns]
    if missing_core:
        raise DatasetValidationError(
            f"Kolom wajib tidak ditemukan: {', '.join(missing_core)}."
        )

    missing_expected = [col for col in EXPECTED_SOURCE_COLUMNS if col not in columns]

    parsed_dates = pd.to_datetime(df["Tanggal"], errors="coerce").dt.normalize()
    parsed_qty = pd.to_numeric(df["Kuantitas"], errors="coerce")

    invalid_date_mask = parsed_dates.isna()
    invalid_qty_mask = parsed_qty.isna() | (parsed_qty <= 0)
    empty_product_mask = df["Nama_Barang"].isna() | (df["Nama_Barang"].astype(str).str.strip() == "")
    empty_category_mask = df["Kategori"].isna() | (df["Kategori"].astype(str).str.strip() == "")

    rejected_mask = invalid_date_mask | invalid_qty_mask | empty_product_mask | empty_category_mask
    rejected_count = int(rejected_mask.sum())

    valid_df = df.loc[~rejected_mask].copy()
    if valid_df.empty:
        raise DatasetValidationError(
            "Semua baris gagal validasi (periksa format Tanggal, Kuantitas > 0, Nama_Barang, dan Kategori)."
        )

    valid_df["_parsed_date"] = parsed_dates.loc[~rejected_mask]
    valid_df["_parsed_qty"] = parsed_qty.loc[~rejected_mask].astype(float)

    duplicate_count = int(valid_df.duplicated().sum())
    deduped_df = valid_df.drop_duplicates().copy()

    daily_agg = (
        deduped_df.groupby("_parsed_date", as_index=False)["_parsed_qty"]
        .sum()
        .sort_values("_parsed_date")
    )
    daily_observations = int(len(daily_agg))
    modeling_rows_after_warmup = max(0, daily_observations - MIN_HISTORY_OBSERVATIONS)

    preview_df = deduped_df.drop(columns=["_parsed_date", "_parsed_qty"]).head(MAX_PREVIEW_ROWS)
    preview_rows = preview_df.fillna("").to_dict(orient="records")

    tx_counts = {
        str(k): int(v)
        for k, v in deduped_df["Tipe_Transaksi"].fillna("TIDAK_DIKETAHUI").astype(str).str.strip().value_counts().items()
    }

    report: dict[str, Any] = {
        "status": "valid",
        "mode": mode,
        "columns": columns,
        "missing_expected_columns": missing_expected,
        "raw_row_count": int(len(df)),
        "valid_row_count": int(len(deduped_df)),
        "rejected_row_count": rejected_count,
        "skipped_duplicate_count": duplicate_count,
        "date_min": deduped_df["_parsed_date"].min().date().isoformat(),
        "date_max": deduped_df["_parsed_date"].max().date().isoformat(),
        "total_quantity": float(deduped_df["_parsed_qty"].sum()),
        "unique_dates": daily_observations,
        "unique_products": int(deduped_df["Nama_Barang"].astype(str).str.strip().nunique()),
        "unique_categories": int(deduped_df["Kategori"].astype(str).str.strip().nunique()),
        "transaction_types": tx_counts,
        "modeling_readiness": {
            "daily_observations": daily_observations,
            "modeling_rows_after_warmup": modeling_rows_after_warmup,
            "ready_for_feature_pipeline": modeling_rows_after_warmup >= 1,
            "note": "Dataset transaksi mentah berbeda dari dataset modeling harian (20 fitur + Target_Qty).",
        },
        "preview_rows": preview_rows,
        "activation_history": [
            {
                "action": "uploaded",
                "timestamp": _utc_now_iso(),
                "note": f"Unggah {clean_name} (mode={mode}, valid={len(deduped_df)}, ditolak={rejected_count}, duplikat={duplicate_count}).",
            }
        ],
    }
    clean_frame = deduped_df.drop(columns=["_parsed_date", "_parsed_qty"]).copy()
    clean_frame["Tanggal"] = deduped_df["_parsed_date"].dt.strftime("%Y-%m-%d")
    clean_frame["Kuantitas"] = deduped_df["_parsed_qty"]
    return int(len(deduped_df)), report, clean_frame


def _generate_unique_version_name(db: Session, requested_name: str | None) -> str:
    base = (requested_name or "").strip()
    if not base:
        base = f"v{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"

    candidate = base[:120]
    suffix = 1
    while db.scalar(select(DatasetVersion.id).where(DatasetVersion.version_name == candidate)) is not None:
        tail = f"-{suffix}"
        candidate = f"{base[: 120 - len(tail)]}{tail}"
        suffix += 1
    return candidate


def list_dataset_versions(db: Session) -> dict[str, Any]:
    records = db.scalars(select(DatasetVersion).order_by(DatasetVersion.created_at.desc(), DatasetVersion.id.desc())).all()
    active = next((r.id for r in records if r.is_active), None)
    return {
        "active_dataset_id": active,
        "total_versions": len(records),
        "versions": [_serialize_version(r) for r in records],
    }


def list_bundled_demo_datasets() -> dict[str, Any]:
    """Expose bundled demo CSVs so users can download or preview them without DB."""
    demos: list[dict[str, Any]] = []
    for spec in DEMO_DATASETS:
        path = _resolve_demo_dataset_path(filename=spec["filename"])
        exists = path.is_file()
        row_count = 0
        date_min = None
        date_max = None
        if exists:
            try:
                df = pd.read_csv(path, usecols=["Tanggal"])
                dates = pd.to_datetime(df["Tanggal"], errors="coerce").dropna()
                row_count = int(len(df))
                if not dates.empty:
                    date_min = dates.min().date().isoformat()
                    date_max = dates.max().date().isoformat()
            except Exception:
                row_count = 0
        demos.append(
            {
                "key": spec["key"],
                "filename": spec["filename"],
                "version_name": spec["version_name"],
                "description": spec["source_label"],
                "available": exists,
                "row_count": row_count,
                "date_min": date_min,
                "date_max": date_max,
                "download_url": f"/api/datasets/demo/{spec['key']}/download",
            }
        )
    return {"demos": demos}


def resolve_bundled_demo_path(key: str) -> tuple[Path, dict[str, str]] | None:
    spec = next((d for d in DEMO_DATASETS if d["key"] == key), None)
    if spec is None:
        return None
    path = _resolve_demo_dataset_path(filename=spec["filename"])
    if not path.is_file():
        # legacy fallback for A
        if key == "demo_a":
            legacy = _resolve_demo_dataset_path(filename=DEMO_DATASET_FILENAME)
            if legacy.is_file():
                return legacy, spec
        return None
    return path, spec


def ensure_demo_dataset_active(
    db: Session,
    key: str,
    storage_dir: Path | None = None,
) -> dict[str, Any]:
    """Create (if needed) and activate a bundled demo dataset by key (demo_a/demo_b)."""
    spec = next((d for d in DEMO_DATASETS if d["key"] == key), None)
    if spec is None:
        raise DatasetValidationError("Demo dataset tidak dikenal.")

    resolved = resolve_bundled_demo_path(key)
    if resolved is None:
        raise DatasetValidationError(f"File demo '{spec['filename']}' tidak ditemukan di server.")
    csv_path, _ = resolved

    record = db.scalar(select(DatasetVersion).where(DatasetVersion.version_name == spec["version_name"]))
    if record is None and key == "demo_a":
        legacy = db.scalar(select(DatasetVersion).where(DatasetVersion.version_name == DEMO_DATASET_VERSION_NAME))
        if legacy is not None and _is_demo_report(legacy.validation_report):
            record = legacy

    if record is None:
        csv_content = csv_path.read_text(encoding="utf-8-sig")
        created = create_dataset_version(
            db=db,
            filename=spec["filename"],
            csv_content=csv_content,
            version_name=spec["version_name"],
            mode="replace",
            storage_dir=storage_dir,
            dataset_type="demo",
            is_demo=True,
            source_label=spec["source_label"],
        )
        record = get_dataset_version(db, int(created["id"]))
        if record is None:
            raise DatasetValidationError("Gagal menyiapkan demo dataset.")

    # Self-heal backing object if missing.
    _load_dataset_frame_for_record(db, record, storage_dir=storage_dir)
    activation = activate_dataset_version(db, record.id)
    if activation is None:
        raise DatasetValidationError("Gagal mengaktifkan demo dataset.")
    return activation


def create_dataset_version(
    db: Session,
    filename: str,
    csv_content: str,
    version_name: str | None = None,
    mode: str = "replace",
    storage_dir: Path | None = None,
    dataset_type: str = "user",
    is_demo: bool = False,
    source_label: str | None = None,
) -> dict[str, Any]:
    row_count, report, clean_frame = _parse_validate_and_frame(filename=filename, csv_content=csv_content, mode=mode)
    unique_name = _generate_unique_version_name(db, version_name)
    updated_report = dict(report)
    updated_report["dataset_type"] = "demo" if is_demo else dataset_type
    updated_report["is_demo"] = bool(is_demo)
    if source_label:
        updated_report["source_label"] = source_label
    record = DatasetVersion(
        version_name=unique_name,
        source_filename=filename.strip()[:255],
        row_count=row_count,
        validation_report=updated_report,
        is_active=False,
    )
    db.add(record)
    db.flush()

    storage = get_dataset_storage(storage_dir=storage_dir)
    safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", unique_name).strip("_") or f"dataset_{record.id}"
    storage_filename = f"{record.id}_{safe_stem}.csv"
    # Logical object key (R2 backend applies its configured prefix).
    storage_key = storage_filename
    csv_bytes = clean_frame.to_csv(index=False, encoding="utf-8").encode("utf-8")

    try:
        storage.put_bytes(storage_key, csv_bytes, content_type="text/csv")
    except DatasetStorageError as exc:
        # Do not persist metadata when the file upload fails.
        db.rollback()
        raise DatasetValidationError(f"Gagal menyimpan file dataset ke storage: {exc}") from exc
    except Exception as exc:
        db.rollback()
        raise DatasetValidationError("Gagal menyimpan file dataset ke storage.") from exc

    try:
        final_report = dict(record.validation_report or {})
        final_report["storage_filename"] = storage_filename
        final_report["storage_key"] = storage_key
        final_report["storage_backend"] = storage.backend_name
        record.validation_report = final_report
        db.commit()
        db.refresh(record)
    except Exception:
        # Avoid orphaned files/metadata mismatch when DB commit fails after upload.
        try:
            storage.delete(storage_key)
        except Exception:
            logger.warning("Failed to cleanup uploaded dataset object after DB commit failure: %s", storage_key)
        db.rollback()
        raise
    return _serialize_version(record)


def _storage_candidates_for_record(record: DatasetVersion) -> list[str]:
    report = record.validation_report or {}
    candidates: list[str] = []
    storage_key = report.get("storage_key")
    storage_filename = report.get("storage_filename")
    if isinstance(storage_key, str) and storage_key.strip():
        candidates.append(storage_key.strip())
    if isinstance(storage_filename, str) and storage_filename.strip():
        name = storage_filename.strip()
        candidates.append(name)
        candidates.append(f"datasets/{name}")
    # Legacy local-name fallback.
    candidates.append(f"datasets/{record.id}_*.csv")
    # Deduplicate while preserving order.
    seen: set[str] = set()
    out: list[str] = []
    for c in candidates:
        if c not in seen:
            seen.add(c)
            out.append(c)
    return out


def _load_dataset_frame_for_record(
    db: Session,
    record: DatasetVersion,
    *,
    storage_dir: Path | None = None,
) -> pd.DataFrame | None:
    """Load a dataset version's validated CSV from storage.

    Supports local/R2 via storage abstraction and self-heals bundled demo files
    when metadata exists but the object is missing (without creating duplicate versions).
    """
    try:
        storage = get_dataset_storage(storage_dir=storage_dir)
    except DatasetStorageError:
        logger.exception("Dataset storage is misconfigured/unavailable for version %s", record.id)
        return None
    report = dict(record.validation_report or {})

    # Try explicit keys/filenames first.
    for key in _storage_candidates_for_record(record):
        if "*" in key:
            continue
        try:
            if storage.exists(key):
                csv_bytes = storage.get_bytes(key)
                df = pd.read_csv(io.BytesIO(csv_bytes))
                # Persist discovered key for future loads (no schema change).
                changed = False
                if report.get("storage_key") != key:
                    report["storage_key"] = key
                    changed = True
                if not report.get("storage_filename"):
                    report["storage_filename"] = Path(key).name
                    changed = True
                if not report.get("storage_backend"):
                    report["storage_backend"] = storage.backend_name
                    changed = True
                if changed:
                    record.validation_report = report
                    db.commit()
                    db.refresh(record)
                df["Tanggal"] = pd.to_datetime(df["Tanggal"], errors="coerce").dt.normalize()
                df["Kuantitas"] = pd.to_numeric(df["Kuantitas"], errors="coerce")
                return df
        except DatasetStorageError:
            continue
        except Exception:
            logger.exception("Failed reading dataset object %s for version %s", key, record.id)
            continue

    # Local legacy fallback by glob pattern (when only id prefix is known).
    if storage.backend_name == "local":
        base_dir = storage_dir or DEFAULT_STORAGE_DIR
        matches = sorted(base_dir.glob(f"{record.id}_*.csv")) if base_dir.is_dir() else []
        if matches:
            df = pd.read_csv(matches[0])
            df["Tanggal"] = pd.to_datetime(df["Tanggal"], errors="coerce").dt.normalize()
            df["Kuantitas"] = pd.to_numeric(df["Kuantitas"], errors="coerce")
            return df

    # Self-heal bundled demo dataset object if missing but metadata exists.
    if _is_demo_report(report) or record.version_name == DEMO_DATASET_VERSION_NAME:
        csv_path = _resolve_demo_dataset_path(None)
        if csv_path.is_file():
            try:
                csv_content = csv_path.read_text(encoding="utf-8-sig")
                _, _, clean_frame = _parse_validate_and_frame(
                    filename=DEMO_DATASET_FILENAME,
                    csv_content=csv_content,
                    mode="replace",
                )
                safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", record.version_name).strip("_") or f"dataset_{record.id}"
                storage_filename = str(report.get("storage_filename") or f"{record.id}_{safe_stem}.csv")
                # Keep logical key consistent with create (backend applies prefix for R2).
                storage_key = str(report.get("storage_key") or storage_filename)
                csv_bytes = clean_frame.to_csv(index=False, encoding="utf-8").encode("utf-8")
                storage.put_bytes(storage_key, csv_bytes, content_type="text/csv")
                report["storage_filename"] = storage_filename
                report["storage_key"] = storage_key
                report["storage_backend"] = storage.backend_name
                report.setdefault("source_label", DEMO_DATASET_SOURCE_LABEL)
                record.validation_report = report
                db.commit()
                db.refresh(record)
                logger.warning("Restored missing demo dataset object for version %s to %s.", record.id, storage_key)
                df = clean_frame.copy()
                df["Tanggal"] = pd.to_datetime(df["Tanggal"], errors="coerce").dt.normalize()
                df["Kuantitas"] = pd.to_numeric(df["Kuantitas"], errors="coerce")
                return df
            except Exception:
                logger.exception("Failed to self-heal missing demo dataset object for version %s", record.id)

    return None


def load_active_dataset_frame(
    db: Session,
    storage_dir: Path | None = None,
) -> tuple[DatasetVersion | None, pd.DataFrame | None]:
    """Load the active dataset version and its validated transaction DataFrame."""
    active = db.scalar(select(DatasetVersion).where(DatasetVersion.is_active.is_(True)))
    if active is None:
        return None, None
    df = _load_dataset_frame_for_record(db, active, storage_dir=storage_dir)
    return active, df


def get_dataset_version(db: Session, version_id: int) -> DatasetVersion | None:
    return db.get(DatasetVersion, version_id)


def get_dataset_preview(db: Session, version_id: int) -> dict[str, Any] | None:
    record = get_dataset_version(db, version_id)
    if record is None:
        return None
    report = record.validation_report or {}
    rows = report.get("preview_rows", [])
    columns = report.get("columns", [])
    return {
        "version_id": record.id,
        "version_name": record.version_name,
        "columns": columns,
        "rows": rows,
        "total_rows": record.row_count,
        "preview_count": len(rows),
    }


def get_dataset_summary(db: Session, version_id: int) -> dict[str, Any] | None:
    record = get_dataset_version(db, version_id)
    if record is None:
        return None
    return {
        "version_id": record.id,
        "version_name": record.version_name,
        "source_filename": record.source_filename,
        "is_active": record.is_active,
        "row_count": record.row_count,
        "created_at": record.created_at,
        "validation_report": record.validation_report or {},
    }


def activate_dataset_version(db: Session, version_id: int) -> dict[str, Any] | None:
    target = get_dataset_version(db, version_id)
    if target is None:
        return None

    now_iso = _utc_now_iso()
    previous_active_id: int | None = None
    currently_active = db.scalars(select(DatasetVersion).where(DatasetVersion.is_active.is_(True))).all()

    for current in currently_active:
        if current.id == target.id:
            previous_active_id = current.id
            continue
        previous_active_id = current.id
        current.is_active = False
        report = dict(current.validation_report or {})
        history = list(report.get("activation_history", []))
        history.append(
            {
                "action": "deactivated",
                "timestamp": now_iso,
                "note": f"Dinonaktifkan saat aktivasi versi {target.version_name}.",
            }
        )
        report["activation_history"] = history
        current.validation_report = report

    if not target.is_active:
        target.is_active = True
        target_report = dict(target.validation_report or {})
        target_history = list(target_report.get("activation_history", []))
        target_history.append(
            {
                "action": "activated",
                "timestamp": now_iso,
                "note": f"Diaktifkan sebagai dataset aktif ({target.row_count} baris valid).",
            }
        )
        target_report["activation_history"] = target_history
        target.validation_report = target_report

    db.commit()
    db.refresh(target)
    return {
        "activated_version": _serialize_version(target),
        "previous_active_id": previous_active_id,
    }


def list_dataset_history(db: Session) -> dict[str, Any]:
    records = db.scalars(select(DatasetVersion)).all()
    entries: list[dict[str, Any]] = []
    for record in records:
        report = record.validation_report or {}
        for event in report.get("activation_history", []):
            entries.append(
                {
                    "version_id": record.id,
                    "version_name": record.version_name,
                    "action": str(event.get("action", "event")),
                    "timestamp": str(event.get("timestamp", "")),
                    "note": str(event.get("note", "")),
                }
            )
    entries.sort(key=lambda item: item["timestamp"], reverse=True)
    return {"entries": entries}


def ensure_default_demo_dataset(
    db: Session,
    demo_csv_path: Path | None = None,
    storage_dir: Path | None = None,
) -> dict[str, Any]:
    """Initialize bundled synthetic demo datasets once, safely and idempotently.

    Rules:
    - Never overwrite/replace a user-active dataset.
    - Only create/activate a demo when there is no active dataset.
    - Reuse existing demo records (no duplicate versions on restart/redeploy).
    - Validate CSV through the same dataset validation pipeline.
    - If demo metadata exists but file object is missing, self-heal object (no duplicate version).
    """
    active = db.scalar(select(DatasetVersion).where(DatasetVersion.is_active.is_(True)))
    if active is not None:
        # If active demo lost its backing object (ephemeral FS / missing R2 object), heal it.
        if _is_demo_report(active.validation_report) or active.version_name in {DEMO_DATASET_VERSION_NAME, *(d["version_name"] for d in DEMO_DATASETS)}:
            healed = _load_dataset_frame_for_record(db, active, storage_dir=storage_dir)
            if healed is not None:
                return {"status": "skipped_active_exists", "active_dataset_id": active.id, "demo_object": "present_or_healed"}
        return {"status": "skipped_active_exists", "active_dataset_id": active.id}

    # Ensure both demo records exist (idempotent) so user can switch A/B.
    created_or_existing: list[dict[str, Any]] = []
    for spec in DEMO_DATASETS:
        existing_demo = db.scalar(select(DatasetVersion).where(DatasetVersion.version_name == spec["version_name"]))
        # Backward-compat: older single-demo name maps to Demo A.
        if existing_demo is None and spec["key"] == "demo_a":
            existing_demo = db.scalar(select(DatasetVersion).where(DatasetVersion.version_name == DEMO_DATASET_VERSION_NAME))
            if existing_demo is not None and not _is_demo_report(existing_demo.validation_report):
                # Don't rename a real user dataset that happens to match; ignore.
                existing_demo = None
        if existing_demo is not None:
            _load_dataset_frame_for_record(db, existing_demo, storage_dir=storage_dir)
            created_or_existing.append({"key": spec["key"], "id": existing_demo.id, "status": "existing"})
            continue

        csv_path = _resolve_demo_dataset_path(None if demo_csv_path is None else demo_csv_path, filename=spec["filename"])
        if not csv_path.is_file():
            # Fallback for demo_a to legacy filename.
            if spec["key"] == "demo_a":
                legacy = _resolve_demo_dataset_path(None, filename=DEMO_DATASET_FILENAME)
                if legacy.is_file():
                    csv_path = legacy
                else:
                    logger.warning("Demo dataset file not found at %s; skipping %s.", csv_path, spec["key"])
                    continue
            else:
                logger.warning("Demo dataset file not found at %s; skipping %s.", csv_path, spec["key"])
                continue
        try:
            csv_content = csv_path.read_text(encoding="utf-8-sig")
            created = create_dataset_version(
                db=db,
                filename=spec["filename"],
                csv_content=csv_content,
                version_name=spec["version_name"],
                mode="replace",
                storage_dir=storage_dir,
                dataset_type="demo",
                is_demo=True,
                source_label=spec["source_label"],
            )
            created_or_existing.append({"key": spec["key"], "id": int(created["id"]), "status": "created"})
        except DatasetValidationError as exc:
            logger.warning("Demo dataset %s validation failed: %s", spec["key"], exc)
            created_or_existing.append({"key": spec["key"], "status": "invalid", "error": str(exc)})
        except Exception:
            logger.exception("Demo dataset %s initialization failed", spec["key"])
            created_or_existing.append({"key": spec["key"], "status": "error"})

    # Activate Demo A by default when no active dataset exists.
    demo_a = next((d for d in created_or_existing if d.get("key") == "demo_a" and d.get("id")), None)
    if demo_a is None:
        return {"status": "no_demo_available", "details": created_or_existing}

    active_after = db.scalar(select(DatasetVersion).where(DatasetVersion.is_active.is_(True)))
    if active_after is not None:
        return {"status": "skipped_active_exists_race", "active_dataset_id": active_after.id, "details": created_or_existing}

    activation = activate_dataset_version(db, int(demo_a["id"]))
    logger.info("Default demo dataset initialized (A active, B available). active_id=%s", demo_a["id"])
    return {"status": "initialized", "active_dataset_id": demo_a["id"], "activation": activation, "details": created_or_existing}
