import contextlib
import io
import numpy as np
import torch

from marketlab_data_engine import FEATURE_COLUMNS, HORIZONS, generate_episode
from marketlab_transformer import MarketLabTransformer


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


def test_transformer_output_shapes():
    model = MarketLabTransformer(n_features=len(FEATURE_COLUMNS), seq_len=16)
    x = torch.randn(4, 16, len(FEATURE_COLUMNS))
    out = model(x)
    for h in HORIZONS:
        assert out["direction"][str(h)].shape == (4, 3)
        assert out["returns"][str(h)].shape == (4,)
