from volatility_evaluation import evaluate_volatility_forecasts
import numpy as np
import matplotlib.pyplot as plt

from volatility_models import (
    rolling_volatility,
    ewma_volatility,
    GARCH11Model
)


def walk_forward_garch(returns, min_train=50, refit_interval=10):
    """
    Generate one-step-ahead GARCH forecasts.

    At each time t, the forecast uses only returns observed
    before t. The model is refitted every refit_interval steps.
    """

    forecasts = np.full(len(returns) + 1, np.nan)

    model = GARCH11Model()
    current_variance = None

    for t in range(min_train, len(returns)):

        # Refit using only information available before time t
        if current_variance is None or (t - min_train) % refit_interval == 0:

            model.fit(returns[:t])
            current_variance = model.forecast_variance()

        # Forecast volatility for the next return
        forecasts[t] = np.sqrt(current_variance)

        # Observe return at time t and update variance
        residual = returns[t] - model.mean_return

        current_variance = (
            model.omega
            + model.alpha * residual**2
            + model.beta * current_variance
        )

    return forecasts


# 1. Generate synthetic returns with a volatility regime change

rng = np.random.default_rng(42)

low_volatility = rng.normal(0, 0.005, 250)
high_volatility = rng.normal(0, 0.020, 250)

returns = np.concatenate([low_volatility, high_volatility])

prices = 100 * np.cumprod(1 + returns)


# 2. Generate rolling and EWMA forecasts

rolling = rolling_volatility(returns, window=20)

ewma = ewma_volatility(
    returns,
    decay=0.94,
    window=20
)


# 3. Generate walk-forward GARCH forecasts

garch_forecasts = walk_forward_garch(
    returns,
    min_train=50,
    refit_interval=10
)


# 4. Print final forecasts

print("\nWALK-FORWARD VOLATILITY COMPARISON")
print("-" * 45)

print(f"Rolling volatility: {rolling[-1]:.6f}")
print(f"EWMA volatility:    {ewma[-1]:.6f}")
print(f"GARCH volatility:   {garch_forecasts[-2]:.6f}")

# 4. Evaluate all three models on the same observations

evaluation_start = 50

results = {
    "Rolling": evaluate_volatility_forecasts(
        returns, rolling, start=evaluation_start
    ),
    "EWMA": evaluate_volatility_forecasts(
        returns, ewma, start=evaluation_start
    ),
    "GARCH": evaluate_volatility_forecasts(
        returns, garch_forecasts, start=evaluation_start
    )
}

print("\nOUT-OF-SAMPLE FORECAST ACCURACY")
print("=" * 55)

for model_name, metrics in results.items():
    print(f"\n{model_name}")
    print(f"Observations: {metrics['observations']}")
    print(f"MSE:          {metrics['MSE']:.10f}")
    print(f"QLIKE:        {metrics['QLIKE']:.6f}")


# 5. Plot all forecasts

plt.figure(figsize=(13, 6))

plt.plot(
    rolling,
    label="Rolling Volatility",
    alpha=0.8
)

plt.plot(
    ewma,
    label="EWMA Volatility",
    alpha=0.8
)

plt.plot(
    garch_forecasts,
    label="Walk-forward GARCH",
    alpha=0.9
)

plt.axvline(
    x=250,
    linestyle="--",
    label="Volatility Regime Change"
)

plt.title("Walk-Forward Volatility Forecast Comparison")
plt.xlabel("Time Step")
plt.ylabel("Forecasted Volatility")

plt.legend()
plt.grid(True)
plt.tight_layout()

plt.show()

