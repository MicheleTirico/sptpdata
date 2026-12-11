from __future__ import annotations
import re
import time
import geopandas as gpd
import numpy as np
import pandas as pd
from src.dataset.dataset import Dataset
from src.dataset.dataset_builder import DatasetBuilder
from src.dataset.validators import check_panel
from src.indicators import GROUPS, resolve_indicators
from src.indicators.summary import describe
from src.normalization import Normalizer
from src.tools.checklist import ResourceChecker
from src.tools.files import nearest_year
from src.tools.report_tex import write_tex

STEPS = ["check", "area", "compute", "indicators", "normalize"]


class Pipeline:
    """check -> area -> compute -> indicators -> normalize

    The steps run by default are `list_steps` of config.txt (all steps if absent); --steps overrides it.

    list_indicators : the ONLY indicators computed. Each indicator belongs to a group of input files
                      (insee, bdtopo, ocs, revenus), see src/indicators.
    compute         : for each group and each computation year, the indicators of the list that are NOT yet in
                      intermediate/ are computed and written in a NEW file (a "part"):
                          indicators_<group>_<year>        first part
                          indicators_<group>_<year>_p01    second part (indicators added later), _p02 ...
                      Indicators already computed are never recomputed (unless overwrite_intermediate=true),
                      except when the stored file has an older format (missing EXTRA columns, e.g. med_source).
    indicators      : for each year of the txt, each group takes its closest computed year; the parts of that
                      year are merged on ID -> final/iris_indicators and final/iris_indicators_<year>.
    normalize       : see src/normalization.py and docs/normalization.md.
    """

    def __init__(self, config):
        self.config = config
        self.logger = config.logger
        self.ds = Dataset(config)
        self.builder = DatasetBuilder(self.ds)
        try:
            self.names, self.by_group = resolve_indicators(config.list_indicators, config)
        except KeyError as exc:
            self.logger.error(self, "__init__", str(exc), KeyError)
        if not self.names:
            self.logger.error(self, "__init__", "list_indicators contains no indicator", ValueError)
        self.groups = {g: GROUPS[g](self.builder) for g in self.by_group}
        self.panel = None
        self.timings = []
        self.failure = None

    def needed_by(self):
        out = {}
        for g, names in self.by_group.items():
            for s in self.groups[g].SPECS:
                if s.name in names:
                    for k in s.needs:
                        out.setdefault(k, []).append(s.name)
        return out

    def timed(self, key, fn):
        """Run one step, keep its duration; a failure is recorded (for the report) and re-raised."""
        t0 = time.time()
        try:
            fn()
        except Exception as exc:
            self.failure = (key, f"{type(exc).__name__}: {exc}")
            self.timings.append((key, time.time() - t0))
            raise
        self.timings.append((key, time.time() - t0))

    def run(self, steps=None):
        steps = steps or self.config.get("list_steps") or STEPS
        bad = [s for s in steps if s not in STEPS]
        if bad:
            self.logger.error(self, "run", f"unknown steps {bad}; available: {STEPS}", ValueError)
        self.config.summary()
        self.timings, self.failure, t_run = [], None, time.time()
        try:
            if "check" in steps:
                self.logger.step("1. Check resources found in the input folder")
                self.timed("check", lambda: ResourceChecker(self.config, self.ds.files, self.needed_by()).check())
            if "area" in steps:
                self.logger.step("2. Study area and IRIS")
                self.timed("area", self.step_area)
            if "compute" in steps:
                self.logger.step("3. Compute the indicators not yet computed")
                self.timed("compute", self.compute)
            if "indicators" in steps:
                self.logger.step("4. Merge the intermediate parts -> final indicators")
                self.timed("indicators", self.build_indicators)
            if "normalize" in steps:
                self.logger.step("5. Normalise the final indicators")
                self.timed("normalize", lambda: Normalizer(self.config, self.ds.files).run())
            self.ds.audit()
        finally:
            self.write_report(steps, time.time() - t_run)

    def step_area(self):
        if self.ds.can_skip("iris_area"):
            self.logger.log(self, "run", "iris_area: intermediate exists, not recomputed")
        else:
            self.builder.build_study_area()
            self.builder.build_iris()

    # ---- intermediate parts -------------------------------------------
    def part_keys(self, gname, cy):
        """{part number: file key} of the intermediate files of a group and computation year."""
        pat = re.compile(rf"^indicators_{re.escape(gname)}{self.tag(cy)}(?:_p(\d+))?\.(csv|parquet)$")
        found = {}
        for p in self.config.intermediate_dir.iterdir():
            m = pat.match(p.name)
            if m:
                found[int(m.group(1) or 0)] = p.name.rsplit(".", 1)[0]
        return dict(sorted(found.items()))

    @staticmethod
    def tag(cy):
        """'' when the group is computed once, without year in the file name (cy None), else '_<year>'."""
        return "" if cy is None else f"_{cy}"

    @classmethod
    def part_name(cls, gname, cy, num):
        base = f"indicators_{gname}{cls.tag(cy)}"
        return base if num == 0 else f"{base}_p{num:02d}"

    def load_parts(self, gname, cy):
        """Merge the parts of a group and year on ID (a later part wins on a duplicated column).
        Returns (DataFrame or None, {indicator: file key})."""
        out, where = None, {}
        for num, key in self.part_keys(gname, cy).items():
            df = self.ds.files.read_stage(key)
            df["ID"] = df["ID"].astype(str)
            new = [c for c in df.columns if c != "ID"]
            for c in new:
                where[c] = key
            out = df if out is None else out.drop(columns=[c for c in new if c in out.columns]).merge(df, on="ID", how="outer")
        return out, where

    def computed_years(self, gname):
        """Computation years found in intermediate/; None (last) = file without year (indicators_<group>)."""
        pat = re.compile(rf"^indicators_{re.escape(gname)}(?:_(\d{{4}}))?(?:_p\d+)?\.(csv|parquet)$")
        found = {(int(m.group(1)) if m.group(1) else None) for p in self.config.intermediate_dir.iterdir() if (m := pat.match(p.name))}
        return sorted(y for y in found if y is not None) + ([None] if None in found else [])

    # ---- step 3 --------------------------------------------------------
    def compute(self):
        for gname, group in self.groups.items():
            wanted = self.by_group[gname]
            years = (group.computation_years(wanted) if hasattr(group, "computation_years")
                     else self.builder.computation_years(group.needs(wanted)))
            if not years:
                self.logger.missing_resource(f"{group.needs(wanted)} (group {gname})", f"{wanted} will be NaN in the final dataset")
                self.ds.note(gname, None, "no data found", str(group.needs(wanted)))
                continue
            self.logger.log(self, "compute", f"{gname}: {len(wanted)} indicators, computation years {years}")
            for cy in years:
                parts = self.part_keys(gname, cy)
                if parts and self.ds.overwrite:
                    for key in parts.values():
                        self.ds.files.delete_stage(key)
                    self.logger.log(self, "compute", f"overwrite_intermediate: {len(parts)} part(s) of {gname}/{cy} deleted")
                    parts = {}
                merged, _ = self.load_parts(gname, cy) if parts else (None, {})
                have = set(merged.columns) if merged is not None else set()
                stale = [n for n in wanted if n in have and any(e not in have for e in group.EXTRA.get(n, []))]
                todo = [n for n in wanted if n not in have or n in stale]
                if stale:
                    self.logger.log(self, "compute", f"{gname}/{cy}: {stale} stored with an older format -> recomputed")
                if not todo:
                    self.logger.log(self, "compute", f"{gname}/{cy}: all requested indicators already computed")
                    self.ds.note(gname, cy, "exists", "")
                    continue
                key = self.part_name(gname, cy, (max(parts) + 1) if parts else 0)
                self.logger.log(self, "compute", f"{key}: new indicators {todo} (already computed: {sorted((have & set(wanted)) - set(stale))})")
                res, used = group.compute(cy, todo)
                self.ds.register(key, res)
                self.ds.note(gname, cy, "computed", f"{key} {todo} | sources {used}")

    # ---- step 4 --------------------------------------------------------
    def build_indicators(self):
        iris = self.builder.iris
        panel = pd.concat([pd.DataFrame({"ID": iris["ID"], "year": y}) for y in self.config.years], ignore_index=True)
        mapping, sources, provenance = [], [], []
        for gname, wanted in self.by_group.items():
            cys = self.computed_years(gname)
            if hasattr(self.groups[gname], "computation_years"):          # files of other years are ignored
                only = self.groups[gname].computation_years(wanted)
                cys = [c for c in cys if c in only]
            loaded = {cy: self.load_parts(gname, cy) for cy in cys}
            undated = None in cys          # group computed ONCE (file without year): it holds a single data year
            data_year = None
            if undated:
                col = f"{gname}_year"      # year of the data, saved in the intermediate file (e.g. bpe_year)
                src0 = loaded[None][0]
                if src0 is not None and col in src0.columns and src0[col].notna().any():
                    data_year = int(src0[col].dropna().iloc[0])
                if data_year is not None and data_year not in self.config.years:
                    self.logger.warning(self, "build_indicators", f"{gname}: data of year {data_year}, which is not in `years` "
                                        f"of config.txt: add {data_year} to years to get its values in the final dataset")
            parts = []
            for y in self.config.years:
                cy = data_year if undated else nearest_year(y, cys)
                use = (data_year is None or y == data_year) if undated else cy is not None
                part = pd.DataFrame({"ID": iris["ID"].values})
                if use:
                    src, where = loaded[None if undated else cy]
                    part = part.merge(src[["ID"] + [n for n in wanted if n in src.columns]], on="ID", how="left")
                    for n in wanted:
                        sources.append(dict(indicator=n, group=gname, year_handled=y, year_computed=cy, file=where.get(n)))
                for n in wanted:
                    if n not in part.columns:
                        part[n] = np.nan
                part["year"] = y
                part[f"year_computed_{gname}"] = cy if (use and cy is not None) else pd.NA
                part[f"year_gap_{gname}"] = (y - cy) if (use and cy is not None) else pd.NA
                mapping.append(dict(group=gname, year_handled=y, year_computed=cy if use else None,
                                    gap=(y - cy) if (use and cy is not None) else None))
                parts.append(part)
            panel = panel.merge(pd.concat(parts, ignore_index=True), on=["ID", "year"], how="left")
            provenance += [f"year_computed_{gname}", f"year_gap_{gname}"]
        panel = panel[["ID", "year"] + self.names + provenance]
        check_panel(panel, self.config.years, self.logger)
        gpanel = gpd.GeoDataFrame(panel.merge(iris[["ID", "geometry"]], on="ID", how="left"),
                                  geometry="geometry", crs=self.config.crs)
        self.ds.files.write("iris_indicators", gpanel, stage="final", gpkg=True)
        if self.config.get_bool("panel_per_year", True):
            for y in self.config.years:
                self.ds.files.write(f"iris_indicators_{y}", gpanel[gpanel["year"] == y].reset_index(drop=True),
                                    stage="final", gpkg=True)
        meta = pd.concat([self.groups[g].metadata(self.by_group[g]) for g in self.by_group], ignore_index=True)
        meta = meta.set_index("COD_VAR").loc[self.names].reset_index()
        self.ds.files.write("year_mapping", pd.DataFrame(mapping), stage="final", parquet=False)
        self.ds.files.write("indicators_sources", pd.DataFrame(sources), stage="final", parquet=False)
        self.ds.files.write("indicator_metadata", meta, stage="final", parquet=False)
        self.ds.files.write("descriptive_statistics", describe(panel, self.names), stage="final", parquet=False)
        self.panel = gpanel
        return gpanel

    def write_report(self, steps=None, total_s=0.0):
        """run_report.md (short) and the LaTeX report of the run (reports/<log name>.tex + final/run_report.tex)."""
        a = pd.DataFrame(getattr(self.ds, "audit_rows", []))
        lines = [f"# Run report - {self.config.project_name}", "", f"Input: {self.config.input_dir}",
                 f"Output: {self.config.output_dir}", f"Final (handling) years: {self.config.years}",
                 f"Study area: {self.config.study_area_column} = {self.config.study_area_id}",
                 f"Indicators: {self.names}", f"CRS: {self.config.crs}", ""]
        if len(a):
            lines += ["## Computation", "", a.to_string(index=False)]
        (self.config.final_dir / "run_report.md").write_text("\n".join(lines), encoding="utf-8")
        try:
            path = write_tex(self, steps or [], self.timings, total_s, self.failure)
            self.logger.log(self, "write_report", f"LaTeX report: {path}")
        except Exception as exc:                     # the report must never hide the real error of the run
            self.logger.warning(self, "write_report", f"LaTeX report not written: {type(exc).__name__}: {exc}")
