import contextlib
import io
import numpy as np
import torch
import pandas as pd

from marketlab_data_engine import (
    FEATURE_COLUMNS,
    HORIZONS,
    generate_episode,
    add_future_labels
)
from marketlab_transformer import MarketLabTransformer
from OrderBook import prediction_horizon_reached

def test_live_prediction_uses_exact_horizon():
    prediction_time = 10

    assert not prediction_horizon_reached(prediction_time, 18, 10)
    assert prediction_horizon_reached(prediction_time, 19, 10)
    assert prediction_horizon_reached(prediction_time, 20, 10)


def test_episode_schema_and_labels():
    with contextlib.redirect_stdout(io.StringIO()):
        frame = generate_episode(991, steps=64, regime_name="normal")
    assert len(frame) > 0
    assert set(FEATURE_COLUMNS).issubset(frame.columns)
    for h in HORIZONS:
        assert f"direction_{h}" in frame
        assert f"future_return_{h}" in frame
    assert frame["episode_id"].nunique() == 1
    assert np.isfinite(frame[FEATURE_COLUMNS].to_numpy()).all()

def test_future_returns_use_exact_horizon():
    with contextlib.redirect_stdout(io.StringIO()):
        frame = generate_episode(992, steps=64, regime_name="normal")

    frame = frame.set_index("time_step")

    t = 10
    base_price = frame.loc[t, "reference_price"]

    for horizon in HORIZONS:
        future_price = frame.loc[t + horizon, "reference_price"]

        expected_return = future_price / base_price - 1.0
        actual_return = frame.loc[t, f"future_return_{horizon}"]

        assert np.isclose(actual_return, expected_return), (
            f"Horizon {horizon}: expected {expected_return}, "
            f"got {actual_return}"
        )


def test_transformer_output_shapes():
    model = MarketLabTransformer(n_features=len(FEATURE_COLUMNS), seq_len=16)
    x = torch.randn(4, 16, len(FEATURE_COLUMNS))
    out = model(x)
    for h in HORIZONS:
        assert out["direction"][str(h)].shape == (4, 3)
        assert out["returns"][str(h)].shape == (4,)


def test_handcrafted_direction_labels():
    for horizon in HORIZONS:
        for future_price, expected_direction in [
            (102.0, 2),  # UP
            (98.0, 0),   # DOWN
            (100.0, 1)   # FLAT
        ]:
            prices = [100.0] + [100.0] * 20
            prices[horizon] = future_price

            frame = pd.DataFrame({
                "time_step": [1],
                "realized_volatility_10": [0.0]
            })

            result = add_future_labels(frame, prices)

            assert result.loc[0, f"direction_{horizon}"] == expected_direction

            expected_return = future_price / 100.0 - 1.0

            assert np.isclose(
                result.loc[0, f"future_return_{horizon}"],
                expected_return
            )


def test_future_labels_are_nan_at_episode_boundary():
    prices = [100.0] * 25

    frame = pd.DataFrame({
        "time_step": [25],
        "realized_volatility_10": [0.0]
    })

    result = add_future_labels(frame, prices)

    for horizon in HORIZONS:
        assert np.isnan(result.loc[0, f"future_return_{horizon}"])
        assert np.isnan(result.loc[0, f"direction_{horizon}"])
