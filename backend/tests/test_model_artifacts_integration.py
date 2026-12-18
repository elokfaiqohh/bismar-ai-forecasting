import math
import unittest
from pathlib import Path

from types import SimpleNamespace

from app.api.model_routes import forecast, predict
from app.schemas.model import ForecastRequest, PredictionRequest
from app.services.model_loader import EXPECTED_FEATURES, ModelLoader

ARTIFACTS_DIR = Path(__file__).resolve().parents[2] / "bismar_ai_model"

# Baris fitur nyata dari dataset modeling (clean_data_bismar_penjualan.xlsx -> df_model, 260 baris)
REAL_SAMPLE_ROWS = [
    (
        "2025-01-10",
        12.0,
        {
            "HariMinggu": 4,
            "MingguTahun": 2,
            "Bulan": 1,
            "HariTahun": 10,
            "HariMinggu_sin": -0.433883739117558,
            "HariMinggu_cos": -0.9009688679024191,
            "MingguTahun_sin": 0.23931566428755774,
            "MingguTahun_cos": 0.970941817426052,
            "Bulan_sin": 0.49999999999999994,
            "Bulan_cos": 0.8660254037844387,
            "HariTahun_sin": 0.1712931441814776,
            "HariTahun_cos": 0.9852201067560606,
            "Lag1": 9.0,
            "Lag2": 2.0,
            "Lag3": 31.0,
            "Lag7": 11.0,
            "Rolling3_mean": 14.0,
            "Rolling3_std": 15.132745950421063,
            "Rolling7_mean": 80.57142857142857,
            "Rolling7_std": 170.3710236932493,
        },
        40.129356,
    ),
    (
        "2025-11-04",
        744.0,
        {
            "HariMinggu": 1,
            "MingguTahun": 45,
            "Bulan": 11,
            "HariTahun": 308,
            "HariMinggu_sin": 0.7818314824680298,
            "HariMinggu_cos": 0.6234898018587336,
            "MingguTahun_sin": -0.7485107481711011,
            "MingguTahun_cos": 0.6631226582407952,
            "Bulan_sin": -0.5000000000000004,
            "Bulan_cos": 0.8660254037844384,
            "HariTahun_sin": -0.8311706263658079,
            "HariTahun_cos": 0.5560174366570446,
            "Lag1": 1.0,
            "Lag2": 4.0,
            "Lag3": 5.0,
            "Lag7": 111.0,
            "Rolling3_mean": 3.3333333333333335,
            "Rolling3_std": 2.0816659994662507,
            "Rolling7_mean": 21.0,
            "Rolling7_std": 39.8538998509977,
        },
        289.897369,
    ),
    (
        "2025-11-29",
        384.0,
        {
            "HariMinggu": 5,
            "MingguTahun": 48,
            "Bulan": 11,
            "HariTahun": 333,
            "HariMinggu_sin": -0.9749279121818236,
            "HariMinggu_cos": -0.2225209339563146,
            "MingguTahun_sin": -0.4647231720437684,
            "MingguTahun_cos": 0.88545602565321,
            "Bulan_sin": -0.5000000000000004,
            "Bulan_cos": 0.8660254037844384,
            "HariTahun_sin": -0.5234156073655503,
            "HariTahun_cos": 0.8520775211013093,
            "Lag1": 35.0,
            "Lag2": 397.0,
            "Lag3": 44.0,
            "Lag7": 14.0,
            "Rolling3_mean": 158.66666666666666,
            "Rolling3_std": 206.4517699932197,
            "Rolling7_mean": 118.14285714285714,
            "Rolling7_std": 136.53257068239392,
        },
        237.837784,
    ),
]


class RealModelArtifactIntegrationTests(unittest.TestCase):
    def test_real_scaler_matches_unlogged_target_distribution(self):
        loader = ModelLoader(ARTIFACTS_DIR)
        loader.load()
        self.assertTrue(loader.ready, loader.status()["error"])
        self.assertEqual(loader._scaler.n_samples_seen_, 260)
        self.assertAlmostEqual(float(loader._scaler.data_min_[0]), 1.0, places=6)
        self.assertAlmostEqual(float(loader._scaler.data_max_[0]), 744.0, places=6)

    def test_real_artifacts_predict_realistic_target_qty_on_actual_rows(self):
        loader = ModelLoader(ARTIFACTS_DIR)
        loader.load()
        status = loader.status()
        self.assertTrue(status["artifacts_available"])
        self.assertTrue(status["ready"], status["error"])
        self.assertEqual(status["loading_status"], "loaded")
        self.assertEqual(status["feature_count"], 20)

        for tanggal, _actual_qty, features, expected_pred in REAL_SAMPLE_ROWS:
            self.assertEqual(set(features), set(EXPECTED_FEATURES), tanggal)
            prediction = loader.predict(features)
            self.assertIsInstance(prediction, float)
            self.assertTrue(math.isfinite(prediction))
            self.assertGreaterEqual(prediction, 1.0, tanggal)
            self.assertLessEqual(prediction, 744.0, tanggal)
            self.assertAlmostEqual(prediction, expected_pred, places=4, msg=tanggal)

    def test_predict_route_returns_realistic_quantity(self):
        loader = ModelLoader(ARTIFACTS_DIR)
        loader.load()
        self.assertTrue(loader.ready, loader.status()["error"])
        fake_request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(model_loader=loader)))

        _, _, features, expected_pred = REAL_SAMPLE_ROWS[0]
        body = predict(PredictionRequest(features=features), fake_request)
        self.assertEqual(body["model"], "XGBoost + Optuna")
        self.assertEqual(body["target"], "Target_Qty")
        self.assertEqual(body["unit"], "quantity")
        self.assertAlmostEqual(body["prediction"], expected_pred, places=4)
