
import numpy as np

from volatility_models import (
    rolling_volatility,
    ewma_volatility,
    GARCH11Model
)

from volatility_evaluation import evaluate_volatility_forecasts


def walk_forward_garch(returns, min_train=50, refit_interval=20):
    """Generate one-step-ahead GARCH volatility forecasts."""

    forecasts = np.full(len(returns) + 1, np.nan)

    model = GARCH11Model()
    current_variance = None

    for t in range(min_train, len(returns)):

        if current_variance is None or (
            t - min_train
        ) % refit_interval == 0:

            model.fit(returns[:t])
            current_variance = model.forecast_variance()

        forecasts[t] = np.sqrt(current_variance)

        residual = returns[t] - model.mean_return

        current_variance = (
            model.omega
            + model.alpha * residual**2
            + model.beta * current_variance
        )

    return forecasts


# Store results from all scenarios
all_results = {
    "Rolling": {"MSE": [], "QLIKE": []},
    "EWMA": {"MSE": [], "QLIKE": []},
    "GARCH": {"MSE": [], "QLIKE": []}
}


# Run 30 different scenarios
for seed in range(30):

    rng = np.random.default_rng(seed)

    # First 250 observations: low volatility
    low_volatility = rng.normal(0, 0.005, 250)

    # Next 250 observations: high volatility
    high_volatility = rng.normal(0, 0.020, 250)

    returns = np.concatenate([
        low_volatility,
        high_volatility
    ])

    # Generate forecasts
    rolling = rolling_volatility(
        returns,
        window=20
    )

    ewma = ewma_volatility(
        returns,
        decay=0.94,
        window=20
    )

    garch = walk_forward_garch(returns)

    # Evaluate all models on identical observations
    forecasts = {
        "Rolling": rolling,
        "EWMA": ewma,
        "GARCH": garch
    }

    for model_name, forecast in forecasts.items():

        metrics = evaluate_volatility_forecasts(
            returns,
            forecast,
            start=50
        )

        all_results[model_name]["MSE"].append(
            metrics["MSE"]
        )

        all_results[model_name]["QLIKE"].append(
            metrics["QLIKE"]
        )

    print(f"Completed scenario {seed + 1}/30")


# Display aggregate results
print("\n")
print("=" * 65)
print("30-SCENARIO VOLATILITY FORECAST EVALUATION")
print("=" * 65)

for model_name, metrics in all_results.items():

    mse_values = np.array(metrics["MSE"])
    qlike_values = np.array(metrics["QLIKE"])

    print(f"\n{model_name}")

    print(
        f"Average MSE:   {np.mean(mse_values):.10f}"
    )

    print(
        f"MSE Std Dev:   {np.std(mse_values, ddof=1):.10f}"
    )

    print(
        f"Average QLIKE: {np.mean(qlike_values):.6f}"
    )

    print(
        f"QLIKE Std Dev: {np.std(qlike_values, ddof=1):.6f}"
    )
