import argparse
import json
from orchestrator import run



def main(argv=None):
    parser = argparse.ArgumentParser(description="Run a checkpoint-supervised OpenHands task.")
    parser.add_argument("goal", nargs="?", help="Task for the planner and worker")
    parser.add_argument("--mode", choices=("docker", "wsl"), default="docker")
    parser.add_argument("--max-reviews", type=int, default=12)
    parser.add_argument("--resume", help="Resume a task checkpoint UUID; resume a paused worker in Canvas first")
    args = parser.parse_args(argv)
    print(json.dumps(run(args.goal, args.mode, args.max_reviews, args.resume), indent=2))


if __name__ == "__main__":
    main()
