
import joblib
import pandas as pd
import numpy as np
from pathlib import Path
from OrderBook import OrderBook


# ============================================================
# LOAD TRAINED MODEL
# ============================================================

MODEL_PATH = Path(__file__).resolve().parent / "price_direction_model.pkl"

if not MODEL_PATH.is_file():
    raise FileNotFoundError(
        f"Trained model not found at: {MODEL_PATH}"
    )

saved = joblib.load(MODEL_PATH)

model = saved["model"]
FEATURES = saved["features"]


# ============================================================
# EXTRACT CURRENT ORDER-BOOK FEATURES
# ============================================================

    
def extract_live_features(book, previous_net_order_flow=0, exclude_trader=None):

    mid_price = book.mid_price(exclude_trader=exclude_trader)
    reference_prices = book.reference_price_history

    if mid_price is None or not reference_prices:
        raise ValueError("Order book does not have enough market data.")

    reference_price = float(reference_prices[-1])

    if reference_price == 0:
        raise ValueError("Reference price cannot be zero.")

    spread = book.spread(exclude_trader=exclude_trader)

    bid_depth = book.get_bid_depth(exclude_trader=exclude_trader)
    ask_depth = book.get_ask_depth(exclude_trader=exclude_trader)

    bid_quantity = sum(level["quantity"] for level in bid_depth[:5])
    ask_quantity = sum(level["quantity"] for level in ask_depth[:5])

    total_depth = bid_quantity + ask_quantity

    order_book_imbalance = (
        (bid_quantity - ask_quantity) / total_depth
        if total_depth > 0 else 0.0
    )

    depth_imbalance = order_book_imbalance

    def recent_return(period):
        if len(reference_prices) <= period:
            return 0.0

        old_price = float(reference_prices[-period - 1])

        if old_price == 0:
            return 0.0

        return (reference_price - old_price) / old_price

    features = {
        "mid_price_deviation":
            (float(mid_price) - reference_price) / reference_price,

        "spread_pct":
            float(spread) / float(mid_price) if spread is not None else 0.0,

        "order_book_imbalance":
            float(book.get_order_book_imbalance(exclude_trader=exclude_trader)),

        "bid_depth_5_log":
            np.log1p(bid_quantity),

        "ask_depth_5_log":
            np.log1p(ask_quantity),

        "depth_imbalance": depth_imbalance,

        "return_1": recent_return(1),
        "return_5": recent_return(5),
        "return_10": recent_return(10),

        "previous_net_order_flow_norm":
            float(previous_net_order_flow) / max(total_depth, 10)
    }

    return pd.DataFrame(
        [[features[name] for name in FEATURES]],
        columns=FEATURES
    )



# ============================================================
# PREDICT PRICE DIRECTION
# ============================================================

def predict_price_direction(book, previous_net_order_flow=0, exclude_trader=None):

    X = extract_live_features(
        book,
        previous_net_order_flow,
        exclude_trader=exclude_trader
    )

    probabilities = model.predict_proba(X)[0]

    class_probabilities = dict(
    zip(model.classes_, probabilities)
)

    probability_down = class_probabilities.get(0, 0.0)
    probability_up = class_probabilities.get(1, 0.0)

    prediction = int(model.classes_[np.argmax(probabilities)])

    direction = "UP" if prediction == 1 else "DOWN"

    return {
        "direction": direction,
        "probability_up": float(probability_up),
        "probability_down": float(probability_down),
        "confidence": float(max(probability_up, probability_down))
    }


# ============================================================
# DEMO
# ============================================================

if __name__ == "__main__":

    book = OrderBook(
        tick_size=0.05,
        lot_size=10
    )

    # Create a simple example order book
    book.add_limit_buy(99.90, 50, "T1")
    book.add_limit_buy(99.85, 40, "T2")

    book.add_limit_sell(100.10, 50, "T3")
    book.add_limit_sell(100.15, 40, "T4")

    book.reference_price_history.append(100.0)

    result = predict_price_direction(book)

    print("\n========== PRICE DIRECTION PREDICTION ==========")

    print("Predicted direction:", result["direction"])
    print(f"Probability UP: {result['probability_up']:.2%}")
    print(f"Probability DOWN: {result['probability_down']:.2%}")
    print(f"Model confidence: {result['confidence']:.2%}")
