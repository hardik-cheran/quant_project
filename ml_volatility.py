
import numpy as np
import pandas as pd


def create_volatility_dataset(prices, window=20):
    """
    Create a supervised-learning dataset for next-step
    volatility forecasting.

    Features use information available at time t.
    Target is the realised volatility over the next
    'window' returns.
    """

    prices = np.asarray(prices, dtype=float)

    if prices.ndim != 1:
        raise ValueError("Prices must be a one-dimensional array.")

    if len(prices) < 2 * window + 2:
        raise ValueError("Not enough prices to create the dataset.")

    if not np.all(np.isfinite(prices)) or np.any(prices <= 0):
        raise ValueError("Prices must be finite and positive.")

    returns = np.diff(np.log(prices))

    data = []

    for t in range(window, len(returns) - window + 1):

        past_returns = returns[t-window:t]

        # Features: information available at time t
        features = {
            "return_1": returns[t-1],
            "return_5": np.sum(returns[t-5:t]),
            "return_10": np.sum(returns[t-10:t]),
            "rolling_volatility": np.std(past_returns),
            "mean_absolute_return": np.mean(np.abs(past_returns)),
            "squared_return_mean": np.mean(past_returns ** 2),
        }

        # Target: volatility over the NEXT window of returns
        future_returns = returns[t:t+window]
        target = np.std(future_returns)

        data.append({
            **features,
            "target_volatility": target
        })

    return pd.DataFrame(data)


if __name__ == "__main__":

    rng = np.random.default_rng(42)

    # Simulated price series with two volatility regimes
    returns = np.concatenate([
        rng.normal(0, 0.005, 250),
        rng.normal(0, 0.020, 250)
    ])

    prices = 100 * np.exp(np.cumsum(np.concatenate([[0], returns])))

    dataset = create_volatility_dataset(prices)

    print("\nDataset preview:")
    print(dataset.head())

    print("\nDataset shape:", dataset.shape)
    print("\nFeature columns:", list(dataset.columns[:-1]))
    print("\nTarget column:", dataset.columns[-1])
