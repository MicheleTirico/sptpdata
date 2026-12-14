"""Analysis of the final dataset.

python run/run_analysis.py                   summaries, maps (raw AND normalised)
python run/run_analysis.py --norm            summaries on the normalised dataset
python run/run_analysis.py --steps maps      only some steps: summaries maps
python run/run_analysis.py --steps maps --years 2017 2022 --indicators pop med
Maps: figures/maps/<year>/<raw|norm>/<indicator>.png (colours and classes: map_* keys of config.txt).
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.tools.config import Config
from src.analysis import UnivariateSummaries, SpatialAnalysis

STEPS = ["summaries", "maps"]

ap = argparse.ArgumentParser()
ap.add_argument("--config", default=str(Path(__file__).with_name("config.txt")))
ap.add_argument("--norm", action="store_true", help="summaries on final/iris_indicators_norm")
ap.add_argument("--steps", nargs="*", choices=STEPS, default=STEPS)
ap.add_argument("--years", nargs="*", type=int, default=None, help="maps: years (default: years of config.txt)")
ap.add_argument("--indicators", nargs="*", default=None, help="maps: indicators (default: all)")
a = ap.parse_args()
cfg = Config(a.config)

if "summaries" in a.steps:
    UnivariateSummaries(cfg, a.norm).by_year()

if "maps" in a.steps:
    for norm in (False, True):
        try:
            SpatialAnalysis(cfg, norm).maps(indicators=a.indicators, years=a.years)
        except FileNotFoundError:
            cfg.logger.warning(None, "maps", "normalised dataset not found: run the step normalize first")
