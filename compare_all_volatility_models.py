
import numpy as np
import pandas as pd

from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_squared_error, mean_absolute_error

from ml_volatility import create_volatility_dataset
from volatility_models import (
    rolling_volatility,
    ewma_volatility,
    GARCH11Model
)


WINDOW = 20
N_SEEDS = 30
N_RETURNS = 500
TRAIN_FRACTION = 0.8


def generate_market(seed):
    rng = np.random.default_rng(seed)

    returns = np.concatenate([
        rng.normal(0, 0.005, 250),
        rng.normal(0, 0.020, 250)
    ])

    prices = 100 * np.exp(
        np.cumsum(np.concatenate([[0], returns]))
    )

    return returns, prices


def run_experiment(seed):

    returns, prices = generate_market(seed)

    dataset = create_volatility_dataset(
        prices,
        window=WINDOW
    )

    X = dataset.drop(columns=["target_volatility"])
    y = dataset["target_volatility"]

    split = int(len(dataset) * TRAIN_FRACTION)

    # Purge training observations whose future target
    # windows could overlap with the test period.
    train_end = split - WINDOW

    X_train = X.iloc[:train_end]
    X_test = X.iloc[split:]

    y_train = y.iloc[:train_end]
    y_test = y.iloc[split:]

    # The first test feature row uses the 20 returns
    # immediately preceding its forecast origin.
    # Therefore, its forecast origin is WINDOW + split.
    test_start = WINDOW + split

    # Generate forecasts using information available
    # at each forecast origin.

    rolling_forecasts = rolling_volatility(
    returns,
    window=WINDOW
)

    ewma_forecasts = ewma_volatility(
    returns,
    decay=0.94,
    window=WINDOW
)

    garch_forecasts = np.full(len(returns) + 1, np.nan)

    model = GARCH11Model()

    last_garch_forecast = np.nan
    refit_interval = 20

    for t in range(50, len(returns) + 1):

     if t == 50:
        model.fit(returns[:t])

     elif (t - 50) % refit_interval == 0:
        model.fit(returns[:t])

     else:
        model.update(returns[t - 1])

     garch_forecasts[t] = model.forecast_horizon_volatility(
        horizon=WINDOW
    )


    # Extract forecasts only at the test forecast origins.

    test_origins = range(
    test_start,
    len(returns) - WINDOW + 1
)

    rolling_predictions = np.array([
    rolling_forecasts[t]
    for t in test_origins
], dtype=float)

    ewma_predictions = np.array([
    ewma_forecasts[t]
    for t in test_origins
], dtype=float)

    garch_predictions = np.array([
    garch_forecasts[t]
    for t in test_origins
], dtype=float)

    # Random Forest: predicts the next-20-return volatility.
    rf = RandomForestRegressor(
        n_estimators=300,
        max_depth=5,
        min_samples_leaf=5,
        random_state=seed,
        n_jobs=-1
    )

    rf.fit(X_train, y_train)
    rf_predictions = rf.predict(X_test)

    # Align all models to exactly the same test observations.

    actual = y_test.to_numpy()

    predictions = {
    "Rolling": rolling_predictions,
    "EWMA": ewma_predictions,
    "GARCH": garch_predictions,
    "Random Forest": rf_predictions
}

# Verify that every model has the same number of predictions.
    for name, forecast in predictions.items():
     if len(forecast) != len(actual):
        raise ValueError(
            f"{name}: prediction length {len(forecast)} "
            f"does not match actual length {len(actual)}"
        )

    results = []

    for name, forecast in predictions.items():

        valid = (
            np.isfinite(actual)
            & np.isfinite(forecast)
            & (forecast > 0)
        )

        observed = actual[valid]
        predicted = forecast[valid]

        results.append({
            "seed": seed,
            "model": name,
            "MSE": mean_squared_error(observed, predicted),
            "MAE": mean_absolute_error(observed, predicted)
        })

    return results


all_results = []

for seed in range(N_SEEDS):
    all_results.extend(run_experiment(seed))

df = pd.DataFrame(all_results)

print("\n========== AVERAGE MODEL PERFORMANCE ==========")

summary = (
    df.groupby("model")[["MSE", "MAE"]]
    .mean()
    .sort_values("MSE")
)

print(summary.to_string())

print("\n========== MODEL WIN RATES ==========")

best_mse = df.loc[df.groupby("seed")["MSE"].idxmin()]

print(best_mse["model"].value_counts())

print("\n========== EXPERIMENT COUNTS ==========")
print("Seeds:", N_SEEDS)
print("Models:", df["model"].nunique())
print("Results:", len(df))
