import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.dashboard_routes import (
    dashboard_category_distribution,
    dashboard_overview,
    dashboard_sales_trend,
    dashboard_top_products,
)
from app.database.base import Base
from app.services.dataset_service import activate_dataset_version, create_dataset_version

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_XLSX = REPO_ROOT / "clean_data_bismar_penjualan.xlsx"

SAMPLE_CSV = """Tanggal,Nama_Barang,Tipe_Transaksi,Kuantitas,Satuan,DayOfWeek,NamaHari,DayType,TxOrder,TotalPerDay,WaktuRatio,Waktu,Kategori
2025-01-02,LAPTOP A,Faktur Penjualan,5,UNIT,3,Kamis,Weekday,1,10,0.5,Pagi,Notebook/Laptop
2025-01-02,MOUSE B,Faktur Penjualan,3,,3,Kamis,Weekday,2,10,0.8,Siang,Aksesoris/Komponen
2025-01-04,LAPTOP A,Faktur Penjualan,4,UNIT,5,Sabtu,Weekend,1,4,1.0,Sore,Notebook/Laptop
2025-02-01,MONITOR D,Faktur Penjualan,8,UNIT,5,Sabtu,Weekend,1,8,1.0,Pagi,Monitor/TV
"""


class DashboardServiceAndRoutesTests(unittest.TestCase):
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

    def _seed_active_dataset(self, csv_text: str = SAMPLE_CSV, name: str = "v1-dash") -> int:
        created = create_dataset_version(
            db=self.db,
            filename="sales.csv",
            csv_content=csv_text,
            version_name=name,
            storage_dir=self.storage_dir,
        )
        activate_dataset_version(self.db, created["id"])
        return int(created["id"])

    def test_dashboard_without_active_dataset_returns_empty_state(self):
        overview = dashboard_overview(start_date=None, end_date=None, category=None, db=self.db)
        trend = dashboard_sales_trend(granularity="daily", start_date=None, end_date=None, category=None, db=self.db)
        top = dashboard_top_products(limit=10, start_date=None, end_date=None, category=None, db=self.db)
        cats = dashboard_category_distribution(start_date=None, end_date=None, category=None, db=self.db)

        self.assertFalse(overview["has_active_dataset"])
        self.assertIsNone(overview["kpis"])
        self.assertFalse(trend["has_active_dataset"])
        self.assertEqual(trend["points"], [])
        self.assertFalse(top["has_active_dataset"])
        self.assertEqual(top["items"], [])
        self.assertFalse(cats["has_active_dataset"])
        self.assertEqual(cats["items"], [])

    def test_dashboard_aggregations_and_empty_unit_handling(self):
        self._seed_active_dataset()

        overview = dashboard_overview(start_date=None, end_date=None, category=None, db=self.db)
        self.assertTrue(overview["has_active_dataset"])
        self.assertEqual(overview["kpis"]["total_quantity"], 20.0)
        self.assertEqual(overview["kpis"]["transaction_row_count"], 4)
        self.assertEqual(overview["kpis"]["unique_products"], 3)
        self.assertEqual(overview["kpis"]["unique_categories"], 3)
        self.assertEqual(overview["kpis"]["active_days"], 3)

        # Daily trend has 3 active dates (no zero-filling for 2025-01-03 etc.)
        daily = dashboard_sales_trend(granularity="daily", start_date=None, end_date=None, category=None, db=self.db)
        self.assertEqual([p["period"] for p in daily["points"]], ["2025-01-02", "2025-01-04", "2025-02-01"])
        self.assertEqual([p["total_quantity"] for p in daily["points"]], [8.0, 4.0, 8.0])

        monthly = dashboard_sales_trend(granularity="monthly", start_date=None, end_date=None, category=None, db=self.db)
        self.assertEqual([p["period"] for p in monthly["points"]], ["2025-01", "2025-02"])
        self.assertEqual([p["total_quantity"] for p in monthly["points"]], [12.0, 8.0])

        top = dashboard_top_products(limit=2, start_date=None, end_date=None, category=None, db=self.db)
        self.assertEqual(len(top["items"]), 2)
        self.assertEqual(top["items"][0]["product_name"], "LAPTOP A")
        self.assertEqual(top["items"][0]["total_quantity"], 9.0)

        # Empty Satuan on MOUSE B is normalized to "-"
        top_all = dashboard_top_products(limit=10, start_date=None, end_date=None, category=None, db=self.db)
        mouse = next(item for item in top_all["items"] if item["product_name"] == "MOUSE B")
        self.assertEqual(mouse["unit"], "-")

        cats = dashboard_category_distribution(start_date=None, end_date=None, category=None, db=self.db)
        self.assertEqual(cats["total_quantity"], 20.0)
        self.assertAlmostEqual(sum(item["percentage"] for item in cats["items"]), 100.0, places=6)

    def test_date_and_category_filters_and_invalid_range(self):
        self._seed_active_dataset()

        jan_only = dashboard_overview(
            start_date=date(2025, 1, 1),
            end_date=date(2025, 1, 31),
            category=None,
            db=self.db,
        )
        self.assertEqual(jan_only["kpis"]["total_quantity"], 12.0)
        self.assertEqual(jan_only["kpis"]["transaction_row_count"], 3)

        laptop_only = dashboard_overview(
            start_date=None,
            end_date=None,
            category="Notebook/Laptop",
            db=self.db,
        )
        self.assertEqual(laptop_only["kpis"]["total_quantity"], 9.0)
        self.assertEqual(laptop_only["kpis"]["unique_products"], 1)

        with self.assertRaises(HTTPException) as ctx:
            dashboard_overview(start_date=date(2025, 2, 1), end_date=date(2025, 1, 1), category=None, db=self.db)
        self.assertEqual(ctx.exception.status_code, 422)


@unittest.skipUnless(SOURCE_XLSX.is_file(), "clean_data_bismar_penjualan.xlsx not available")
class RealDatasetDashboardSmokeTests(unittest.TestCase):
    def test_real_bismar_dataset_dashboard_metrics(self):
        with zipfile.ZipFile(SOURCE_XLSX) as archive:
            ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
            ss = [
                "".join(t.text or "" for t in si.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"))
                for si in ET.fromstring(archive.read("xl/sharedStrings.xml")).findall("s:si", ns)
            ]
            sheet = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            rows = [
                [
                    None
                    if c.find("s:v", ns) is None
                    else (ss[int(c.find("s:v", ns).text or "0")] if c.attrib.get("t") == "s" else c.find("s:v", ns).text)
                    for c in row.findall("s:c", ns)
                ]
                for row in sheet.findall(".//s:sheetData/s:row", ns)
            ]
        df = pd.DataFrame(rows[1:], columns=rows[0])
        df["Tanggal"] = pd.to_datetime(df["Tanggal"].astype(float), unit="D", origin="1899-12-30").dt.strftime("%Y-%m-%d")
        csv_text = df.to_csv(index=False)

        with tempfile.TemporaryDirectory() as tmp:
            storage_dir = Path(tmp)
            engine = create_engine("sqlite:///:memory:")
            Base.metadata.create_all(bind=engine)
            SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
            db = SessionLocal()
            try:
                with patch("app.services.dataset_service.DEFAULT_STORAGE_DIR", storage_dir):
                    created = create_dataset_version(
                        db=db,
                        filename="clean_data_bismar_penjualan.csv",
                        csv_content=csv_text,
                        version_name="bismar-real",
                        storage_dir=storage_dir,
                    )
                    activate_dataset_version(db, created["id"])

                    overview = dashboard_overview(start_date=None, end_date=None, category=None, db=db)
                    self.assertTrue(overview["has_active_dataset"])
                    self.assertEqual(overview["kpis"]["total_quantity"], 12451.0)
                    self.assertEqual(overview["kpis"]["transaction_row_count"], 3068)
                    self.assertEqual(overview["kpis"]["unique_categories"], 9)
                    self.assertEqual(overview["kpis"]["active_days"], 267)

                    monthly = dashboard_sales_trend(granularity="monthly", start_date=None, end_date=None, category=None, db=db)
                    self.assertEqual(len(monthly["points"]), 11)
                    cats = dashboard_category_distribution(start_date=None, end_date=None, category=None, db=db)
                    self.assertEqual(len(cats["items"]), 9)
            finally:
                db.close()
                engine.dispose()
