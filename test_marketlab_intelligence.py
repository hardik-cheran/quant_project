import contextlib
import io
import numpy as np
import torch

from marketlab_data_engine import FEATURE_COLUMNS, HORIZONS, generate_episode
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
