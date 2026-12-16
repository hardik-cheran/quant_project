
import joblib
import pandas as pd

from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

# Load dataset
df = pd.read_csv("order_flow_dataset.csv")

FEATURES = [
    "mid_price_deviation",
    "spread_pct",
    "order_book_imbalance",
    "bid_depth_5_log",
    "ask_depth_5_log",
    "depth_imbalance",
    "return_1",
    "return_5",
    "return_10",
    "previous_net_order_flow_norm"
]

X = df[FEATURES]
y = df["target"]

# Train the model
model = Pipeline([
    ("imputer", SimpleImputer(strategy="median")),
    ("classifier", RandomForestClassifier(
        n_estimators=300,
        max_depth=6,
        min_samples_leaf=10,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1
    ))
])

model.fit(X, y)

# Save trained model and feature order
joblib.dump(
    {"model": model, "features": FEATURES},
    "price_direction_model.pkl"
)

print("MODEL TRAINED SUCCESSFULLY")
print("Training samples:", len(X))
print("Saved: price_direction_model.pkl")
