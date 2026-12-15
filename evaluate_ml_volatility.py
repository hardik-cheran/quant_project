
import numpy as np
import pandas as pd

from sklearn.ensemble import RandomForestRegressor
from sklearn.dummy import DummyRegressor
from sklearn.metrics import (
    mean_squared_error,
    mean_absolute_error,
    r2_score
)

from ml_volatility import create_volatility_dataset


def run_experiment(seed):

    rng = np.random.default_rng(seed)

    # Generate a market with a sudden volatility change
    returns = np.concatenate([
        rng.normal(0, 0.005, 250),
        rng.normal(0, 0.020, 250)
    ])

    prices = 100 * np.exp(
        np.cumsum(np.concatenate([[0], returns]))
    )

    dataset = create_volatility_dataset(prices, window=20)

    X = dataset.drop(columns=["target_volatility"])
    y = dataset["target_volatility"]

    # Chronological 80/20 split
    split = int(len(dataset) * 0.8)

    X_train = X.iloc[:split]
    X_test = X.iloc[split:]

    y_train = y.iloc[:split]
    y_test = y.iloc[split:]

    # Random Forest
    model = RandomForestRegressor(
        n_estimators=300,
        max_depth=5,
        min_samples_leaf=5,
        random_state=seed,
        n_jobs=-1
    )

    model.fit(X_train, y_train)
    predictions = model.predict(X_test)

    # Baseline
    baseline = DummyRegressor(strategy="mean")
    baseline.fit(X_train, y_train)

    baseline_predictions = baseline.predict(X_test)

    return {
        "seed": seed,
        "RF_MSE": mean_squared_error(y_test, predictions),
        "RF_MAE": mean_absolute_error(y_test, predictions),
        "RF_R2": r2_score(y_test, predictions),
        "Baseline_MSE": mean_squared_error(
            y_test, baseline_predictions
        ),
        "Baseline_MAE": mean_absolute_error(
            y_test, baseline_predictions
        ),
        "Baseline_R2": r2_score(
            y_test, baseline_predictions
        )
    }


# Run 30 independent experiments
results = []

for seed in range(30):
    results.append(run_experiment(seed))

df = pd.DataFrame(results)

print("\n========== INDIVIDUAL EXPERIMENTS ==========")
print(df.round(6).to_string(index=False))

print("\n========== AVERAGE RESULTS ==========")

metrics = [
    "RF_MSE",
    "RF_MAE",
    "RF_R2",
    "Baseline_MSE",
    "Baseline_MAE",
    "Baseline_R2"
]

print(df[metrics].mean().round(8))

print("\n========== RANDOM FOREST WIN RATE ==========")

mse_wins = (df["RF_MSE"] < df["Baseline_MSE"]).mean()
mae_wins = (df["RF_MAE"] < df["Baseline_MAE"]).mean()

print(f"MSE win rate: {mse_wins * 100:.1f}%")
print(f"MAE win rate: {mae_wins * 100:.1f}%")
