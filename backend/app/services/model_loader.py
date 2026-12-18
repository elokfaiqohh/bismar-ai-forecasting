"""Safe, one-time loader for the packaged forecasting model."""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path
from threading import Lock
from typing import Any, Callable

logger = logging.getLogger(__name__)

EXPECTED_FEATURES = [
    "HariMinggu", "MingguTahun", "Bulan", "HariTahun",
    "HariMinggu_sin", "HariMinggu_cos", "MingguTahun_sin", "MingguTahun_cos",
    "Bulan_sin", "Bulan_cos", "HariTahun_sin", "HariTahun_cos",
    "Lag1", "Lag2", "Lag3", "Lag7", "Rolling3_mean", "Rolling3_std",
    "Rolling7_mean", "Rolling7_std",
]
ARTIFACT_FILES = (
    "xgboost_optuna_final.pkl",
    "scaler_target_final.pkl",
    "feature_columns.json",
    "model_metadata.json",
)


class ModelLoadError(Exception):
    """Raised internally when an artifact is missing or incompatible."""


class ModelLoader:
    def __init__(
        self,
        artifacts_dir: Path,
        deserializer: Callable[[Path], Any] | None = None,
    ) -> None:
        self.artifacts_dir = Path(artifacts_dir)
        self._deserializer = deserializer
        self._lock = Lock()
        self._state = "not_loaded"
        self._error_code: str | None = None
        self._model: Any = None
        self._scaler: Any = None
        self._features: list[str] = []
        self._metadata: dict[str, Any] = {}

    @property
    def artifacts_available(self) -> bool:
        return all((self.artifacts_dir / name).is_file() for name in ARTIFACT_FILES)

    @property
    def ready(self) -> bool:
        return self._state == "loaded"

    def status(self) -> dict[str, Any]:
        metadata = self._metadata
        return {
            "loading_status": self._state,
            "model_name": metadata.get("model", "XGBoost + Optuna"),
            "model_type": "XGBRegressor",
            "target": metadata.get("target", "Target_Qty"),
            "feature_count": len(self._features) if self._features else 20,
            "artifacts_available": self.artifacts_available,
            "ready": self.ready,
            "error": self._error_code,
            "forecast_ready": self.ready,
            "forecast_cadence": "operating_days_mon_sat",
            "forecast_horizon_unit": "operating_days",
        }

    def load(self) -> None:
        """Load once; failures are recorded safely and do not break API startup."""
        with self._lock:
            if self._state == "loaded":
                return
            self._state = "loading"
            self._error_code = None
            try:
                missing = [name for name in ARTIFACT_FILES if not (self.artifacts_dir / name).is_file()]
                if missing:
                    self._state = "not_available"
                    self._error_code = "missing_artifacts"
                    return

                feature_columns = json.loads((self.artifacts_dir / "feature_columns.json").read_text(encoding="utf-8"))
                metadata = json.loads((self.artifacts_dir / "model_metadata.json").read_text(encoding="utf-8"))
                if not isinstance(feature_columns, list) or len(feature_columns) != 20:
                    raise ModelLoadError("invalid_feature_count")
                if feature_columns != EXPECTED_FEATURES or metadata.get("features") != EXPECTED_FEATURES:
                    raise ModelLoadError("invalid_feature_order")
                if metadata.get("target") != "Target_Qty":
                    raise ModelLoadError("invalid_target_metadata")

                deserialize = self._deserializer
                if deserialize is None:
                    import joblib

                    deserialize = joblib.load
                model = deserialize(self.artifacts_dir / "xgboost_optuna_final.pkl")
                scaler = deserialize(self.artifacts_dir / "scaler_target_final.pkl")
                if not callable(getattr(model, "predict", None)):
                    raise ModelLoadError("invalid_model_interface")
                if not callable(getattr(scaler, "inverse_transform", None)):
                    raise ModelLoadError("invalid_scaler_interface")

                self._model = model
                self._scaler = scaler
                self._features = feature_columns
                self._metadata = metadata
                self._state = "loaded"
            except ModelLoadError as exc:
                self._state = "error"
                self._error_code = str(exc)
            except Exception:
                logger.exception("Model artifact loading failed")
                self._state = "error"
                self._error_code = "artifact_load_failed"

    def predict(self, features: dict[str, Any]) -> float:
        if not self.ready:
            raise ModelLoadError("model_not_ready")
        missing = [name for name in self._features if name not in features]
        extra = [name for name in features if name not in self._features]
        if missing:
            raise ModelLoadError("missing_features:" + ",".join(missing))
        if extra:
            raise ModelLoadError("unexpected_features:" + ",".join(extra))

        ordered: list[float] = []
        for name in self._features:
            value = features[name]
            if isinstance(value, bool):
                raise ModelLoadError("non_numeric_feature:" + name)
            try:
                number = float(value)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ModelLoadError("non_numeric_feature:" + name) from exc
            if not math.isfinite(number):
                raise ModelLoadError("non_finite_feature:" + name)
            ordered.append(number)

        try:
            import pandas as pd
            import numpy as np

            frame = pd.DataFrame([ordered], columns=self._features)
            scaled_prediction = np.asarray(self._model.predict(frame), dtype=float).reshape(-1, 1)
            # scaler_target_final.pkl was fit directly on Target_Qty (data_min_=1, data_max_=744, n=260)
            # without log1p, so only MinMaxScaler.inverse_transform is required here.
            quantity = np.asarray(self._scaler.inverse_transform(scaled_prediction), dtype=float).reshape(-1)
            if quantity.size != 1 or not np.isfinite(quantity[0]):
                raise ModelLoadError("invalid_prediction_output")
            return float(quantity[0])
        except ModelLoadError:
            raise
        except Exception as exc:
            logger.exception("Model inference failed")
            raise ModelLoadError("inference_failed") from exc
