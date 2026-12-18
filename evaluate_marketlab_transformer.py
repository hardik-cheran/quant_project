"""Evaluate the saved MarketLab Transformer on held-out episodes."""
import argparse
import json
import os

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, confusion_matrix, mean_absolute_error
from torch.utils.data import DataLoader

from marketlab_data_engine import FEATURE_COLUMNS, HORIZONS
from marketlab_transformer import MarketLabTransformer
from train_marketlab_transformer import EpisodeSequenceDataset, split_episodes


def evaluate(checkpoint_path, data_path, sequence_length=None, batch_size=256):
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    ckpt = torch.load(checkpoint_path, map_location=device, weights_only=False)
    cfg = ckpt["config"]
    seq_len = sequence_length or cfg["sequence_length"]
    frame = pd.read_csv(data_path)
    _, _, test_df = split_episodes(frame, cfg["seed"])
    mean = np.asarray(ckpt["mean"], dtype=np.float32)
    std = np.asarray(ckpt["std"], dtype=np.float32)
    return_mean = np.asarray(ckpt["return_mean"], dtype=np.float32)
    return_std = np.asarray(ckpt["return_std"], dtype=np.float32)

    ds = EpisodeSequenceDataset(
        test_df, FEATURE_COLUMNS, HORIZONS, seq_len,
        mean, std, return_mean, return_std
    )
    loader = DataLoader(ds, batch_size=batch_size, shuffle=False)
    model = MarketLabTransformer(
        len(FEATURE_COLUMNS), seq_len, cfg["d_model"], cfg["n_heads"],
        cfg["n_layers"], cfg["dropout"], HORIZONS
    ).to(device)
    model.load_state_dict(ckpt["model_state_dict"])
    model.eval()
    all_dir, all_ret, true_dir, true_ret = [], [], [], []
    with torch.no_grad():
        for x, yd, yr in loader:
            out = model(x.to(device))
            all_dir.append(np.stack([
                out["direction"][str(h)].argmax(dim=1).cpu().numpy()
                for h in HORIZONS
            ], axis=1))
            all_ret.append(np.stack([
                out["returns"][str(h)].cpu().numpy() for h in HORIZONS
            ], axis=1))
            true_dir.append(yd.numpy())
            true_ret.append(yr.numpy())
        pred_dir = np.concatenate(all_dir)
    pred_ret = np.concatenate(all_ret)
    y_dir = np.concatenate(true_dir)
    y_ret = np.concatenate(true_ret)

    # Convert normalized returns back to original return units.
    pred_ret = pred_ret * return_std + return_mean
    y_ret = y_ret * return_std + return_mean
    rows = []
    for j, h in enumerate(HORIZONS):
        rows.append({
            "horizon": h,
            "accuracy": accuracy_score(y_dir[:, j], pred_dir[:, j]),
            "balanced_accuracy": balanced_accuracy_score(y_dir[:, j], pred_dir[:, j]),
            "macro_f1": f1_score(y_dir[:, j], pred_dir[:, j], average="macro", zero_division=0),
            "return_mae": mean_absolute_error(y_ret[:, j], pred_ret[:, j]),
            "confusion_matrix": confusion_matrix(y_dir[:, j], pred_dir[:, j], labels=[0, 1, 2]).tolist(),
        })
    result = {
        "test_sequences": int(len(ds)),
        "test_episodes": int(test_df.episode_id.nunique()),
        "metrics": rows,
        "class_order": {"0": "DOWN", "1": "FLAT", "2": "UP"},
        "note": "Synthetic simulator holdout performance; not evidence of real-market predictive performance.",
    }
    out_path = os.path.join(os.path.dirname(checkpoint_path), "test_evaluation.json")
    with open(out_path, "w") as f:
        json.dump(result, f, indent=2)
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", default="marketlab_models/marketlab_transformer_best.pt")
    parser.add_argument("--data", default="marketlab_data/marketlab_market_states.csv")
    parser.add_argument("--batch-size", type=int, default=256)
    args = parser.parse_args()
    evaluate(args.checkpoint, args.data, batch_size=args.batch_size)
