"""
MarketLab Data Engine v1
Generates reproducible, episode-based synthetic market data using the
project's existing OrderBook, NoiseTrader, InformedTrader and price-impact
mechanics. This is a controlled simulator dataset, not real-market data.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import os
import random
from typing import Dict, List, Tuple, Optional

import numpy as np
import pandas as pd

from OrderBook import OrderBook, calculate_net_order_flow, update_market_price
from NoiseTrader import NoiseTrader
from InformedTrader import InformedTrader

TICK_SIZE = 0.05
LOT_SIZE = 10
LEVELS = 5
HORIZONS = (1, 5, 10, 20)
LABEL_VOLATILITY_MULTIPLIER = 0.5

REGIMES = {
    "quiet":       {"volatility": 0.15, "liquidity": 4, "drift": 0.00, "informed": 0.35},
    "normal":      {"volatility": 0.50, "liquidity": 2, "drift": 0.00, "informed": 0.50},
    "volatile":    {"volatility": 1.00, "liquidity": 2, "drift": 0.00, "informed": 0.65},
    "illiquid":    {"volatility": 0.65, "liquidity": 1, "drift": 0.00, "informed": 0.60},
    "buy_trend":   {"volatility": 0.45, "liquidity": 3, "drift": 0.12, "informed": 0.65},
    "sell_trend":  {"volatility": 0.45, "liquidity": 3, "drift": -0.12, "informed": 0.65},
    "mean_revert": {"volatility": 0.55, "liquidity": 3, "drift": 0.00, "informed": 0.45},
}

BASE_FEATURES = [
    "mid_price_deviation", "spread_pct", "order_book_imbalance",
    "bid_depth_5_log", "ask_depth_5_log", "depth_imbalance",
    "return_1", "return_5", "return_10",
    "previous_net_order_flow_norm", "realized_volatility_10",
    "trade_count_10", "signed_trade_volume_10",
]
BOOK_FEATURES = (
    [f"bid_price_offset_{i}" for i in range(1, LEVELS + 1)] +
    [f"ask_price_offset_{i}" for i in range(1, LEVELS + 1)] +
    [f"bid_quantity_log_{i}" for i in range(1, LEVELS + 1)] +
    [f"ask_quantity_log_{i}" for i in range(1, LEVELS + 1)]
)
FEATURE_COLUMNS = BASE_FEATURES + BOOK_FEATURES


def _depth_features(book, mid: float) -> Dict[str, float]:
    bids, asks = book.get_bid_depth(), book.get_ask_depth()
    out = {}
    for side, levels in (("bid", bids), ("ask", asks)):
        for i in range(LEVELS):
            if i < len(levels):
                level = levels[i]
                out[f"{side}_price_offset_{i+1}"] = (
                    (float(level["price"]) - mid) / mid
                    if side == "bid" else (float(level["price"]) - mid) / mid
                )
                out[f"{side}_quantity_log_{i+1}"] = math.log1p(
                    max(0.0, float(level["quantity"]))
                )
            else:
                out[f"{side}_price_offset_{i+1}"] = 0.0
                out[f"{side}_quantity_log_{i+1}"] = 0.0
    return out


def _recent_return(prices: List[float], periods: int) -> float:
    if len(prices) <= periods:
        return 0.0
    old, current = float(prices[-periods - 1]), float(prices[-1])
    return current / old - 1.0 if old > 0 else 0.0


def _features(book, previous_flow: float, fair_value: float,
              regime: dict, step_trade_stats: list) -> Optional[Dict[str, float]]:
    mid = book.mid_price()
    prices = book.reference_price_history
    if mid is None or not prices or float(prices[-1]) <= 0:
        return None
    mid, ref = float(mid), float(prices[-1])
    bid = book.get_bid_depth()[:LEVELS]
    ask = book.get_ask_depth()[:LEVELS]
    bid_qty = sum(float(x["quantity"]) for x in bid)
    ask_qty = sum(float(x["quantity"]) for x in ask)
    total = bid_qty + ask_qty
    spread = book.spread()
    recent = prices[-11:]
    rets = [
        (float(recent[i]) / float(recent[i-1]) - 1.0)
        for i in range(1, len(recent)) if float(recent[i-1]) > 0
    ]
    # Aggregate executions over the preceding ten simulation steps.
    recent_trade_stats = step_trade_stats[-10:]
    recent_trade_count = sum(item["count"] for item in recent_trade_stats)
    signed_volume = sum(item["signed_volume"] for item in recent_trade_stats)
    result = {
        "mid_price_deviation": (mid - ref) / ref,
        "spread_pct": float(spread or 0.0) / max(abs(mid), 1e-12),
        "order_book_imbalance": float(book.get_order_book_imbalance()),
        "bid_depth_5_log": math.log1p(bid_qty),
        "ask_depth_5_log": math.log1p(ask_qty),
        "depth_imbalance": (bid_qty - ask_qty) / total if total else 0.0,
        "return_1": _recent_return(prices, 1),
        "return_5": _recent_return(prices, 5),
        "return_10": _recent_return(prices, 10),
        "previous_net_order_flow_norm": float(previous_flow) / max(total, LOT_SIZE),
        "realized_volatility_10": float(np.std(rets)) if len(rets) > 1 else 0.0,
        "trade_count_10": float(recent_trade_count),
        "signed_trade_volume_10": signed_volume / max(total, LOT_SIZE),
        # Diagnostics only: latent fair value and generator regime parameters
        # are deliberately excluded from FEATURE_COLUMNS to prevent leakage.
        "fair_value_gap": (float(fair_value) - mid) / max(mid, 1e-12),
        "regime_volatility": float(regime["volatility"]),
        "regime_liquidity": float(regime["liquidity"]),
    }
    result.update(_depth_features(book, mid))
    vals = np.asarray(list(result.values()), dtype=np.float64)
    return result if np.isfinite(vals).all() else None


def _make_event(rng: random.Random, regime: dict, t: int,
                steps: int, fair_value: float, initial_price: float,
                previous_regime: str) -> dict:
    vol = regime["volatility"]
    liq = regime["liquidity"]
    drift = regime["drift"]
    # A gentle mean-reversion force in this regime; no future information.
    mean_reversion = 0.0
    if previous_regime == "mean_revert":
        mean_reversion = -0.035 * (fair_value - initial_price)
    fair_change = drift + mean_reversion + rng.choice([-vol, 0.0, vol])
    market_noise = rng.choice([-vol, 0.0, vol])
    # Quantities remain multiples of the simulator's lot size.
    quantity = rng.randint(1, 5) * LOT_SIZE
    return {
        "fair_value_change": fair_change,
        "market_noise": market_noise,
        "trader_index": rng.randrange(4),
        "maintenance_draw": rng.random(),
        "maintenance_order_draw": rng.random(),
        "quantity": quantity,
        "liquidity_multiplier": max(1, int(liq)),
        "action": rng.choice(["MARKET_BUY", "MARKET_SELL", "LIMIT_BUY", "LIMIT_SELL"]),
    }

def add_future_labels(df, prices):
    for horizon in HORIZONS:
        returns, directions = [], []

        for row in df.itertuples():
            future_idx = int(row.time_step) - 1 + horizon

            if future_idx >= len(prices):
                returns.append(np.nan)
                directions.append(np.nan)
                continue

            base = prices[int(row.time_step) - 1]
            future = prices[future_idx]

            ret = future / base - 1.0 if base > 0 else np.nan
            returns.append(ret)

            tick_deadband = TICK_SIZE / max(base, 1e-12)
            volatility = max(float(row.realized_volatility_10), 0.0)

            volatility_deadband = (
                LABEL_VOLATILITY_MULTIPLIER
                * volatility
                * math.sqrt(horizon)
            )

            deadband = max(tick_deadband, volatility_deadband)

            directions.append(
                0 if ret < -deadband
                else (2 if ret > deadband else 1)
            )

        df[f"future_return_{horizon}"] = returns
        df[f"direction_{horizon}"] = directions

    return df

def generate_episode(seed: int, steps: int = 256,
                     regime_name: Optional[str] = None) -> pd.DataFrame:
    if steps < max(HORIZONS) + 2:
        raise ValueError(f"steps must be at least {max(HORIZONS) + 2}")
    rng = random.Random(seed)
    np_rng = np.random.default_rng(seed)
    regime_name = regime_name or rng.choice(list(REGIMES))
    if regime_name not in REGIMES:
        raise ValueError(f"Unknown regime: {regime_name}")
    regime = dict(REGIMES[regime_name])

    book = OrderBook(tick_size=TICK_SIZE, lot_size=LOT_SIZE)
    personalities = ["passive", "aggressive", "random", "random"]
    traders = [
        NoiseTrader(f"NT{i+1}", personalities[i], seed=seed * 10 + i + 1)
        for i in range(4)
    ]
    informed = InformedTrader("IT1", threshold=regime["informed"], max_inventory=100)
    book.add_limit_buy(98.0, LOT_SIZE, "SEED_BID")
    book.add_limit_sell(102.0, LOT_SIZE, "SEED_ASK")

    market_price = 100.0
    fair_value = 100.0
    book.reference_price_history.append(market_price)
    previous_flow = 0.0
    external_bid_id = external_ask_id = None
    records = []
    step_trade_stats = []
    regime_history = []
    initial_price = market_price
    regime_names = list(REGIMES)
    current_regime_name = regime_name

    for t in range(1, steps + 1):
        # Occasional regime changes create non-stationary episodes.
        if t > 1 and rng.random() < 0.025:
            current_regime_name = rng.choice(regime_names)
            regime = dict(REGIMES[current_regime_name])
        event = _make_event(rng, regime, t, steps, fair_value,
                            initial_price, current_regime_name)
        fair_value += event["fair_value_change"]

        if external_bid_id is not None:
            book.cancel_order(external_bid_id, "LIQUIDITY")
        if external_ask_id is not None:
            book.cancel_order(external_ask_id, "LIQUIDITY")

        bid_price = round(round((market_price - 2.0) / TICK_SIZE) * TICK_SIZE, 8)
        ask_price = round(round((market_price + 2.0) / TICK_SIZE) * TICK_SIZE, 8)
        quantity = LOT_SIZE * int(event["liquidity_multiplier"])
        bid_report = book.add_limit_buy(bid_price, quantity, "LIQUIDITY")
        ask_report = book.add_limit_sell(ask_price, quantity, "LIQUIDITY")
        external_bid_id, external_ask_id = bid_report["order_id"], ask_report["order_id"]

        feat = _features(book, previous_flow, fair_value, regime, step_trade_stats)
        trade_start_index = len(book.trade_history)
        if feat is not None:
            feat.update({
                "episode_id": int(seed),
                "time_step": int(t),
                "regime": current_regime_name,
                "reference_price": float(market_price),
                "fair_value": float(fair_value),
            })
            records.append(feat)

        trader = traders[event["trader_index"]]
        noise_report = trader.step(book, event)
        informed_report = informed.step(book, fair_value)
        reports = [
            (trader.trader_id, noise_report, getattr(trader, "last_action", None)),
            (informed.trader_id, informed_report, getattr(informed, "last_action", None)),
        ]
        previous_flow = float(calculate_net_order_flow(reports))
        step_trades = book.trade_history[trade_start_index:]
        signed_volume = 0.0
        for trade in step_trades:
            qty = float(trade.get("quantity", 0.0))
            buyer_id = str(trade.get("buyer", ""))
            seller_id = str(trade.get("seller", ""))
            if buyer_id.startswith(("NT", "IT")):
                signed_volume += qty
            if seller_id.startswith(("NT", "IT")):
                signed_volume -= qty
        step_trade_stats.append({
            "count": len(step_trades),
            "signed_volume": signed_volume,
        })
        market_price = float(update_market_price(
            market_price, previous_flow, noise=event["market_noise"]
        ))
        book.reference_price_history.append(market_price)
        regime_history.append(current_regime_name)

    prices = [float(x) for x in book.reference_price_history]
    df = pd.DataFrame(records)
    if df.empty:
        return df
    # Generate future-return and direction labels.
    df = add_future_labels(df, prices)
    return df


def generate_dataset(episodes: int = 500, steps: int = 256,
                     seed_start: int = 10000,
                     output_dir: str = "marketlab_data",
                     save_episodes: bool = False) -> pd.DataFrame:
    if episodes < 10:
        raise ValueError("Use at least 10 episodes for meaningful grouped splits.")
    os.makedirs(output_dir, exist_ok=True)
    frames = []
    for i in range(episodes):
        seed = seed_start + i
        # Cycle regimes for coverage while retaining stochastic transitions.
        regime = list(REGIMES)[i % len(REGIMES)]
        with contextlib.redirect_stdout(io.StringIO()):
            frame = generate_episode(seed, steps, regime)
        if not frame.empty:
            frames.append(frame)
        if (i + 1) % 25 == 0 or i + 1 == episodes:
            print(f"Generated {i+1}/{episodes} episodes")
    if not frames:
        raise RuntimeError("No observations generated.")
    data = pd.concat(frames, ignore_index=True)
    data = data.replace([np.inf, -np.inf], np.nan)
    data = data.dropna(subset=[f"direction_{h}" for h in HORIZONS]).copy()
    for h in HORIZONS:
        data[f"direction_{h}"] = data[f"direction_{h}"].astype("int64")
    data.to_csv(os.path.join(output_dir, "marketlab_market_states.csv"), index=False)
    metadata = {
        "episodes": int(data["episode_id"].nunique()),
        "rows": int(len(data)),
        "steps_per_episode": int(steps),
        "features": FEATURE_COLUMNS,
        "horizons": list(HORIZONS),
        "regimes": REGIMES,
        "source": "MarketLab synthetic simulator; not real market data",
    }
    with open(os.path.join(output_dir, "metadata.json"), "w") as f:
        json.dump(metadata, f, indent=2)
    if save_episodes:
        for episode_id, group in data.groupby("episode_id"):
            group.to_csv(os.path.join(output_dir, f"episode_{episode_id}.csv"), index=False)
    print(f"Saved {len(data):,} rows from {data['episode_id'].nunique()} episodes.")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--episodes", type=int, default=500)
    parser.add_argument("--steps", type=int, default=256)
    parser.add_argument("--seed-start", type=int, default=10000)
    parser.add_argument("--output-dir", default="marketlab_data")
    parser.add_argument("--save-episodes", action="store_true")
    args = parser.parse_args()
    generate_dataset(args.episodes, args.steps, args.seed_start,
                     args.output_dir, args.save_episodes)
