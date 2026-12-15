
import numpy as np
import pytest

from volatility_models import (
    prices_to_returns,
    rolling_volatility,
    ewma_volatility,
    GARCH11Model
)


def test_prices_to_returns():
    prices = [100, 101, 99, 102]

    returns = prices_to_returns(prices)

    assert len(returns) == 3
    assert returns[0] == pytest.approx(0.01)


def test_rolling_volatility():
    returns = [0.01, -0.02, 0.015, 0.01, -0.01]

    forecasts = rolling_volatility(returns, window=3)

    assert len(forecasts) == len(returns) + 1
    assert forecasts[2] is None
    assert forecasts[3] is not None
    assert forecasts[-1] is not None


def test_ewma_volatility():
    returns = [0.01, -0.02, 0.015, 0.01, -0.01]

    forecasts = ewma_volatility(
        returns,
        decay=0.94,
        window=3
    )

    assert len(forecasts) == len(returns) + 1
    assert forecasts[2] is None
    assert forecasts[3] is not None
    assert forecasts[-1] is not None


def test_ewma_reacts_to_large_shock():
    calm_returns = [0.001] * 30
    calm_forecasts = ewma_volatility(calm_returns, window=20)

    shocked_returns = [0.001] * 30
    shocked_returns[-1] = 0.05

    shocked_forecasts = ewma_volatility(
        shocked_returns,
        window=20
    )

    assert shocked_forecasts[-1] > calm_forecasts[-1]


def test_garch_fit_and_forecast():
    rng = np.random.default_rng(42)
    returns = rng.normal(0, 0.01, 250).tolist()

    model = GARCH11Model()
    parameters = model.fit(returns)

    forecast = model.forecast_volatility()

    assert model.fitted
    assert parameters["omega"] > 0
    assert parameters["alpha"] >= 0
    assert parameters["beta"] >= 0
    assert parameters["persistence"] < 0.999
    assert forecast > 0


def test_garch_requires_fit():
    model = GARCH11Model()

    with pytest.raises(RuntimeError):
        model.forecast_volatility()


def test_garch_requires_enough_data():
    model = GARCH11Model()

    with pytest.raises(ValueError):
        model.fit([0.01, -0.01, 0.02])


def test_invalid_ewma_decay():
    with pytest.raises(ValueError):
        ewma_volatility([0.01, 0.02], decay=1.0)
