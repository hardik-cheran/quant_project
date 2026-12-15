import io
import contextlib

import numpy as np
import pandas as pd

from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.dummy import DummyClassifier
from sklearn.model_selection import GroupKFold
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix,
    roc_auc_score,
    log_loss,
    brier_score_loss,
)

from OrderBook import (
    OrderBook,
    generate_shared_scenario,
    update_market_price,
    calculate_net_order_flow,
)

from NoiseTrader import NoiseTrader
from InformedTrader import InformedTrader


# ============================================================
# CONFIGURATION
# ============================================================

N_SEEDS = 30
PREDICTION_HORIZON = 10

LOT_SIZE = 10
TICK_SIZE = 0.05
N_CV_SPLITS = 3
RANDOM_STATE = 42

FEATURE_COLUMNS = [
    "mid_price_deviation",
    "spread_pct",
    "order_book_imbalance",
    "bid_depth_5_log",
    "ask_depth_5_log",
    "depth_imbalance",
    "return_1",
    "return_5",
    "return_10",
    "previous_net_order_flow_norm",
]


# ============================================================
# FEATURE ENGINEERING
# ============================================================

def calculate_depth(levels, number_of_levels=5):
    return sum(
        float(level["quantity"])
        for level in levels[:number_of_levels]
    )


def calculate_recent_return(prices, periods):
    if len(prices) <= periods:
        return 0.0

    old_price = float(prices[-periods - 1])
    current_price = float(prices[-1])

    if old_price == 0:
        return 0.0

    return (current_price / old_price) - 1.0


def extract_features(book, previous_net_order_flow):
    bid_depth = book.get_bid_depth()
    ask_depth = book.get_ask_depth()

    mid_price = book.mid_price()
    if mid_price is None:
        return None

    reference_prices = book.reference_price_history
    if not reference_prices:
        return None

    reference_price = float(reference_prices[-1])
    if reference_price <= 0:
        return None

    spread = book.spread()
    spread = float(spread) if spread is not None else 0.0

    bid_depth_5 = max(0.0, calculate_depth(bid_depth))
    ask_depth_5 = max(0.0, calculate_depth(ask_depth))
    total_depth = bid_depth_5 + ask_depth_5
    depth_denominator = max(total_depth, float(LOT_SIZE))

    features = {
        # Price levels are represented relatively, not absolutely.
        "mid_price_deviation": (
            float(mid_price) - reference_price
        ) / reference_price,

        "spread_pct": spread / max(abs(float(mid_price)), 1e-12),

        "order_book_imbalance": float(
            book.get_order_book_imbalance()
        ),

        # Log transforms reduce the effect of large depth values.
        "bid_depth_5_log": float(np.log1p(bid_depth_5)),
        "ask_depth_5_log": float(np.log1p(ask_depth_5)),

        "depth_imbalance": (
            (bid_depth_5 - ask_depth_5) / total_depth
            if total_depth > 0 else 0.0
        ),

        "return_1": calculate_recent_return(reference_prices, 1),
        "return_5": calculate_recent_return(reference_prices, 5),
        "return_10": calculate_recent_return(reference_prices, 10),

        # Scale prior-period flow by the currently visible depth.
        "previous_net_order_flow_norm": (
            float(previous_net_order_flow) / depth_denominator
        ),
    }

    values = np.asarray(list(features.values()), dtype=np.float64)
    if not np.isfinite(values).all():
        return None

    return features


# ============================================================
# GENERATE ONE SIMULATION
# ============================================================

def generate_single_simulation(seed):
    book = OrderBook(
        tick_size=TICK_SIZE,
        lot_size=LOT_SIZE,
    )

    # Give each simulation independent trader RNG streams.
    traders = [
        NoiseTrader("NT1", "passive", seed=seed * 10 + 1),
        NoiseTrader("NT2", "aggressive", seed=seed * 10 + 2),
        NoiseTrader("NT3", "random", seed=seed * 10 + 3),
        NoiseTrader("NT4", "random", seed=seed * 10 + 4),
    ]

    informed_trader = InformedTrader(
        "IT1",
        threshold=0.5,
        max_inventory=100,
    )

    book.add_limit_buy(98, 10, "T1")
    book.add_limit_sell(102, 10, "T2")

    market_price = 100.0
    fair_value = 100.0
    book.reference_price_history.append(market_price)

    scenario = generate_shared_scenario(
        seed=seed,
        volatility=0.5,
        liquidity_multiplier=1,
    )

    records = []
    previous_net_order_flow = 0

    external_bid_id = None
    external_ask_id = None

    for t, event in enumerate(scenario, start=1):
        fair_value += event["fair_value_change"]

        # Cancel previous external liquidity.
        if external_bid_id is not None:
            book.cancel_order(external_bid_id, "T1")

        if external_ask_id is not None:
            book.cancel_order(external_ask_id, "T2")

        # Add fresh external liquidity at valid tick prices.
        bid_price = round(
            round((market_price - 2) / TICK_SIZE) * TICK_SIZE,
            8,
        )
        ask_price = round(
            round((market_price + 2) / TICK_SIZE) * TICK_SIZE,
            8,
        )

        quantity = 10 * event["liquidity_multiplier"]

        bid_report = book.add_limit_buy(bid_price, quantity, "T1")
        ask_report = book.add_limit_sell(ask_price, quantity, "T2")

        external_bid_id = bid_report["order_id"]
        external_ask_id = ask_report["order_id"]

        # Capture information available before this step's trading.
        features = extract_features(
            book,
            previous_net_order_flow,
        )

        if features is not None:
            features["seed"] = seed
            features["time_step"] = t
            records.append(features)

        noise_trader = traders[event["trader_index"]]
        noise_report = noise_trader.step(book, event)

        informed_report = informed_trader.step(book, fair_value)

        reports = [
            (
                noise_trader.trader_id,
                noise_report,
                noise_trader.last_action,
            ),
            (
                informed_trader.trader_id,
                informed_report,
                informed_trader.last_action,
            ),
        ]

        net_order_flow = calculate_net_order_flow(reports)

        market_price = update_market_price(
            market_price,
            net_order_flow,
            noise=event["market_noise"],
        )

        book.reference_price_history.append(market_price)
        previous_net_order_flow = net_order_flow

    return records, list(book.reference_price_history)


# ============================================================
# GENERATE COMPLETE DATASET
# ============================================================

def create_order_flow_dataset(
    n_seeds=N_SEEDS,
    horizon=PREDICTION_HORIZON,
):
    all_records = []

    for seed_index in range(n_seeds):
        actual_seed = 1000 + seed_index

        print(
            f"Generating simulation {seed_index + 1}/{n_seeds}"
        )

        with contextlib.redirect_stdout(io.StringIO()):
            records, prices = generate_single_simulation(
                seed=actual_seed
            )

        for record in records:
            time_step = record["time_step"]
            future_index = time_step - 1 + horizon

            if future_index >= len(prices):
                continue

            current_price = float(prices[time_step - 1])
            future_price = float(prices[future_index])

            if current_price <= 0:
                continue

            if future_price > current_price:
                target = 1
            elif future_price < current_price:
                target = 0
            else:
                # Exclude unchanged future prices, as before.
                continue

            record["future_return"] = (
                future_price / current_price
            ) - 1.0
            record["target"] = target
            all_records.append(record)

    dataset = pd.DataFrame(all_records)

    if dataset.empty:
        raise ValueError("Generated dataset is empty.")

    dataset = dataset.sort_values(
        ["seed", "time_step"]
    ).reset_index(drop=True)

    # Defensive validation before any model receives the data.
    if not np.isfinite(
        dataset[FEATURE_COLUMNS].to_numpy(dtype=np.float64)
    ).all():
        raise ValueError("Dataset contains non-finite feature values.")

    return dataset


# ============================================================
# METRICS
# ============================================================

def calculate_metrics(y_true, predictions, probabilities):
    result = {
        "Accuracy": accuracy_score(y_true, predictions),
        "Balanced Accuracy": balanced_accuracy_score(
            y_true, predictions
        ),
        "Precision": precision_score(
            y_true, predictions, zero_division=0
        ),
        "Recall": recall_score(
            y_true, predictions, zero_division=0
        ),
        "F1": f1_score(
            y_true, predictions, zero_division=0
        ),
    }

    if len(np.unique(y_true)) == 2:
        result["ROC-AUC"] = roc_auc_score(
            y_true, probabilities
        )
    else:
        result["ROC-AUC"] = np.nan

    result["Log Loss"] = log_loss(
        y_true,
        np.column_stack([1.0 - probabilities, probabilities]),
        labels=[0, 1],
    )

    result["Brier Score"] = brier_score_loss(
        y_true, probabilities
    )

    return result


# ============================================================
# TRAIN AND EVALUATE WITH SEED-LEVEL CROSS-VALIDATION
# ============================================================

def train_and_evaluate(dataset):
    missing_columns = [
        column for column in FEATURE_COLUMNS
        if column not in dataset.columns
    ]
    if missing_columns:
        raise ValueError(
            f"Dataset is missing features: {missing_columns}"
        )

    X = dataset[FEATURE_COLUMNS].astype(np.float64)
    y = dataset["target"].astype(int)
    groups = dataset["seed"].astype(int)

    if y.nunique() < 2:
        raise ValueError("Dataset contains only one target class.")

    if groups.nunique() < N_CV_SPLITS:
        raise ValueError(
            f"Need at least {N_CV_SPLITS} distinct seeds for "
            "grouped cross-validation."
        )

    if not np.isfinite(X.to_numpy()).all():
        raise ValueError("Feature matrix contains NaN or infinity.")

    cv = GroupKFold(n_splits=N_CV_SPLITS)

    model_factories = {
        "Logistic Regression": lambda: Pipeline([
            ("scaler", StandardScaler()),
            ("model", LogisticRegression(
                C=0.01,
                max_iter=5000,
                solver="lbfgs",
                class_weight="balanced",
                random_state=RANDOM_STATE,
            )),
        ]),

        "Random Forest": lambda: RandomForestClassifier(
            n_estimators=400,
            max_depth=6,
            min_samples_leaf=10,
            class_weight="balanced_subsample",
            random_state=RANDOM_STATE,
            n_jobs=-1,
        ),

        "Majority Baseline": lambda: DummyClassifier(
            strategy="most_frequent"
        ),
    }

    oof_predictions = {
        name: np.full(len(dataset), -1, dtype=int)
        for name in model_factories
    }
    oof_probabilities = {
        name: np.full(len(dataset), np.nan, dtype=float)
        for name in model_factories
    }

    momentum_predictions = np.zeros(len(dataset), dtype=int)

    fold_rows = []
    feature_importances = []
    last_fold_models = {}

    for fold_number, (train_idx, test_idx) in enumerate(
        cv.split(X, y, groups=groups),
        start=1,
    ):
        train_seeds = sorted(groups.iloc[train_idx].unique().tolist())
        test_seeds = sorted(groups.iloc[test_idx].unique().tolist())

        X_train = X.iloc[train_idx]
        y_train = y.iloc[train_idx]
        X_test = X.iloc[test_idx]
        y_test = y.iloc[test_idx]

        if y_train.nunique() < 2:
            raise ValueError(
                f"Fold {fold_number} training data has one class."
            )

        print(f"\n========== FOLD {fold_number} ==========")
        print("Training seeds:", train_seeds)
        print("Held-out seeds:", test_seeds)
        print("Training samples:", len(train_idx))
        print("Testing samples:", len(test_idx))

        for name, factory in model_factories.items():
            model = factory()
            model.fit(X_train, y_train)

            predictions = model.predict(X_test)
            probabilities = model.predict_proba(X_test)[:, 1]

            oof_predictions[name][test_idx] = predictions
            oof_probabilities[name][test_idx] = probabilities
            last_fold_models[name] = model

            metrics = calculate_metrics(
                y_test,
                predictions,
                probabilities,
            )

            fold_rows.append({
                "Fold": fold_number,
                "Model": name,
                **metrics,
            })

            print(f"\n{name}")
            for metric_name, value in metrics.items():
                print(f"{metric_name}: {value:.4f}")

            print("Confusion matrix:")
            print(confusion_matrix(y_test, predictions, labels=[0, 1]))

            if name == "Random Forest":
                feature_importances.append(
                    model.feature_importances_
                )

        # Simple backward-momentum benchmark:
        # positive trailing 10-step return predicts up, otherwise down.
        momentum = dataset.iloc[test_idx]["return_10"].to_numpy()
        momentum_pred = (momentum > 0).astype(int)
        momentum_predictions[test_idx] = momentum_pred

        fold_rows.append({
            "Fold": fold_number,
            "Model": "10-step Momentum",
            **{
                "Accuracy": accuracy_score(y_test, momentum_pred),
                "Balanced Accuracy": balanced_accuracy_score(
                    y_test, momentum_pred
                ),
                "Precision": precision_score(
                    y_test, momentum_pred, zero_division=0
                ),
                "Recall": recall_score(
                    y_test, momentum_pred, zero_division=0
                ),
                "F1": f1_score(
                    y_test, momentum_pred, zero_division=0
                ),
                "ROC-AUC": np.nan,
                "Log Loss": np.nan,
                "Brier Score": np.nan,
            },
        })

    # Every row should be tested exactly once by GroupKFold.
    evaluated_mask = oof_predictions["Logistic Regression"] >= 0
    if not evaluated_mask.all():
        raise RuntimeError(
            "Some observations did not receive out-of-fold predictions."
        )

    overall_rows = []

    for name in model_factories:
        metrics = calculate_metrics(
            y,
            oof_predictions[name],
            oof_probabilities[name],
        )
        overall_rows.append({
            "Model": name,
            **metrics,
        })

    momentum_metrics = {
        "Accuracy": accuracy_score(y, momentum_predictions),
        "Balanced Accuracy": balanced_accuracy_score(
            y, momentum_predictions
        ),
        "Precision": precision_score(
            y, momentum_predictions, zero_division=0
        ),
        "Recall": recall_score(
            y, momentum_predictions, zero_division=0
        ),
        "F1": f1_score(
            y, momentum_predictions, zero_division=0
        ),
        "ROC-AUC": np.nan,
        "Log Loss": np.nan,
        "Brier Score": np.nan,
    }
    overall_rows.append({
        "Model": "10-step Momentum",
        **momentum_metrics,
    })

    results_df = pd.DataFrame(overall_rows)
    fold_results_df = pd.DataFrame(fold_rows)

    print("\n========== OVERALL OUT-OF-FOLD RESULTS ==========")
    print(results_df.to_string(index=False))

    print("\n========== FOLD-LEVEL RESULTS ==========")
    print(fold_results_df.to_string(index=False))

    importance = pd.DataFrame({
        "Feature": FEATURE_COLUMNS,
        "Importance": np.mean(feature_importances, axis=0),
    }).sort_values("Importance", ascending=False)

    print("\n========== AVERAGE RANDOM FOREST FEATURE IMPORTANCE ==========")
    print(importance.to_string(index=False))

    return last_fold_models, results_df, importance, fold_results_df


# ============================================================
# MAIN
# ============================================================

if __name__ == "__main__":
    print("\nGENERATING ORDER-BOOK PRICE-DIRECTION DATASET")

    dataset = create_order_flow_dataset()

    print("\n========== DATASET SUMMARY ==========")
    print("Dataset shape:", dataset.shape)
    print("Number of seeds:", dataset["seed"].nunique())
    print("\nTarget distribution:")
    print(dataset["target"].value_counts().sort_index())
    print("\nFeature preview:")
    print(dataset[FEATURE_COLUMNS].head())

    print("\nTRAINING AND EVALUATING MODELS")
    models, results, importance, fold_results = train_and_evaluate(
        dataset
    )

    dataset.to_csv("order_flow_dataset.csv", index=False)
    results.to_csv("order_flow_cv_results.csv", index=False)
    importance.to_csv(
        "order_flow_feature_importance.csv", index=False
    )
    fold_results.to_csv(
        "order_flow_fold_results.csv", index=False
    )

    print("\nSaved:")
    print("- order_flow_dataset.csv")
    print("- order_flow_cv_results.csv")
    print("- order_flow_feature_importance.csv")
    print("- order_flow_fold_results.csv")
    print("\nPRICE-DIRECTION MODEL EVALUATION COMPLETE")

