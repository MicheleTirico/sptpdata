import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.tools.config import Config
from src.pipeline import Pipeline, STEPS

ap = argparse.ArgumentParser()
ap.add_argument("--config", default=str(Path(__file__).with_name("config.txt")))
ap.add_argument("--steps", nargs="*", default=None, choices=STEPS,
                help="overrides list_steps of config.txt")
a = ap.parse_args()

Pipeline(Config(a.config)).run(a.steps)
