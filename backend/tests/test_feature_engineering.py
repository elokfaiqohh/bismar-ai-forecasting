import json
import math
import statistics
import unittest
import xml.etree.ElementTree as ET
import zipfile
from datetime import date
from pathlib import Path

import pandas as pd

from app.services.feature_engineering import (
    FEATURE_COLUMNS,
    FeatureEngineeringError,
    analyze_observation_cadence,
    build_calendar_features,
    build_feature_row,
    build_lag_and_rolling_features,
    build_modeling_frame,
)
from app.services.forecasting import (
    ForecastUnavailableError,
    generate_future_dates,
    run_recursive_forecast,
)
from app.services.model_loader import ModelLoader

REPO_ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS_DIR = REPO_ROOT / "bismar_ai_model"
SOURCE_XLSX = REPO_ROOT / "clean_data_bismar_penjualan.xlsx"


def _load_daily_from_source_xlsx(path: Path) -> pd.DataFrame:
    with zipfile.ZipFile(path) as archive:
        ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in archive.namelist():
            root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            for si in root.findall("s:si", ns):
                shared_strings.append(
                    "".join(
                        t.text or ""
                        for t in si.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")
                    )
                )
        sheet = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        rows: list[list[str | None]] = []
        for row in sheet.findall(".//s:sheetData/s:row", ns):
            vals: list[str | None] = []
            for cell in row.findall("s:c", ns):
                cell_type = cell.attrib.get("t")
                val_node = cell.find("s:v", ns)
                if val_node is None:
                    vals.append(None)
                elif cell_type == "s":
                    vals.append(shared_strings[int(val_node.text or "0")])
                else:
                    vals.append(val_node.text)
            rows.append(vals)

    df_raw = pd.DataFrame(rows[1:], columns=rows[0])
    df_raw["Tanggal"] = pd.to_datetime(
        df_raw["Tanggal"].astype(float), unit="D", origin="1899-12-30"
    ).dt.normalize()
    df_raw["Kuantitas"] = pd.to_numeric(df_raw["Kuantitas"], errors="coerce")
    return (
        df_raw.groupby("Tanggal", as_index=False)["Kuantitas"]
        .sum()
        .rename(columns={"Kuantitas": "Target_Qty"})
        .sort_values("Tanggal")
        .reset_index(drop=True)
    )


class FeatureEngineeringUnitTests(unittest.TestCase):
    def test_calendar_features_match_iso_week_and_cyclical_formulas(self):
        feats = build_calendar_features(date(2025, 1, 10))
        self.assertEqual(feats["HariMinggu"], 4)  # Friday
        self.assertEqual(feats["MingguTahun"], 2)  # ISO week 2
        self.assertEqual(feats["Bulan"], 1)
        self.assertEqual(feats["HariTahun"], 10)
        self.assertAlmostEqual(feats["HariMinggu_sin"], math.sin(2 * math.pi * 4 / 7))
        self.assertAlmostEqual(feats["HariMinggu_cos"], math.cos(2 * math.pi * 4 / 7))
        self.assertAlmostEqual(feats["MingguTahun_sin"], math.sin(2 * math.pi * 2 / 52))
        self.assertAlmostEqual(feats["Bulan_cos"], math.cos(2 * math.pi * 1 / 12))
        self.assertAlmostEqual(feats["HariTahun_sin"], math.sin(2 * math.pi * 10 / 365))

    def test_lag_and_rolling_features_use_sample_std(self):
        history = [11.0, 488.0, 9.0, 13.0, 31.0, 2.0, 9.0]
        feats = build_lag_and_rolling_features(history)
        self.assertEqual(feats["Lag1"], 9.0)
        self.assertEqual(feats["Lag2"], 2.0)
        self.assertEqual(feats["Lag3"], 31.0)
        self.assertEqual(feats["Lag7"], 11.0)
        self.assertAlmostEqual(feats["Rolling3_mean"], 14.0)
        self.assertAlmostEqual(feats["Rolling3_std"], statistics.stdev([31.0, 2.0, 9.0]))
        self.assertAlmostEqual(feats["Rolling7_mean"], sum(history) / 7.0)
        self.assertAlmostEqual(feats["Rolling7_std"], statistics.stdev(history))

    def test_feature_order_matches_feature_columns_json(self):
        expected = json.loads((ARTIFACTS_DIR / "feature_columns.json").read_text(encoding="utf-8"))
        self.assertEqual(list(FEATURE_COLUMNS), expected)

        history_df = pd.DataFrame(
            {
                "Tanggal": pd.date_range("2025-01-02", periods=7, freq="D"),
                "Target_Qty": [10.0, 12.0, 14.0, 16.0, 18.0, 20.0, 22.0],
            }
        )
        row = build_feature_row(date(2025, 1, 9), history_df)
        self.assertEqual(list(row.keys()), expected)

    def test_insufficient_history_and_date_validation(self):
        short_df = pd.DataFrame(
            {
                "Tanggal": pd.date_range("2025-01-02", periods=6, freq="D"),
                "Target_Qty": [10, 12, 14, 16, 18, 20],
            }
        )
        with self.assertRaisesRegex(FeatureEngineeringError, "insufficient_history"):
            build_feature_row(date(2025, 1, 8), short_df)

        dup_df = pd.DataFrame(
            {
                "Tanggal": ["2025-01-02"] * 7,
                "Target_Qty": [10] * 7,
            }
        )
        with self.assertRaisesRegex(FeatureEngineeringError, "duplicate_dates"):
            build_feature_row(date(2025, 1, 10), dup_df)

        valid_df = pd.DataFrame(
            {
                "Tanggal": pd.date_range("2025-01-02", periods=7, freq="D"),
                "Target_Qty": [10, 12, 14, 16, 18, 20, 22],
            }
        )
        with self.assertRaisesRegex(FeatureEngineeringError, "target_date_not_after_history"):
            build_feature_row(date(2025, 1, 8), valid_df)

    def test_missing_dates_in_history_use_observation_order_like_notebook(self):
        # Gap between 2025-01-04 and 2025-01-06 (Sunday skipped)
        history_df = pd.DataFrame(
            {
                "Tanggal": [
                    "2025-01-02",
                    "2025-01-03",
                    "2025-01-04",
                    "2025-01-06",
                    "2025-01-07",
                    "2025-01-08",
                    "2025-01-09",
                ],
                "Target_Qty": [11.0, 488.0, 9.0, 13.0, 31.0, 2.0, 9.0],
            }
        )
        row = build_feature_row(date(2025, 1, 10), history_df)
        self.assertEqual(row["Lag1"], 9.0)
        self.assertEqual(row["Lag7"], 11.0)
        self.assertAlmostEqual(row["Rolling7_mean"], sum([11.0, 488.0, 9.0, 13.0, 31.0, 2.0, 9.0]) / 7.0)


class ForecastingReadinessTests(unittest.TestCase):
    def test_recursive_forecast_remains_blocked_when_cadence_unresolved(self):
        history_df = pd.DataFrame(
            {
                "Tanggal": pd.date_range("2025-01-02", periods=7, freq="D"),
                "Target_Qty": [10.0, 12.0, 14.0, 16.0, 18.0, 20.0, 22.0],
            }
        )
        with self.assertRaisesRegex(ForecastUnavailableError, "observation_cadence_unresolved"):
            run_recursive_forecast(
                history_df=history_df,
                start_date=date(2025, 1, 9),
                horizon=3,
                predict_fn=lambda _f: 15.0,
                cadence="unresolved",
            )

    def test_recursive_forecast_updates_lags_and_skips_sundays_when_mon_sat_selected(self):
        history_df = pd.DataFrame(
            {
                "Tanggal": pd.date_range("2025-11-22", periods=7, freq="D"),
                "Target_Qty": [10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0],
            }
        )
        # 2025-11-29 is Saturday; 2025-11-30 is Sunday (skipped) -> 2025-12-01 Monday
        dates = generate_future_dates(date(2025, 11, 29), horizon=3, cadence="operating_days_mon_sat")
        self.assertEqual(dates, [date(2025, 11, 29), date(2025, 12, 1), date(2025, 12, 2)])

        steps = run_recursive_forecast(
            history_df=history_df,
            start_date=date(2025, 11, 29),
            horizon=3,
            predict_fn=lambda feats: float(feats["Lag1"]) + 1.0,
            cadence="operating_days_mon_sat",
        )
        self.assertEqual([s.predicted_qty for s in steps], [71.0, 72.0, 73.0])
        self.assertEqual(steps[1].features["Lag1"], 71.0)
        self.assertEqual(steps[2].features["Lag1"], 72.0)


@unittest.skipUnless(SOURCE_XLSX.is_file(), "clean_data_bismar_penjualan.xlsx not available")
class RealDatasetFeatureEngineeringIntegrationTests(unittest.TestCase):
    def test_modeling_frame_and_cadence_match_notebook_and_model_loader(self):
        daily_df = _load_daily_from_source_xlsx(SOURCE_XLSX)
        df_model = build_modeling_frame(daily_df)
        self.assertEqual(len(df_model), 260)
        self.assertEqual(df_model["Tanggal"].min().date().isoformat(), "2025-01-10")
        self.assertEqual(df_model["Tanggal"].max().date().isoformat(), "2025-11-29")

        cadence = analyze_observation_cadence(daily_df)
        self.assertEqual(cadence["total_calendar_days"], 332)
        self.assertEqual(cadence["transaction_days"], 267)
        self.assertEqual(cadence["missing_calendar_days"], 65)
        self.assertEqual(cadence["missing_by_dayofweek"][6], 47)  # All 47 Sundays missing

        # Verify build_feature_row matches df_model row 0 and triggers exact ModelLoader prediction
        history_before_first = daily_df.iloc[:7]
        first_features = build_feature_row(date(2025, 1, 10), history_before_first)
        for col in FEATURE_COLUMNS:
            self.assertAlmostEqual(float(first_features[col]), float(df_model.iloc[0][col]), places=10, msg=col)

        loader = ModelLoader(ARTIFACTS_DIR)
        loader.load()
        self.assertTrue(loader.ready, loader.status()["error"])
        pred = loader.predict(first_features)
        self.assertAlmostEqual(pred, 40.129356, places=4)
