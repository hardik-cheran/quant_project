"""MarketLab Transformer model, trained from random initialization."""
from __future__ import annotations
import torch
from torch import nn


class MarketLabTransformer(nn.Module):
    def __init__(self, n_features: int, seq_len: int = 32,
                 d_model: int = 96, n_heads: int = 4,
                 n_layers: int = 3, dropout: float = 0.10,
                 horizons=(1, 5, 10, 20), n_classes: int = 3):
        super().__init__()
        if d_model % n_heads:
            raise ValueError("d_model must be divisible by n_heads")
        self.seq_len = seq_len
        self.horizons = tuple(horizons)
        self.input_projection = nn.Linear(n_features, d_model)
        self.position_embedding = nn.Parameter(torch.zeros(1, seq_len, d_model))
        nn.init.trunc_normal_(self.position_embedding, std=0.02)
        layer = nn.TransformerEncoderLayer(
            d_model=d_model, nhead=n_heads, dim_feedforward=4*d_model,
            dropout=dropout, batch_first=True, norm_first=True,
            activation="gelu"
        )
        self.encoder = nn.TransformerEncoder(layer, num_layers=n_layers,
                                             enable_nested_tensor=False)
        self.norm = nn.LayerNorm(d_model)
        self.dropout = nn.Dropout(dropout)
        self.direction_heads = nn.ModuleDict({
            str(h): nn.Linear(d_model, n_classes) for h in self.horizons
        })
        self.return_heads = nn.ModuleDict({
            str(h): nn.Linear(d_model, 1) for h in self.horizons
        })

    def forward(self, x):
        if x.ndim != 3 or x.shape[1] != self.seq_len:
            raise ValueError(f"Expected [batch, {self.seq_len}, features], got {tuple(x.shape)}")
        z = self.input_projection(x) + self.position_embedding
        z = self.encoder(z)
        z = self.norm(z[:, -1, :])
        z = self.dropout(z)
        return {
            "direction": {h: head(z) for h, head in self.direction_heads.items()},
            "returns": {h: head(z).squeeze(-1) for h, head in self.return_heads.items()},
        }
