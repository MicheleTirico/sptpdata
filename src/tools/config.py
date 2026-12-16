from __future__ import annotations
import datetime
import re
import shutil
import sys
from pathlib import Path
from src.tools.logger import Logger

LIST_MARKERS = ("list", "years")


class Config:
    """Reads a key=value text file. Keys containing 'list' or 'years' become lists
    (separators: ; , or spaces).

    Folders (relative to the config file):
        resources_root/input_folder   -> input_dir   (e.g. ../resources/grenoble/v01)
        output_root/output_folder     -> output_dir  (holds ALL outputs of the run)

    `years`           = years of the FINAL dataset (handling years).
    `list_steps`      = steps run by default (check area compute indicators normalize).
    `list_indicators` = the ONLY indicators computed. Add a name: only this new indicator is computed.
    `list_norm_<m>`   = indicators normalised with method <m>  ->  self.map_norm = {m: [indicators]}
    `list_shared_<n>` = indicators that are the parts of a same whole (e.g. car_no car_one car_at_least_two):
                        their normalised values sum to 1 -> self.shared_groups = {n: [indicators]}. Several lists allowed.
    `list_negative_exclude` = indicators not checked for negative values before normalisation.
    `study_area_id`   = one or several ids (014 012 015).
    `log_per_run`     = true (default): one log file per run, logs/<project>_<script>_<YYYYmmdd_HHMMSS>.log
                        false: one file logs/<project>.log, overwritten at each run.
    The config file is copied at each run into <output_dir>/reports/ with its own name.
    Source files are NOT searched with `years`: they are discovered from the year folders.
    """

    MANDATORY = ["project_name", "input_folder", "output_folder", "crs", "years",
                 "study_area_column", "study_area_id", "list_indicators"]

    def __init__(self, config_path):
        self.config_path = Path(config_path).resolve()
        self.here = self.config_path.parent
        self.config = self.load_config()
        for k, v in self.config.items():
            setattr(self, k, v)
        self.map_norm = {k[len("list_norm_"):]: v for k, v in self.config.items() if k.startswith("list_norm_")}
        self.shared_groups = {k[len("list_shared_"):]: v for k, v in self.config.items() if k.startswith("list_shared_")}
        self.validate()
        self.years = sorted(int(y) for y in self.years)
        resources_root = (self.here / self.config.get("resources_root", "../resources")).resolve()
        output_root = (self.here / self.config.get("output_root", "../output")).resolve()
        self.input_dir = resources_root / self.input_folder
        self.output_dir = output_root / self.output_folder
        self.intermediate_dir = self.output_dir / "intermediate"
        self.final_dir = self.output_dir / "final"
        self.figure_dir = self.output_dir / "figures"
        self.log_dir = self.output_dir / "logs"
        for d in (self.input_dir, self.intermediate_dir, self.final_dir, self.figure_dir, self.log_dir):
            d.mkdir(parents=True, exist_ok=True)
        self.log_file = self.new_log_file()
        self.logger = Logger(self.log_file)
        self.copy_to_output()

    def copy_to_output(self, subdir="reports"):
        """Copy the config file, with its own name, into <output_dir>/<subdir>/ (overwritten at each run)."""
        dst_dir = self.output_dir / subdir
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / self.config_path.name
        shutil.copy2(self.config_path, dst)
        self.logger.log(self, "copy_to_output", f"config copied: {dst}")
        return dst

    def new_log_file(self):
        """logs/<project>_<script>_<date>_<time>.log (one per run); logs/<project>.log if log_per_run=false."""
        if not self.get_bool("log_per_run", True):
            return self.log_dir / f"{self.project_name}.log"
        script = re.sub(r"[^A-Za-z0-9_-]", "_", Path(sys.argv[0]).stem or "run")
        stamp = f"{datetime.datetime.now():%Y%m%d_%H%M%S}"
        path = self.log_dir / f"{self.project_name}_{script}_{stamp}.log"
        n = 1
        while path.exists():                      # two runs in the same second
            n += 1
            path = self.log_dir / f"{self.project_name}_{script}_{stamp}_{n}.log"
        return path

    def load_config(self):
        cfg = {}
        for line in self.config_path.read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if not line or "=" not in line:
                continue
            key, value = (s.strip() for s in line.split("=", 1))
            if any(m in key.lower() for m in LIST_MARKERS):
                cfg[key] = [x for x in re.split(r"[;,\s]+", value) if x]
            else:
                cfg[key] = value
        return cfg

    def validate(self):
        missing = [k for k in self.MANDATORY if k not in self.config]
        if missing:
            raise KeyError(f"Missing mandatory config keys: {missing}")
        for k in ("years", "list_indicators"):
            if not self.config[k]:
                raise ValueError(f"'{k}' is empty in the txt file")

    def get(self, key, default=None):
        return self.config.get(key, default)

    def get_bool(self, key, default=False):
        v = self.config.get(key)
        return default if v is None else str(v).strip().lower() in ("true", "1", "yes", "y", "t")

    def summary(self):
        self.logger.log(self, "summary", f"project={self.project_name} crs={self.crs} final years={self.years}")
        self.logger.log(self, "summary", f"log file={self.log_file}")
        self.logger.log(self, "summary", f"input={self.input_dir}")
        self.logger.log(self, "summary", f"output={self.output_dir}")
        self.logger.log(self, "summary", f"study area {self.study_area_column} = {self.study_area_id}")
        self.logger.log(self, "summary", f"indicators ({len(self.list_indicators)}): {self.list_indicators}")
        for g, members in self.shared_groups.items():
            self.logger.log(self, "summary", f"shared values {g}: {members} (sum = 1 after normalisation)")

    def __getitem__(self, key):
        return getattr(self, key)
