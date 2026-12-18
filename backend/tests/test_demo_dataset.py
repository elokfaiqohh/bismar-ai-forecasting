import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.dataset_version import DatasetVersion
from app.services.dataset_service import (
    DEMO_DATASET_VERSION_NAME,
    DatasetValidationError,
    activate_dataset_version,
    create_dataset_version,
    ensure_default_demo_dataset,
    list_dataset_versions,
    load_active_dataset_frame,
)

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

class DemoDatasetTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.storage_dir = Path(self.temp_dir.name)
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=self.engine)
        SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = SessionLocal()
        self.storage_patch = patch("app.services.dataset_service.DEFAULT_STORAGE_DIR", self.storage_dir)
        self.storage_patch.start()

    def tearDown(self):
        self.storage_patch.stop()
        self.db.close()
        self.engine.dispose()
        self.temp_dir.cleanup()

    def _write_demo_csv(self, content: str) -> Path:
        p = self.storage_dir / "demo.csv"
        p.write_text(content, encoding="utf-8")
        return p

    def test_initialize_demo_when_no_active_dataset(self):
        demo_path = self._write_demo_csv(SAMPLE_CSV)
        result = ensure_default_demo_dataset(self.db, demo_csv_path=demo_path, storage_dir=self.storage_dir)
        self.assertEqual(result["status"], "initialized")
        listed = list_dataset_versions(self.db)
        self.assertEqual(listed["total_versions"], 1)
        active = listed["versions"][0]
        self.assertTrue(active["is_active"])
        self.assertEqual(active["version_name"], DEMO_DATASET_VERSION_NAME)
        self.assertTrue(active["validation_report"]["is_demo"])
        self.assertEqual(active["validation_report"]["dataset_type"], "demo")

    def test_restart_does_not_duplicate_demo(self):
        demo_path = self._write_demo_csv(SAMPLE_CSV)
        ensure_default_demo_dataset(self.db, demo_csv_path=demo_path, storage_dir=self.storage_dir)
        result2 = ensure_default_demo_dataset(self.db, demo_csv_path=demo_path, storage_dir=self.storage_dir)
        self.assertEqual(result2["status"], "skipped_active_exists")
        listed = list_dataset_versions(self.db)
        self.assertEqual(listed["total_versions"], 1)

    def test_existing_active_user_dataset_not_overwritten(self):
        user = create_dataset_version(self.db, "user.csv", SAMPLE_CSV, version_name="user-v1", storage_dir=self.storage_dir)
        activate_dataset_version(self.db, user["id"])
        demo_path = self._write_demo_csv(SAMPLE_CSV)
        result = ensure_default_demo_dataset(self.db, demo_csv_path=demo_path, storage_dir=self.storage_dir)
        self.assertEqual(result["status"], "skipped_active_exists")
        listed = list_dataset_versions(self.db)
        self.assertEqual(listed["total_versions"], 1)
        self.assertEqual(listed["active_dataset_id"], user["id"])

    def test_user_activation_replaces_demo_but_demo_kept(self):
        demo_path = self._write_demo_csv(SAMPLE_CSV)
        ensure_default_demo_dataset(self.db, demo_csv_path=demo_path, storage_dir=self.storage_dir)
        user = create_dataset_version(self.db, "user.csv", SAMPLE_CSV, version_name="user-v1", storage_dir=self.storage_dir)
        activate_dataset_version(self.db, user["id"])
        listed = list_dataset_versions(self.db)
        self.assertEqual(listed["total_versions"], 2)
        self.assertEqual(listed["active_dataset_id"], user["id"])
        demo = next(v for v in listed["versions"] if v["version_name"] == DEMO_DATASET_VERSION_NAME)
        self.assertFalse(demo["is_active"])

    def test_missing_demo_file_does_not_crash(self):
        result = ensure_default_demo_dataset(self.db, demo_csv_path=self.storage_dir / "missing.csv", storage_dir=self.storage_dir)
        self.assertEqual(result["status"], "missing_file")
        self.assertEqual(list_dataset_versions(self.db)["total_versions"], 0)

    def test_invalid_demo_not_activated(self):
        bad = self._write_demo_csv("A,B\n1,2\n")
        result = ensure_default_demo_dataset(self.db, demo_csv_path=bad, storage_dir=self.storage_dir)
        self.assertEqual(result["status"], "invalid_demo")
        self.assertEqual(list_dataset_versions(self.db)["total_versions"], 0)
    def test_r2_upload_failure_does_not_leave_metadata(self):
        demo_path = self._write_demo_csv(SAMPLE_CSV)

        class FailingStorage:
            backend_name = "r2"
            def put_bytes(self, key, data, content_type="text/csv"):
                raise RuntimeError("r2 unavailable")
            def exists(self, key): return False
            def get_bytes(self, key): raise RuntimeError("missing")
            def delete(self, key): return None

        with patch("app.services.dataset_service.get_dataset_storage", return_value=FailingStorage()):
            with self.assertRaises(DatasetValidationError):
                create_dataset_version(self.db, "user.csv", SAMPLE_CSV, version_name="user-r2-fail", storage_dir=self.storage_dir)
        self.assertEqual(list_dataset_versions(self.db)["total_versions"], 0)

    def test_missing_demo_object_self_heals_without_duplication(self):
        demo_path = self._write_demo_csv(SAMPLE_CSV)
        ensure_default_demo_dataset(self.db, demo_csv_path=demo_path, storage_dir=self.storage_dir)
        listed = list_dataset_versions(self.db)
        self.assertEqual(listed["total_versions"], 1)
        active_id = listed["active_dataset_id"]
        # Simulate missing object (ephemeral FS / missing R2 object) but metadata still exists.
        for p in self.storage_dir.glob("*.csv"):
            p.unlink()
        # loader should self-heal bundled demo object
        active, df = load_active_dataset_frame(self.db, storage_dir=self.storage_dir)
        self.assertIsNotNone(active)
        self.assertIsNotNone(df)
        self.assertGreater(len(df), 0)
        # re-run init: no duplicate version
        result = ensure_default_demo_dataset(self.db, demo_csv_path=demo_path, storage_dir=self.storage_dir)
        self.assertEqual(result["status"], "skipped_active_exists")
        listed2 = list_dataset_versions(self.db)
        self.assertEqual(listed2["total_versions"], 1)
        self.assertEqual(listed2["active_dataset_id"], active_id)
