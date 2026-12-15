
import numpy as np


def evaluate_volatility_forecasts(
    returns,
    forecasts,
    start=50
):
    """
    Evaluate one-step-ahead volatility forecasts.

    forecasts[t] must be the volatility forecast made
    before observing returns[t].

    The forecasts are standard deviations, not variances.
    """

    returns = np.asarray(returns, dtype=float)
    forecasts = np.asarray(forecasts, dtype=float)

    if forecasts.ndim != 1:
        raise ValueError("Forecasts must be one-dimensional.")

    if len(forecasts) != len(returns) + 1:
        raise ValueError(
            "Forecast array must have length len(returns) + 1."
        )

    if start < 0 or start >= len(returns):
        raise ValueError("Invalid evaluation start index.")

    # Forecast variance
    forecast_variance = forecasts[start:len(returns)] ** 2

    # Realised variance proxy: squared return
    realised_variance = returns[start:] ** 2

    # Use only valid, positive forecasts
    valid = (
        np.isfinite(forecast_variance)
        & (forecast_variance > 0)
        & np.isfinite(realised_variance)
    )

    forecast_variance = forecast_variance[valid]
    realised_variance = realised_variance[valid]

    if len(forecast_variance) == 0:
        raise ValueError("No valid forecasts available.")

    # Mean Squared Error
    mse = np.mean(
        (realised_variance - forecast_variance) ** 2
    )

    # QLIKE loss (constant terms omitted)
    qlike = np.mean(
        np.log(forecast_variance)
        + realised_variance / forecast_variance
    )

    return {
        "observations": len(forecast_variance),
        "MSE": float(mse),
        "QLIKE": float(qlike)
    }
