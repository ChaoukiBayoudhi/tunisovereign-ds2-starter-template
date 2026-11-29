import unittest

import numpy as np

from backend.tunisovereign_core.ml_anomaly import (
    TunisianTelemetryAnomalyEngine,
)


class ForecastTests(unittest.TestCase):
    def test_forecast_returns_mean_of_latest_values(self):
        result = TunisianTelemetryAnomalyEngine.forecast_next_value(
            [1, 2, 3, 4],
            window=3,
        )

        self.assertEqual(result, 3.0)

    def test_forecast_rejects_insufficient_values(self):
        with self.assertRaises(ValueError):
            TunisianTelemetryAnomalyEngine.forecast_next_value(
                [1, 2],
                window=3,
            )

    def test_forecast_rejects_non_finite_values(self):
        with self.assertRaises(ValueError):
            TunisianTelemetryAnomalyEngine.forecast_next_value(
                [1, np.nan, 3],
                window=3,
            )


class RollingZScoreTests(unittest.TestCase):
    def test_rolling_z_score_flags_outlier(self):
        values = [0] * 8 + [10]

        flags = TunisianTelemetryAnomalyEngine.rolling_z_score_flags(
            values,
            window=8,
            min_periods=8,
        )

        self.assertTrue(flags[-1])


class SyntheticBenchmarkTests(unittest.TestCase):
    def test_benchmark_reports_detection_metrics(self):
        engine = TunisianTelemetryAnomalyEngine()
        result = engine.fit_and_evaluate_synthetic_benchmark(
            n_samples=100,
        )

        self.assertEqual(result["samples"], 100)
        self.assertEqual(result["injected_anomalies"], 40)

        for detector in (
            "isolation_forest",
            "rolling_z_score",
            "combined",
        ):
            self.assertIn("precision", result[detector])
            self.assertIn("recall", result[detector])
            self.assertIn("f1_score", result[detector])


if __name__ == "__main__":
    unittest.main()