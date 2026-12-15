
import numpy as np

from volatility_models import (
    rolling_volatility,
    ewma_volatility
)

from volatility_evaluation import evaluate_volatility_forecasts


def walk_forward_garch(returns, min_train=50, refit_interval=20):
    """Generate one-step-ahead GARCH forecasts."""

    forecasts = np.full(len(returns) + 1, np.nan)

    from volatility_models import GARCH11Model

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


def generate_scenario(rng, scenario_type, n=500):

    if scenario_type == "Stable":

        returns = rng.normal(0, 0.01, n)

    elif scenario_type == "Sudden Shock":

        low = rng.normal(0, 0.005, n // 2)
        high = rng.normal(0, 0.020, n - n // 2)

        returns = np.concatenate([low, high])

    elif scenario_type == "Volatility Clustering":

        # Simulate a GARCH-like return process
        omega = 0.000002
        alpha = 0.08
        beta = 0.90

        variance = 0.0001
        returns = []

        for _ in range(n):

            shock = rng.normal(0, 1)

            current_return = np.sqrt(variance) * shock
            returns.append(current_return)

            variance = (
                omega
                + alpha * current_return**2
                + beta * variance
            )

    else:
        raise ValueError("Unknown scenario type.")

    return np.asarray(returns)


scenario_types = [
    "Stable",
    "Sudden Shock",
    "Volatility Clustering"
]

model_names = ["Rolling", "EWMA", "GARCH"]

all_results = {
    scenario: {
        model: {"MSE": [], "QLIKE": []}
        for model in model_names
    }
    for scenario in scenario_types
}


# Run 10 seeds for each of the 3 market environments

for scenario in scenario_types:

    print(f"\nRunning scenario: {scenario}")

    for seed in range(10):

        rng = np.random.default_rng(seed)

        returns = generate_scenario(rng, scenario)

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

            all_results[scenario][model_name]["MSE"].append(
                metrics["MSE"]
            )

            all_results[scenario][model_name]["QLIKE"].append(
                metrics["QLIKE"]
            )

        print(f"  Completed seed {seed + 1}/10")


# Display results separately for each market environment

print("\n")
print("=" * 75)
print("MULTI-REGIME VOLATILITY FORECAST EVALUATION")
print("=" * 75)

for scenario in scenario_types:

    print(f"\n\nSCENARIO: {scenario}")
    print("-" * 65)

    print(
        f"{'Model':<12}"
        f"{'Average MSE':<23}"
        f"{'Average QLIKE':<20}"
    )

    for model_name in model_names:

        mse_values = np.array(
            all_results[scenario][model_name]["MSE"]
        )

        qlike_values = np.array(
            all_results[scenario][model_name]["QLIKE"]
        )

        print(
            f"{model_name:<12}"
            f"{np.mean(mse_values):<23.10f}"
            f"{np.mean(qlike_values):<20.6f}"
        )

print("\nExperiment completed.")
