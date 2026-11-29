import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.metrics import precision_score, recall_score, f1_score


class TunisianTelemetryAnomalyEngine:
    '''
    Dual ML Anomaly Detector (IsolationForest + Rolling Z-Score)
    with a reproducible Precision / Recall / F1-Score evaluation harness.
    '''

    def __init__(
        self,
        contamination: float = 0.08,
        random_state: int = 42,
        rolling_window: int = 24,
        z_score_threshold: float = 3.0,
    ):
        self.model = IsolationForest(
            n_estimators=150,
            contamination=contamination,
            random_state=random_state,
        )

        if rolling_window < 2:
            raise ValueError("rolling_window must be at least 2")
        if z_score_threshold <= 0:
            raise ValueError("z_score_threshold must be positive")

        self.rolling_window = rolling_window
        self.z_score_threshold = z_score_threshold

    @staticmethod
    def rolling_z_score_flags(
        values: np.ndarray,
        window: int = 24,
        threshold: float = 3.0,
        min_periods: int = 8,
    ) -> np.ndarray:
        """Flag points whose value is unusual against the preceding rolling window.

        The current point is excluded from its baseline so an anomaly cannot
        dilute its own score. Initial values without enough history are unflagged.
        """
        series = np.asarray(values, dtype=float)

        if series.ndim != 1:
            raise ValueError("values must be a one-dimensional series")
        if window < 2:
            raise ValueError("window must be at least 2")
        if threshold <= 0:
            raise ValueError("threshold must be positive")
        if min_periods < 2 or min_periods > window:
            raise ValueError("min_periods must be between 2 and window")

        flags = np.zeros(series.size, dtype=bool)

        for index, value in enumerate(series):
            history = series[max(0, index - window):index]

            if history.size < min_periods:
                continue

            mean = float(np.mean(history))
            std_dev = float(np.std(history))

            if std_dev == 0.0:
                flags[index] = value != mean
            else:
                flags[index] = abs(value - mean) / std_dev >= threshold

        return flags

    @staticmethod
    def _metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
        return {
            "detected_anomalies": int(y_pred.sum()),
            "precision": round(
                float(precision_score(y_true, y_pred, zero_division=0)), 4
            ),
            "recall": round(
                float(recall_score(y_true, y_pred, zero_division=0)), 4
            ),
            "f1_score": round(
                float(f1_score(y_true, y_pred, zero_division=0)), 4
            ),
        }

    def fit_and_evaluate_synthetic_benchmark(
        self,
        n_samples: int = 500,
    ) -> dict:
        if n_samples <= 40:
            raise ValueError(
                "n_samples must be greater than 40 to inject the benchmark anomalies"
            )

        rng = np.random.default_rng(42)
        hours = np.linspace(0, 72, n_samples)

        # Normal diurnal Tunisian semi-arid pattern:
        # moisture (%), temperature (C), flow (L/min)
        moisture = (
            58.0
            + 6.0 * np.sin(2 * np.pi * hours / 24.0)
            + rng.normal(0, 1.8, n_samples)
        )
        temp = (
            26.0
            - 5.0 * np.cos(2 * np.pi * hours / 24.0)
            + rng.normal(0, 1.1, n_samples)
        )
        flow = (
            120.0
            + 15.0 * np.sin(2 * np.pi * hours / 12.0)
            + rng.normal(0, 4.0, n_samples)
        )

        y_true = np.zeros(n_samples, dtype=int)

        # Inject 40 true anomalies:
        # pipe burst drops, Sirocco heat spikes, unauthorized pumping
        anomaly_indices = rng.choice(n_samples, size=40, replace=False)

        for idx in anomaly_indices:
            y_true[idx] = 1
            moisture[idx] -= rng.uniform(18.0, 28.0)
            temp[idx] += rng.uniform(8.0, 14.0)
            flow[idx] += rng.uniform(55.0, 95.0)

        X = np.column_stack([moisture, temp, flow])

        isolation_forest_predictions = self.model.fit_predict(X) == -1

        rolling_predictions = np.column_stack([
            self.rolling_z_score_flags(
                X[:, column],
                window=self.rolling_window,
                threshold=self.z_score_threshold,
                min_periods=min(8, self.rolling_window),
            )
            for column in range(X.shape[1])
        ]).any(axis=1)

        combined_predictions = (
            isolation_forest_predictions | rolling_predictions
        )

        isolation_forest_metrics = self._metrics(
            y_true,
            isolation_forest_predictions,
        )
        rolling_metrics = self._metrics(
            y_true,
            rolling_predictions,
        )
        combined_metrics = self._metrics(
            y_true,
            combined_predictions,
        )

        return {
            "samples": n_samples,
            "injected_anomalies": int(y_true.sum()),
            "detected_anomalies": combined_metrics["detected_anomalies"],
            "precision": combined_metrics["precision"],
            "recall": combined_metrics["recall"],
            "f1_score": combined_metrics["f1_score"],
            "isolation_forest": isolation_forest_metrics,
            "rolling_z_score": rolling_metrics,
            "combined": combined_metrics,
            "rolling_window": self.rolling_window,
            "z_score_threshold": self.z_score_threshold,
        }

    @staticmethod
    def forecast_next_value(
        values: np.ndarray,
        window: int = 24,
    ) -> float:
        """Forecast the next value using the mean of the latest observations."""
        series = np.asarray(values, dtype=float)

        if series.ndim != 1:
            raise ValueError("values must be a one-dimensional series")
        if window < 1:
            raise ValueError("window must be at least 1")
        if series.size < window:
            raise ValueError(
                "values must contain at least window observations"
            )
        if not np.isfinite(series).all():
            raise ValueError("values must contain only finite numbers")

        return float(np.mean(series[-window:]))


if __name__ == "__main__":
    engine = TunisianTelemetryAnomalyEngine()
    metrics = engine.fit_and_evaluate_synthetic_benchmark()
    print("ML Anomaly Evaluation Metrics:", metrics)