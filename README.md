# MarketLab

MarketLab is an interactive financial-market simulation and research platform.
It combines a limit order book, market participants, market-making strategies,
microstructure exploration, volatility research and a new from-scratch
financial sequence-model research pipeline.

## Existing platform

- Price-time-priority limit order book and order execution.
- Market, limit and cancellation workflows, partial fills and accounting.
- Noise and informed traders.
- Avellaneda–Stoikov and fixed-spread market makers.
- Strategy comparisons and market-condition experiments.
- Streamlit Order Book Explorer and Market Making learning modules.
- Existing Random Forest price-direction and volatility research pipelines.

## New: MarketLab Intelligence Engine v1

The added Intelligence Engine extends the existing simulator without replacing
it. It provides:

- A reproducible multi-regime synthetic market episode generator.
- Order-book and market-state feature sequences.
- Multi-horizon DOWN / FLAT / UP and return labels.
- An encoder-only Transformer initialized from scratch.
- Episode-level train/validation/test separation.
- Training-only feature normalization and early stopping.
- Held-out evaluation and classical model benchmarks.
- A Streamlit Intelligence Engine page.

Read `MARKETLAB_INTELLIGENCE_README.md` for the full instructions, design
choices and research limitations.

## Installation

Use Python 3.9 or newer. From the project directory:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

On Windows, activate with `.venv\\Scripts\\activate`.

## Run MarketLab

```bash
streamlit run app.py
```

The sidebar now includes:
- Home
- Order Book Explorer
- Market Making
- Intelligence Engine

## Run the Intelligence Engine end to end

For an initial research run:

```bash
python run_marketlab_intelligence.py --episodes 500 --steps 256 --epochs 30
```

For a quick smoke run:

```bash
python run_marketlab_intelligence.py --episodes 20 --steps 128 --epochs 2 --sequence-length 16 --batch-size 64 --data-dir marketlab_data_smoke --model-dir marketlab_models_smoke
```

## Run tests

```bash
pytest -q
```

## Important research boundary

The new neural model is trained on synthetic data from MarketLab's simulator.
This is a controlled experimental environment, not real exchange data. Good
synthetic holdout results do not establish real-world trading predictability.
The existing Random Forest remains a benchmark. Model-to-strategy integration
should follow rigorous evaluation rather than assuming that a higher prediction
score necessarily improves trading P&L.
