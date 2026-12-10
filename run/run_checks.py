import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.tools.config import Config
from src.tools.checklist import ResourceChecker

ap = argparse.ArgumentParser()
ap.add_argument("--config", default=str(Path(__file__).with_name("config.txt")))
ap.add_argument("--init", action="store_true", help="create the empty kind folders (you add the year folders)")
a = ap.parse_args()
cfg = Config(a.config)
cfg.summary()
rc = ResourceChecker(cfg)
if a.init:
    rc.init_structure()
else:
    print(rc.check().to_string(index=False))
