"""Controlled CIFAR-100 CRAIG experiment scaffold."""
from __future__ import annotations

import argparse


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--output-dir", default="artifacts")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--epochs", type=int, default=2)
    parser.add_argument("--refresh-epochs", type=int, default=1)
    parser.add_argument("--subset-fraction", type=float, default=0.1)
    parser.add_argument("--max-train-samples", type=int, default=5000)
    parser.add_argument("--max-test-samples", type=int, default=1000)
    parser.add_argument("--download", action="store_true")
    parser.parse_args()
    raise NotImplementedError("Implement full-data, random-subset, and weighted-CRAIG CIFAR-100 arms.")


if __name__ == "__main__":
    main()
