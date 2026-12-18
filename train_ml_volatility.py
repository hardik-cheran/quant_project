
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score
from sklearn.dummy import DummyRegressor

from ml_volatility import create_volatility_dataset


# 1. Generate reproducible market data
rng = np.random.default_rng(42)

returns = np.concatenate([
    rng.normal(0, 0.005, 250),
    rng.normal(0, 0.020, 250)
])

prices = 100 * np.exp(
    np.cumsum(np.concatenate([[0], returns]))
)

# 2. Create supervised-learning dataset
dataset = create_volatility_dataset(prices, window=20)

X = dataset.drop(columns=["target_volatility"])
y = dataset["target_volatility"]

# 3. Chronological train/test split with a 20-observation embargo
split = int(len(dataset) * 0.8)
embargo = 20

X_train = X.iloc[:split - embargo]
X_test = X.iloc[split:]

y_train = y.iloc[:split - embargo]
y_test = y.iloc[split:]

# 4. Train Random Forest
model = RandomForestRegressor(
    n_estimators=300,
    max_depth=5,
    min_samples_leaf=5,
    random_state=42,
    n_jobs=1
)

model.fit(X_train, y_train)

# 5. Generate predictions
predictions = model.predict(X_test)

# 6. Baseline: predict the training-set average
baseline = DummyRegressor(strategy="mean")
baseline.fit(X_train, y_train)

baseline_predictions = baseline.predict(X_test)

# 7. Evaluate
print("\n========== RANDOM FOREST RESULTS ==========")

print("Test observations:", len(y_test))

print("\nRandom Forest:")
print("MSE:", mean_squared_error(y_test, predictions))
print("MAE:", mean_absolute_error(y_test, predictions))
print("R²:", r2_score(y_test, predictions))

print("\nBaseline:")
print("MSE:", mean_squared_error(y_test, baseline_predictions))
print("MAE:", mean_absolute_error(y_test, baseline_predictions))
print("R²:", r2_score(y_test, baseline_predictions))

# 8. Feature importance
print("\n========== FEATURE IMPORTANCE ==========")

for feature, importance in sorted(
    zip(X.columns, model.feature_importances_),
    key=lambda item: item[1],
    reverse=True
):
    print(f"{feature}: {importance:.4f}")
