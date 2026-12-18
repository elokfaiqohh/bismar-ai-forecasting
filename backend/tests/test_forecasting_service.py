import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.services.dataset_service import activate_dataset_version, create_dataset_version
from app.services.feature_engineering import build_feature_row, prepare_daily_history
from app.services.forecasting import (
    ForecastServiceError,
    generate_forecast_from_active_dataset,
    generate_future_dates,
    run_recursive_forecast,
)

CSV_HEADER = "Tanggal,Nama_Barang,Tipe_Transaksi,Kuantitas,Satuan,DayOfWeek,NamaHari,DayType,TxOrder,TotalPerDay,WaktuRatio,Waktu,Kategori\n"

def make_csv(rows):
    # rows: list of (date_str, qty)
    lines = [CSV_HEADER]
    for i,(d,q) in enumerate(rows, start=1):
        lines.append(f"{d},PROD A,PENJUALAN,{q},PCS,1,Senin,Weekday,{i},{q},1.0,Pagi,Kat\n")
    return "".join(lines)

# 8 obs, last is 2025-11-29 (Sat)
BASE_ROWS = [
    ("2025-11-20",10),("2025-11-21",20),("2025-11-22",30),("2025-11-24",40),
    ("2025-11-25",50),("2025-11-26",60),("2025-11-28",70),("2025-11-29",80),
]

class FakeModelLoader:
    ready = True
    def status(self):
        return {"model_name":"XGBoost + Optuna","model_type":"XGBRegressor","target":"Target_Qty","feature_count":20,"ready":True,"loading_status":"loaded","artifacts_available":True,"error":None}
    def predict(self, features):
        # deterministic: Lag1 + 1
        return float(features["Lag1"]) + 1.0

class NotReadyLoader(FakeModelLoader):
    ready = False
    def status(self):
        s = super().status(); s["ready"]=False; s["loading_status"]="not_available"; return s

class ForecastServiceTests(unittest.TestCase):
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
        self.db.close(); self.engine.dispose(); self.temp_dir.cleanup()

    def _seed(self, csv, name="user-ds", activate=True):
        created = create_dataset_version(db=self.db, filename="x.csv", csv_content=csv, version_name=name, storage_dir=self.storage_dir)
        if activate:
            activate_dataset_version(self.db, created["id"])
        return created

    def test_future_dates_skip_sunday(self):
        dates = generate_future_dates(date(2025,11,29), 3, "operating_days_mon_sat") # Sat
        self.assertEqual(dates, [date(2025,11,29), date(2025,12,1), date(2025,12,2)])
        dates2 = generate_future_dates(date(2025,11,28), 3, "operating_days_mon_sat") # Fri
        self.assertEqual(dates2, [date(2025,11,28), date(2025,11,29), date(2025,12,1)])

    def test_recursive_uses_previous_predictions(self):
        history_df = pd.DataFrame({"Tanggal": pd.date_range("2025-11-22", periods=7, freq="D"), "Target_Qty":[10,20,30,40,50,60,70]})
        steps = run_recursive_forecast(history_df, date(2025,11,29), 3, lambda f: float(f["Lag1"])+1.0, "operating_days_mon_sat")
        self.assertEqual([s.predicted_qty for s in steps], [71.0,72.0,73.0])
        self.assertEqual(steps[1].features["Lag1"], 71.0)
        self.assertEqual(steps[2].features["Lag1"], 72.0)

    def test_demo_dataset_allowed_and_labeled(self):
        demo_csv = make_csv(BASE_ROWS)
        created = create_dataset_version(db=self.db, filename="demo.csv", csv_content=demo_csv, version_name="BismarAI Demo Dataset", storage_dir=self.storage_dir, is_demo=True, dataset_type="demo")
        activate_dataset_version(self.db, created["id"])
        res = generate_forecast_from_active_dataset(self.db, FakeModelLoader(), horizon=7, storage_dir=self.storage_dir)
        self.assertEqual(res["status"], "success")
        self.assertTrue(res["dataset_is_demo"])
        self.assertEqual(res["dataset_type"], "demo")
        self.assertEqual(res["forecast_mode"], "demo")
        self.assertEqual(len(res["forecast"]), 7)
        self.assertEqual(res["forecast"][0]["date"], "2025-12-01") # after Sat skips Sun
        self.assertTrue(any("sintetis" in n.lower() for n in res["notes"]))

    def test_model_not_ready(self):
        self._seed(make_csv(BASE_ROWS))
        with self.assertRaises(ForecastServiceError) as ctx:
            generate_forecast_from_active_dataset(self.db, NotReadyLoader(), horizon=7, storage_dir=self.storage_dir)
        self.assertEqual(ctx.exception.status_code, 503)

    def test_no_active_dataset(self):
        with self.assertRaises(ForecastServiceError) as ctx:
            generate_forecast_from_active_dataset(self.db, FakeModelLoader(), horizon=7, storage_dir=self.storage_dir)
        self.assertEqual(ctx.exception.status_code, 404)

    def test_insufficient_history_rejected(self):
        rows = BASE_ROWS[:5]
        self._seed(make_csv(rows))
        with self.assertRaises(ForecastServiceError) as ctx:
            generate_forecast_from_active_dataset(self.db, FakeModelLoader(), horizon=7, storage_dir=self.storage_dir)
        self.assertEqual(ctx.exception.code, "insufficient_history")

    def test_forecast_success_persists_and_shape(self):
        self._seed(make_csv(BASE_ROWS), name="real-user")
        res = generate_forecast_from_active_dataset(self.db, FakeModelLoader(), horizon=7, storage_dir=self.storage_dir)
        self.assertEqual(res["status"], "success")
        self.assertEqual(res["cadence"], "operating_days_mon_sat")
        self.assertEqual(res["horizon_unit"], "operating_days")
        self.assertEqual(len(res["forecast"]), 7)
        # last history date is 2025-11-29 (Sat) -> next is Mon 2025-12-01
        self.assertEqual(res["forecast"][0]["date"], "2025-12-01")
        self.assertEqual(res["forecast"][0]["day_name"], "Senin")
        self.assertTrue(all(p["is_operating_day"] for p in res["forecast"]))
        self.assertTrue(all(p["date"] != "2025-12-07" for p in res["forecast"])) # Sunday skipped
        self.assertIsNotNone(res["forecast_id"])
        # recursive: last actual is 80 => 81,82,83,...
        self.assertAlmostEqual(res["forecast"][0]["predicted_quantity"], 81.0)
        self.assertAlmostEqual(res["forecast"][1]["predicted_quantity"], 82.0)
        self.assertFalse(res["dataset_is_demo"])
        self.assertEqual(res["dataset_type"], "user")
        self.assertEqual(res["forecast_mode"], "production")

    def test_negative_prediction_clipped(self):
        class NegLoader(FakeModelLoader):
            def predict(self, features): return -5.0
        self._seed(make_csv(BASE_ROWS), name="real2")
        res = generate_forecast_from_active_dataset(self.db, NegLoader(), horizon=3, storage_dir=self.storage_dir)
        self.assertTrue(all(p["predicted_quantity"] == 0.0 for p in res["forecast"]))

    def test_nonfinite_prediction_rejected(self):
        class NanLoader(FakeModelLoader):
            def predict(self, features): return float('nan')
        self._seed(make_csv(BASE_ROWS), name="real3")
        with self.assertRaises(ForecastServiceError) as ctx:
            generate_forecast_from_active_dataset(self.db, NanLoader(), horizon=2, storage_dir=self.storage_dir)
        self.assertEqual(ctx.exception.code, "non_finite_prediction")

    def test_demo_invalid_or_insufficient_still_rejected(self):
        # invalid (missing required cols)
        bad = "A,B\n1,2\n"
        from app.services.dataset_service import DatasetValidationError
        with self.assertRaises(DatasetValidationError):
            create_dataset_version(db=self.db, filename="demo.csv", csv_content=bad, version_name="BismarAI Demo Dataset", storage_dir=self.storage_dir, is_demo=True, dataset_type="demo")

        # insufficient history but valid demo-shaped dataset
        demo_csv = make_csv(BASE_ROWS[:5])
        created = create_dataset_version(db=self.db, filename="demo2.csv", csv_content=demo_csv, version_name="BismarAI Demo Dataset2", storage_dir=self.storage_dir, is_demo=True, dataset_type="demo")
        activate_dataset_version(self.db, created["id"])
        with self.assertRaises(ForecastServiceError) as ctx:
            generate_forecast_from_active_dataset(self.db, FakeModelLoader(), horizon=7, storage_dir=self.storage_dir)
        self.assertEqual(ctx.exception.code, "insufficient_history")

if __name__ == "__main__":
    unittest.main()
