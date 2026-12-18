import unittest

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.dataset_routes import (
    activate_dataset,
    get_datasets,
    get_datasets_history,
    preview_dataset,
    summary_dataset,
    upload_dataset,
)
from app.database.base import Base
from app.schemas.dataset import DatasetActivateRequest, DatasetUploadRequest
from app.services.dataset_service import DatasetValidationError, parse_and_validate_csv

SAMPLE_CSV = """Tanggal,Nama_Barang,Tipe_Transaksi,Kuantitas,Satuan,DayOfWeek,NamaHari,DayType,TxOrder,TotalPerDay,WaktuRatio,Waktu,Kategori
2025-01-02,LAPTOP A,PENJUALAN,5,PCS,3,Kamis,Weekday,1,10,0.5,Pagi,Laptop
2025-01-03,MOUSE B,PENJUALAN,3,PCS,4,Jumat,Weekday,1,3,1.0,Siang,Aksesoris
2025-01-04,KEYBOARD C,PENJUALAN,2,PCS,5,Sabtu,Weekend,1,2,1.0,Sore,Aksesoris
2025-01-06,LAPTOP A,PENJUALAN,4,PCS,0,Senin,Weekday,1,4,1.0,Pagi,Laptop
2025-01-07,MONITOR D,PENJUALAN,1,PCS,1,Selasa,Weekday,1,1,1.0,Pagi,Monitor
2025-01-08,LAPTOP A,PENJUALAN,6,PCS,2,Rabu,Weekday,1,6,1.0,Siang,Laptop
2025-01-09,MOUSE B,PENJUALAN,2,PCS,3,Kamis,Weekday,1,2,1.0,Sore,Aksesoris
2025-01-10,LAPTOP A,PENJUALAN,7,PCS,4,Jumat,Weekday,1,7,1.0,Pagi,Laptop
"""


class DatasetValidationTests(unittest.TestCase):
    def test_valid_csv_produces_report_stats_and_modeling_readiness(self):
        row_count, report = parse_and_validate_csv("penjualan.csv", SAMPLE_CSV, mode="replace")
        self.assertEqual(row_count, 8)
        self.assertEqual(report["status"], "valid")
        self.assertEqual(report["raw_row_count"], 8)
        self.assertEqual(report["valid_row_count"], 8)
        self.assertEqual(report["rejected_row_count"], 0)
        self.assertEqual(report["skipped_duplicate_count"], 0)
        self.assertEqual(report["date_min"], "2025-01-02")
        self.assertEqual(report["date_max"], "2025-01-10")
        self.assertEqual(report["total_quantity"], 30.0)
        self.assertEqual(report["unique_dates"], 8)
        self.assertTrue(report["modeling_readiness"]["ready_for_feature_pipeline"])
        self.assertEqual(report["modeling_readiness"]["modeling_rows_after_warmup"], 1)

    def test_duplicate_and_invalid_rows_are_counted_and_filtered(self):
        csv_with_issues = (
            SAMPLE_CSV
            + "2025-01-10,LAPTOP A,PENJUALAN,7,PCS,4,Jumat,Weekday,1,7,1.0,Pagi,Laptop\n"
            + "bad-date,LAPTOP A,PENJUALAN,-5,PCS,4,Jumat,Weekday,1,7,1.0,Pagi,Laptop\n"
        )
        row_count, report = parse_and_validate_csv("penjualan.csv", csv_with_issues)
        self.assertEqual(row_count, 8)
        self.assertEqual(report["rejected_row_count"], 1)
        self.assertEqual(report["skipped_duplicate_count"], 1)

    def test_invalid_extension_or_missing_columns_fail_validation(self):
        with self.assertRaisesRegex(DatasetValidationError, "Format file harus .csv"):
            parse_and_validate_csv("penjualan.xlsx", SAMPLE_CSV)
        with self.assertRaisesRegex(DatasetValidationError, "Kolom wajib tidak ditemukan"):
            parse_and_validate_csv("bad.csv", "Tanggal,Nama_Barang\n2025-01-02,LAPTOP A\n")
        with self.assertRaisesRegex(DatasetValidationError, "Semua baris gagal validasi"):
            parse_and_validate_csv(
                "bad_rows.csv",
                "Tanggal,Nama_Barang,Tipe_Transaksi,Kuantitas,Satuan,Kategori\nbad,X,PENJUALAN,-1,PCS,Cat\n",
            )


class DatasetRoutesIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=self.engine)
        SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = SessionLocal()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_upload_preview_summary_activate_and_history_flow(self):
        initial = get_datasets(self.db)
        self.assertEqual(initial["total_versions"], 0)
        self.assertIsNone(initial["active_dataset_id"])

        v1 = upload_dataset(
            DatasetUploadRequest(
                filename="batch1.csv",
                csv_content=SAMPLE_CSV,
                version_name="v1-jan",
                mode="replace",
            ),
            self.db,
        )
        self.assertFalse(v1["is_active"])
        self.assertEqual(v1["row_count"], 8)

        preview = preview_dataset(v1["id"], self.db)
        self.assertEqual(preview["preview_count"], 8)
        self.assertEqual(preview["total_rows"], 8)
        self.assertIn("Tanggal", preview["columns"])

        summary = summary_dataset(v1["id"], self.db)
        self.assertEqual(summary["version_name"], "v1-jan")
        self.assertEqual(summary["validation_report"]["total_quantity"], 30.0)

        with self.assertRaises(HTTPException) as ctx:
            activate_dataset(v1["id"], DatasetActivateRequest(confirm=False), self.db)
        self.assertEqual(ctx.exception.status_code, 400)

        activated_v1 = activate_dataset(v1["id"], DatasetActivateRequest(confirm=True), self.db)
        self.assertTrue(activated_v1["activated_version"]["is_active"])

        v2 = upload_dataset(
            DatasetUploadRequest(
                filename="batch2.csv",
                csv_content=SAMPLE_CSV,
                version_name="v2-jan",
                mode="append",
            ),
            self.db,
        )
        # Uploading v2 must not silently deactivate v1
        listed = get_datasets(self.db)
        self.assertEqual(listed["active_dataset_id"], v1["id"])
        self.assertEqual(listed["total_versions"], 2)

        activated_v2 = activate_dataset(v2["id"], DatasetActivateRequest(confirm=True), self.db)
        self.assertEqual(activated_v2["previous_active_id"], v1["id"])
        self.assertTrue(activated_v2["activated_version"]["is_active"])

        history = get_datasets_history(self.db)
        actions = [entry["action"] for entry in history["entries"]]
        self.assertIn("uploaded", actions)
        self.assertIn("activated", actions)
        self.assertIn("deactivated", actions)

    def test_upload_invalid_csv_returns_422(self):
        with self.assertRaises(HTTPException) as ctx:
            upload_dataset(
                DatasetUploadRequest(
                    filename="invalid.csv",
                    csv_content="ColA,ColB\n1,2\n",
                ),
                self.db,
            )
        self.assertEqual(ctx.exception.status_code, 422)
