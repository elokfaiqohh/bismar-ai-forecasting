import json
import math
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.services.model_loader import ARTIFACT_FILES, EXPECTED_FEATURES, ModelLoadError, ModelLoader


class FakeModel:
    def __init__(self, prediction=1.0):
        self.calls = 0
        self.prediction = prediction

    def predict(self, frame):
        self.calls += 1
        return [self.prediction]


class FakeScaler:
    def inverse_transform(self, values):
        return [[value[0] * 2] for value in values]


class FakeFrame:
    def __init__(self, rows, columns):
        self.rows = rows
        self.columns = columns


class FakeArray(list):
    def reshape(self, *shape):
        if shape == (-1, 1):
            return FakeArray([[item] for item in self])
        return FakeArray([item[0] if isinstance(item, list) else item for item in self])

    @property
    def size(self):
        return len(self)


class ModelLoaderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.artifacts = Path(self.temp.name)
        for filename in ARTIFACT_FILES:
            (self.artifacts / filename).write_bytes(b"test-only placeholder")
        (self.artifacts / "feature_columns.json").write_text(json.dumps(EXPECTED_FEATURES), encoding="utf-8")
        (self.artifacts / "model_metadata.json").write_text(json.dumps({"model": "XGBoost + Optuna", "target": "Target_Qty", "features": EXPECTED_FEATURES}), encoding="utf-8")
        self.model = FakeModel()
        self.scaler = FakeScaler()
        self.loads = []

        def deserialize(path):
            self.loads.append(path.name)
            return self.model if path.name.endswith("final.pkl") and path.name.startswith("xgboost") else self.scaler

        self.loader = ModelLoader(self.artifacts, deserialize)

    def tearDown(self):
        self.temp.cleanup()

    def test_loads_all_artifacts_once(self):
        self.loader.load()
        self.loader.load()
        self.assertTrue(self.loader.ready)
        self.assertEqual(len(self.loads), 2)
        self.assertEqual(self.loader.status()["feature_count"], 20)

    def test_missing_artifact_is_reported_without_exception(self):
        (self.artifacts / "scaler_target_final.pkl").unlink()
        self.loader.load()
        self.assertEqual(self.loader.status()["loading_status"], "not_available")
        self.assertFalse(self.loader.ready)

    def test_invalid_feature_count_fails_load(self):
        (self.artifacts / "feature_columns.json").write_text("[]", encoding="utf-8")
        self.loader.load()
        self.assertEqual(self.loader.status()["error"], "invalid_feature_count")

    def test_invalid_feature_order_fails_load(self):
        reversed_features = list(reversed(EXPECTED_FEATURES))
        (self.artifacts / "feature_columns.json").write_text(json.dumps(reversed_features), encoding="utf-8")
        self.loader.load()
        self.assertEqual(self.loader.status()["error"], "invalid_feature_order")

    def test_bad_model_and_scaler_interfaces_fail_load(self):
        for broken in (object(), SimpleNamespace(predict=lambda _x: [1])):
            loader = ModelLoader(self.artifacts, lambda _path, value=broken: value)
            loader.load()
            self.assertEqual(loader.status()["loading_status"], "error")

    def test_deserialization_failure_is_reported_safely(self):
        loader = ModelLoader(self.artifacts, lambda _path: (_ for _ in ()).throw(RuntimeError("private detail")))
        loader.load()
        self.assertEqual(loader.status()["error"], "artifact_load_failed")

    def test_prediction_validates_feature_values(self):
        self.loader.load()
        with self.assertRaisesRegex(ModelLoadError, "missing_features"):
            self.loader.predict({})
        with self.assertRaisesRegex(ModelLoadError, "unexpected_features"):
            self.loader.predict({**{name: 1 for name in EXPECTED_FEATURES}, "extra": 2})
        values = {name: 1 for name in EXPECTED_FEATURES}
        values[EXPECTED_FEATURES[0]] = "not numeric"
        with self.assertRaisesRegex(ModelLoadError, "non_numeric_feature"):
            self.loader.predict(values)
        values[EXPECTED_FEATURES[0]] = math.inf
        with self.assertRaisesRegex(ModelLoadError, "non_finite_feature"):
            self.loader.predict(values)

    def test_prediction_preserves_feature_order_and_inverts_target_scaler_only(self):
        captured = {}

        class OrderCheckingModel(FakeModel):
            def predict(self, frame):
                captured["columns"] = list(frame.columns)
                captured["rows"] = frame.rows
                return super().predict(frame)

        order_model = OrderCheckingModel(prediction=0.25)
        loader = ModelLoader(self.artifacts, lambda path: order_model if path.name.startswith("xgboost") else self.scaler)
        loader.load()
        pandas = SimpleNamespace(DataFrame=FakeFrame)
        numpy = SimpleNamespace(
            asarray=lambda value, dtype=None: FakeArray(value),
            isfinite=math.isfinite,
        )
        with patch.dict("sys.modules", {"pandas": pandas, "numpy": numpy}):
            result = loader.predict({name: index for index, name in enumerate(reversed(EXPECTED_FEATURES))})
        self.assertEqual(captured["columns"], EXPECTED_FEATURES)
        self.assertEqual(captured["rows"], [[float(19 - index) for index in range(20)]])
        # FakeScaler multiplies by 2; no expm1 should be applied.
        self.assertAlmostEqual(result, 0.5)
        self.assertEqual(order_model.calls, 1)

    def test_prediction_failure_is_sanitized(self):
        self.loader.load()
        self.model.predict = lambda _frame: (_ for _ in ()).throw(RuntimeError("private detail"))
        pandas = SimpleNamespace(DataFrame=FakeFrame)
        numpy = SimpleNamespace(asarray=lambda value, dtype=None: FakeArray(value))
        with patch.dict("sys.modules", {"pandas": pandas, "numpy": numpy}):
            with self.assertRaisesRegex(ModelLoadError, "inference_failed"):
                self.loader.predict({name: 1 for name in EXPECTED_FEATURES})


if __name__ == "__main__":
    unittest.main()
