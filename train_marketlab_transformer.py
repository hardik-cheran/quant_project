"""Train MarketLab's from-scratch multi-task Transformer."""
from __future__ import annotations
import argparse
import json
import os
import random
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
import torch
from torch import nn
from torch.utils.data import Dataset, DataLoader

from marketlab_data_engine import FEATURE_COLUMNS, HORIZONS
from marketlab_transformer import MarketLabTransformer


@dataclass
class TrainConfig:
    data_path: str = "marketlab_data/marketlab_market_states.csv"
    output_dir: str = "marketlab_models"
    sequence_length: int = 32
    batch_size: int = 256
    epochs: int = 30
    learning_rate: float = 0.0003
    weight_decay: float = 0.0001
    d_model: int = 96
    n_heads: int = 4
    n_layers: int = 3
    dropout: float = 0.10
    seed: int = 42
    patience: int = 6
    num_workers: int = 0


class EpisodeSequenceDataset(Dataset):
    def __init__(self, frame, features, horizons, seq_len, mean, std,
                 return_mean, return_std):
        self.x, self.y_dir, self.y_ret = [], [], []
        self.horizons = tuple(horizons)

        for _, group in frame.groupby("episode_id", sort=False):
            group = group.sort_values("time_step")
            raw = group[features].to_numpy(dtype=np.float32)
            x = (raw - mean) / std
            dirs = group[[f"direction_{h}" for h in horizons]].to_numpy(dtype=np.int64)
            rets = group[[f"future_return_{h}" for h in horizons]].to_numpy(dtype=np.float32)
            rets = (rets - return_mean) / return_std

            for end in range(seq_len - 1, len(group)):
                start = end - seq_len + 1
                if not np.isfinite(x[start:end+1]).all() or not np.isfinite(rets[end]).all():
                    continue
                self.x.append(x[start:end+1])
                self.y_dir.append(dirs[end])
                self.y_ret.append(rets[end])

        if not self.x:
            raise ValueError("No sequence samples created; reduce sequence length or generate more data.")

        self.x = torch.tensor(np.asarray(self.x), dtype=torch.float32)
        self.y_dir = torch.tensor(np.asarray(self.y_dir), dtype=torch.long)
        self.y_ret = torch.tensor(np.asarray(self.y_ret), dtype=torch.float32)

    def __len__(self):
        return len(self.x)

    def __getitem__(self, idx):
        return self.x[idx], self.y_dir[idx], self.y_ret[idx]


def split_episodes(frame, seed=42):
    episodes = np.array(sorted(frame["episode_id"].unique()))
    if len(episodes) < 10:
        raise ValueError("Need at least 10 distinct episodes for train/validation/test splits.")
    rng = np.random.default_rng(seed)
    rng.shuffle(episodes)
    n = len(episodes)
    n_test = max(1, int(round(n * 0.15)))
    n_val = max(1, int(round(n * 0.15)))
    test_ids = set(episodes[:n_test])
    val_ids = set(episodes[n_test:n_test+n_val])
    train_ids = set(episodes[n_test+n_val:])
    if not train_ids:
        raise ValueError("Too few episodes for requested split.")
    train = frame[frame.episode_id.isin(train_ids)].copy()
    val = frame[frame.episode_id.isin(val_ids)].copy()
    test = frame[frame.episode_id.isin(test_ids)].copy()
    return train, val, test


def _loss(outputs, y_dir, y_ret, horizons, ce, mse):
    losses = []
    for j, h in enumerate(horizons):
        losses.append(ce(outputs["direction"][str(h)], y_dir[:, j]))
        losses.append(0.25 * mse(outputs["returns"][str(h)], y_ret[:, j]))
    return torch.stack(losses).mean()


def _run_epoch(model, loader, optimizer, device, horizons, ce, mse, training):
    model.train(training)
    total, count = 0.0, 0
    for x, y_dir, y_ret in loader:
        x, y_dir, y_ret = x.to(device), y_dir.to(device), y_ret.to(device)
        with torch.set_grad_enabled(training):
            outputs = model(x)
            loss = _loss(outputs, y_dir, y_ret, horizons, ce, mse)
            if training:
                optimizer.zero_grad(set_to_none=True)
                loss.backward()
                nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                optimizer.step()
        total += float(loss.detach()) * len(x)
        count += len(x)
    return total / max(count, 1)


def main(config: TrainConfig):
    random.seed(config.seed)
    np.random.seed(config.seed)
    torch.manual_seed(config.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(config.seed)
    os.makedirs(config.output_dir, exist_ok=True)
    frame = pd.read_csv(config.data_path)
    missing = [c for c in FEATURE_COLUMNS + ["episode_id"] +
               [f"direction_{h}" for h in HORIZONS] +
               [f"future_return_{h}" for h in HORIZONS] if c not in frame]
    if missing:
        raise ValueError(f"Dataset missing required columns: {missing}")
    train_df, val_df, test_df = split_episodes(frame, config.seed)
    # Fit normalization on training episodes only.
    train_values = train_df[FEATURE_COLUMNS].to_numpy(dtype=np.float64)
    mean = np.nanmean(train_values, axis=0)
    std = np.nanstd(train_values, axis=0)
    std[~np.isfinite(std) | (std < 1e-8)] = 1.0
    mean[~np.isfinite(mean)] = 0.0
        # Fit return-target normalization on training episodes only.
    return_columns = [f"future_return_{h}" for h in HORIZONS]
    return_values = train_df[return_columns].to_numpy(dtype=np.float64)

    return_mean = np.nanmean(return_values, axis=0)
    return_std = np.nanstd(return_values, axis=0)

    return_mean[~np.isfinite(return_mean)] = 0.0
    return_std[~np.isfinite(return_std) | (return_std < 1e-8)] = 1.0
    train_ds = EpisodeSequenceDataset(
        train_df, FEATURE_COLUMNS, HORIZONS, config.sequence_length,
        mean, std, return_mean, return_std
    )
    val_ds = EpisodeSequenceDataset(
        val_df, FEATURE_COLUMNS, HORIZONS, config.sequence_length,
        mean, std, return_mean, return_std
    )
    test_ds = EpisodeSequenceDataset(
        test_df, FEATURE_COLUMNS, HORIZONS, config.sequence_length,
        mean, std, return_mean, return_std
    )
    train_loader = DataLoader(train_ds, batch_size=config.batch_size,
                              shuffle=True, num_workers=config.num_workers)
    val_loader = DataLoader(val_ds, batch_size=config.batch_size,
                            shuffle=False, num_workers=config.num_workers)
    test_loader = DataLoader(test_ds, batch_size=config.batch_size,
                             shuffle=False, num_workers=config.num_workers)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = MarketLabTransformer(
        len(FEATURE_COLUMNS), config.sequence_length, config.d_model,
        config.n_heads, config.n_layers, config.dropout, HORIZONS
    ).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=config.learning_rate,
                                  weight_decay=config.weight_decay)
    ce, mse = nn.CrossEntropyLoss(), nn.HuberLoss()
    best_val, best_epoch, stale = float("inf"), 0, 0
    best_path = os.path.join(config.output_dir, "marketlab_transformer_best.pt")
    history = []
    print(f"Device: {device}")
    print(f"Sequences train/val/test: {len(train_ds):,}/{len(val_ds):,}/{len(test_ds):,}")
    print(f"Episode split: {train_df.episode_id.nunique()}/{val_df.episode_id.nunique()}/{test_df.episode_id.nunique()}")
    for epoch in range(1, config.epochs + 1):
        train_loss = _run_epoch(model, train_loader, optimizer, device,
                                HORIZONS, ce, mse, True)
        val_loss = _run_epoch(model, val_loader, optimizer, device,
                              HORIZONS, ce, mse, False)
        history.append({"epoch": epoch, "train_loss": train_loss, "val_loss": val_loss})
        print(f"Epoch {epoch:02d}/{config.epochs} | train={train_loss:.5f} | val={val_loss:.5f}")
        if val_loss < best_val:
            best_val, best_epoch, stale = val_loss, epoch, 0
            torch.save({
                "model_state_dict": model.state_dict(),
                "feature_columns": FEATURE_COLUMNS,
                "horizons": HORIZONS,
                "mean": mean.tolist(), "std": std.tolist(),
                "config": asdict(config),
                "best_validation_loss": best_val, "return_mean": return_mean.tolist(),
                "return_std": return_std.tolist(),
            }, best_path)
        else:
            stale += 1
            if stale >= config.patience:
                print("Early stopping.")
                break
    checkpoint = torch.load(best_path, map_location=device)
    model.load_state_dict(checkpoint["model_state_dict"])
    test_loss = _run_epoch(model, test_loader, optimizer, device,
                           HORIZONS, ce, mse, False)
    history_path = os.path.join(config.output_dir, "training_history.csv")
    pd.DataFrame(history).to_csv(history_path, index=False)
    summary = {
        "best_epoch": best_epoch, "best_validation_loss": best_val,
        "test_loss": test_loss, "device": str(device),
        "train_sequences": len(train_ds), "validation_sequences": len(val_ds),
        "test_sequences": len(test_ds),
        "train_episodes": int(train_df.episode_id.nunique()),
        "validation_episodes": int(val_df.episode_id.nunique()),
        "test_episodes": int(test_df.episode_id.nunique()),
        "checkpoint": best_path,
    }
    with open(os.path.join(config.output_dir, "training_summary.json"), "w") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps(summary, indent=2))
    return model, summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="marketlab_data/marketlab_market_states.csv")
    parser.add_argument("--output-dir", default="marketlab_models")
    parser.add_argument("--episodes", type=int, default=None)
    parser.add_argument("--steps", type=int, default=None)
    parser.add_argument("--sequence-length", type=int, default=32)
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--batch-size", type=int, default=256)
    parser.add_argument("--learning-rate", type=float, default=0.0003)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    cfg = TrainConfig(data_path=args.data, output_dir=args.output_dir,
                      sequence_length=args.sequence_length, epochs=args.epochs,
                      batch_size=args.batch_size, learning_rate=args.learning_rate,
                      seed=args.seed)
    main(cfg)
