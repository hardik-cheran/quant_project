
"""
volatility_models.py

Volatility forecasting models for MarketLab.

All volatility estimates are expressed as standard deviations of
per-step simple returns. They are NOT annualised.
"""

import math
from typing import List, Optional, Dict

import numpy as np
from scipy.optimize import minimize


def prices_to_returns(prices: List[float]) -> List[float]:
    """
    Convert a sequence of positive prices into simple returns.

    r_t = (P_t - P_(t-1)) / P_(t-1)
    """
    if len(prices) < 2:
        return []

    returns = []

    for previous, current in zip(prices[:-1], prices[1:]):
        if previous <= 0 or current <= 0:
            raise ValueError("Prices must be positive.")

        returns.append((current - previous) / previous)

    return returns


def _validate_returns(returns: List[float]) -> np.ndarray:
    """Convert returns to a validated NumPy array."""
    values = np.asarray(returns, dtype=float)

    if values.ndim != 1:
        raise ValueError("Returns must be a one-dimensional sequence.")

    if not np.all(np.isfinite(values)):
        raise ValueError("Returns must contain only finite values.")

    return values


def rolling_volatility(
    returns: List[float],
    window: int = 20
) -> List[Optional[float]]:
    """Forecast next-step volatility using the preceding window returns."""
    values = _validate_returns(returns)

    if window < 2:
        raise ValueError("window must be at least 2.")

    forecasts = [None] * (len(values) + 1)

    for t in range(window, len(values) + 1):
        historical_returns = values[t - window:t]
        forecasts[t] = float(np.std(historical_returns, ddof=1))

    return forecasts


def ewma_volatility(
    returns: List[float],
    decay: float = 0.94,
    window: int = 20
) -> List[Optional[float]]:
    """Forecast next-step volatility using exponentially weighted variance."""
    values = _validate_returns(returns)

    if not 0 < decay < 1:
        raise ValueError("decay must be between 0 and 1.")

    if window < 2:
        raise ValueError("window must be at least 2.")

    forecasts = [None] * (len(values) + 1)

    if len(values) < window:
        return forecasts

    variance = max(
        float(np.var(values[:window], ddof=1)),
        1e-12
    )

    # Forecast after observing the initial window.
    for t in range(window, len(values) + 1):
        forecasts[t] = math.sqrt(variance)

        if t < len(values):
            variance = (
                decay * variance
                + (1 - decay) * values[t] ** 2
            )

    return forecasts


class GARCH11Model:
    """
    Gaussian GARCH(1,1) volatility model.

    Variance equation:

        h_t = omega
              + alpha * return_(t-1)^2
              + beta * h_(t-1)

    Parameters are estimated by maximising the Gaussian
    quasi-likelihood.
    """

    def __init__(self):
        self.omega = None
        self.alpha = None
        self.beta = None
        self.last_variance = None
        self.last_return = None
        self.mean_return = None
        self.fitted = False
        self.conditional_volatility = []

    
    
    def fit(self, returns: List[float]) -> Dict[str, float]:

     values = _validate_returns(returns)

     if len(values) < 30:
        raise ValueError("At least 30 returns are required.")

     mean_return = float(np.mean(values))
     residuals = values - mean_return

     sample_variance = max(
        float(np.var(residuals, ddof=1)),
        1e-12
    )

     scale = math.sqrt(sample_variance)
     normalised_residuals = residuals / scale

     persistence_limit = 0.998

     def negative_log_likelihood(parameters):

        omega, u, v = parameters

        alpha = persistence_limit * u
        beta = (persistence_limit - alpha) * v

        variance = 1.0
        total = 0.0

        for residual in normalised_residuals:

            variance = max(variance, 1e-12)

            total += (
                math.log(variance)
                + residual**2 / variance
            )

            variance = (
                omega
                + alpha * residual**2
                + beta * variance
            )

            if not math.isfinite(variance):
                return 1e100

        if not math.isfinite(total):
            return 1e100

        return 0.5 * total

     bounds = [
        (1e-8, 10.0),
        (0.0, 1.0),
        (0.0, 1.0)
    ]

    # Try multiple starting points to reduce
    # sensitivity to L-BFGS-B line-search failures.
     starting_points = [
        [0.05, 0.05, 0.95],
        [0.10, 0.10, 0.80],
        [0.02, 0.20, 0.70],
        [0.10, 0.02, 0.95]
    ]

     best_result = None

     for initial_parameters in starting_points:

        result = minimize(
            negative_log_likelihood,
            initial_parameters,
            method="L-BFGS-B",
            bounds=bounds,
            options={
                "maxiter": 3000,
                "ftol": 1e-10,
                "maxls": 100,
                "gtol": 1e-6
            }
        )

        if (
            np.all(np.isfinite(result.x))
            and np.isfinite(result.fun)
            and result.fun < 1e99
        ):

            if (
                best_result is None
                or result.fun < best_result.fun
            ):
                best_result = result

     if best_result is None:
        raise RuntimeError(
            "GARCH optimisation failed for all starting points."
        )

     omega_normalised, u, v = best_result.x

     self.alpha = persistence_limit * u

     self.beta = (
        persistence_limit - self.alpha
    ) * v

     self.omega = omega_normalised * sample_variance
     self.mean_return = mean_return

    # Reconstruct conditional variances
    # on the original return scale.
     variance = sample_variance
     self.conditional_volatility = []

     for residual in residuals:

        self.conditional_volatility.append(
            math.sqrt(max(variance, 1e-12))
        )

        variance = (
            self.omega
            + self.alpha * residual**2
            + self.beta * variance
        )

     self.last_variance = max(variance, 1e-12)
     self.last_return = float(residuals[-1])
     self.fitted = True

     return {
        "omega": self.omega,
        "alpha": self.alpha,
        "beta": self.beta,
        "persistence": self.alpha + self.beta
    }

    def forecast_variance(self) -> float:
     """Return the next-step variance calculated during fitting."""
     if not self.fitted:
        raise RuntimeError("Fit the GARCH model first.")

     return self.last_variance

    def forecast_volatility(self) -> float:
        """Forecast standard deviation for the next return."""
        return math.sqrt(self.forecast_variance())

    def forecast_horizon_volatility(self, horizon: int = 20) -> float:
     """Forecast average volatility over a future horizon."""

     if not self.fitted:
        raise RuntimeError("Fit the GARCH model first.")

     if horizon < 1:
        raise ValueError("Horizon must be positive.")

     variance = self.forecast_variance()
     total_variance = 0.0

     for _ in range(horizon):
        total_variance += variance

        variance = (
            self.omega
            + (self.alpha + self.beta) * variance
        )

     return math.sqrt(total_variance / horizon)

    def update(self, observed_return: float) -> None:
     """Update conditional variance after observing a new return."""

     if not self.fitted:
        raise RuntimeError("Fit the GARCH model first.")

     if not math.isfinite(observed_return):
        raise ValueError("Return must be finite.")

     residual = observed_return - self.mean_return

     self.last_variance = max(
        self.omega
        + self.alpha * residual**2
        + self.beta * self.last_variance,
        1e-12
    )

     self.last_return = residual

    def get_conditional_volatility(self) -> List[float]:
        """Return fitted historical conditional volatility estimates."""
        if not self.fitted:
            raise RuntimeError("Fit the GARCH model first.")

        return list(self.conditional_volatility)
