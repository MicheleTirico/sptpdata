import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.tools.config import Config
from src.analysis import UnivariateSummaries, TemporalAnalysis, SpatialAnalysis

ap = argparse.ArgumentParser()
ap.add_argument("--config", default=str(Path(__file__).with_name("config.txt")))
ap.add_argument("--norm", action="store_true", help="use final/iris_indicators_norm")
a = ap.parse_args()
cfg = Config(a.config)
UnivariateSummaries(cfg, a.norm).by_year()
TemporalAnalysis(cfg, a.norm).plot_trend()
s = SpatialAnalysis(cfg, a.norm)
for v in s.variables("insee")[:3]:
    print(s.moran(v))
    s.map(v, cfg.years[-1])
