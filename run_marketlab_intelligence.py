"""Run the complete MarketLab Intelligence Engine v1 pipeline."""
import argparse
import os

from marketlab_data_engine import generate_dataset
from train_marketlab_transformer import TrainConfig, main as train
from evaluate_marketlab_transformer import evaluate
from benchmark_marketlab_baselines import run_baselines


def main(args):
    data_path = os.path.join(args.data_dir, "marketlab_market_states.csv")
    if not args.skip_generation or not os.path.exists(data_path):
        generate_dataset(
            episodes=args.episodes, steps=args.steps,
            seed_start=args.seed_start, output_dir=args.data_dir
        )
    config = TrainConfig(
        data_path=data_path,
        output_dir=args.model_dir,
        sequence_length=args.sequence_length,
        batch_size=args.batch_size,
        epochs=args.epochs,
        learning_rate=args.learning_rate,
        seed=args.seed,
    )
    train(config)
    evaluate(
        os.path.join(args.model_dir, "marketlab_transformer_best.pt"),
        data_path,
    )
    run_baselines(data_path, args.model_dir, args.seed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run MarketLab Intelligence Engine end to end.")
    parser.add_argument("--episodes", type=int, default=500)
    parser.add_argument("--steps", type=int, default=256)
    parser.add_argument("--seed-start", type=int, default=10000)
    parser.add_argument("--data-dir", default="marketlab_data")
    parser.add_argument("--model-dir", default="marketlab_models")
    parser.add_argument("--sequence-length", type=int, default=32)
    parser.add_argument("--batch-size", type=int, default=256)
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--learning-rate", type=float, default=0.0003)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--skip-generation", action="store_true")
    main(parser.parse_args())
