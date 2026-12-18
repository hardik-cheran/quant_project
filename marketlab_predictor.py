"""Load and run a trained MarketLab Transformer on a feature sequence."""
import numpy as np
import torch
from marketlab_transformer import MarketLabTransformer


class MarketLabPredictor:
    def __init__(self, checkpoint_path, device=None):
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        self.checkpoint = torch.load(checkpoint_path, map_location=self.device)
        cfg = self.checkpoint["config"]
        self.features = self.checkpoint["feature_columns"]
        self.horizons = tuple(self.checkpoint["horizons"])
        self.mean = np.asarray(self.checkpoint["mean"], dtype=np.float32)
        self.std = np.asarray(self.checkpoint["std"], dtype=np.float32)
        self.return_mean = np.asarray(
            self.checkpoint["return_mean"], dtype=np.float32
        )
        self.return_std = np.asarray(
            self.checkpoint["return_std"], dtype=np.float32
        )
        self.seq_len = int(cfg["sequence_length"])
        self.model = MarketLabTransformer(
            len(self.features), self.seq_len, cfg["d_model"], cfg["n_heads"],
            cfg["n_layers"], cfg["dropout"], self.horizons
        ).to(self.device)
        self.model.load_state_dict(self.checkpoint["model_state_dict"])
        self.model.eval()

    def predict(self, feature_rows):
        """feature_rows: chronological 2D array/list, oldest first."""
        x = np.asarray(feature_rows, dtype=np.float32)
        if x.shape != (self.seq_len, len(self.features)):
            raise ValueError(
                f"Expected ({self.seq_len}, {len(self.features)}), got {x.shape}"
            )
        if not np.isfinite(x).all():
            raise ValueError("Input sequence contains NaN or infinity.")
        x = (x - self.mean) / self.std
        with torch.no_grad():
            out = self.model(torch.tensor(x[None], dtype=torch.float32, device=self.device))
        result = {}
        names = {0: "DOWN", 1: "FLAT", 2: "UP"}
        for h in self.horizons:
            probs = torch.softmax(out["direction"][str(h)], dim=-1)[0].cpu().numpy()
            result[h] = {
                "direction": names[int(probs.argmax())],
                "probability_down": float(probs[0]),
                "probability_flat": float(probs[1]),
                "probability_up": float(probs[2]),
                                "predicted_return": float(
                    out["returns"][str(h)][0].cpu() * self.return_std[
                        self.horizons.index(h)
                    ] + self.return_mean[self.horizons.index(h)]
                ),
            }
        return result
