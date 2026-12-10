from __future__ import annotations
import numpy as np
import pandas as pd

KEEP = ("ID", "year", "geometry")


class Normalizer:
    """Normalise the indicators of final/iris_indicators according to config `map_norm`
    (keys `list_norm_<method>` of config.txt).

    Methods:
        none      : value unchanged
        val_<X>   : value / indicator X of the same IRIS and year (val_pop -> / pop, val_household -> / household,
                    val_employed -> / employed). X must be in list_indicators. X <= 0 gives NaN.
        minmax    : (x - min) / (max - min). `norm_minmax_scope` = global (all years, default) | year.
    Column names never change. Denominators are always the RAW (not normalised) values.

    Outputs (final/):
        iris_indicators_norm, iris_indicators_norm_<year>   same columns as iris_indicators
        indicator_metadata_norm                              metadata + NORMALIZATION, DENOMINATOR, SCOPE, FORMULA
        normalization_parameters                             min / max / denominator actually used
    """

    def __init__(self, config, files):
        self.config = config
        self.files = files
        self.logger = config.logger

    def method_map(self):
        mp = getattr(self.config, "map_norm", None)
        if not mp:
            self.logger.error(self, "method_map", "no list_norm_<method> key in config.txt", KeyError)
        out = {}
        for method, cols in mp.items():
            if method not in ("none", "minmax") and not method.startswith("val_"):
                self.logger.error(self, "method_map", f"unknown normalisation method '{method}' "
                                  f"(use none, minmax or val_<indicator>)", KeyError)
            for c in cols:
                if c in KEEP:
                    continue
                if c in out and out[c] != method:
                    self.logger.error(self, "method_map", f"'{c}' is in two methods: {out[c]} and {method}", ValueError)
                out[c] = method
        return out

    @staticmethod
    def _num(s):
        return pd.to_numeric(s, errors="coerce").replace([np.inf, -np.inf], np.nan)

    def run(self):
        panel = self.files.read_stage("iris_indicators", "final")
        meta = self.files.read_stage("indicator_metadata", "final")
        names = [c for c in meta["COD_VAR"] if c in panel.columns]
        mm = self.method_map()

        unmapped = [n for n in names if n not in mm]
        if unmapped:
            self.logger.warning(self, "run", f"indicators not in any list_norm_*: {unmapped} -> left unchanged")

        denoms = sorted({m[4:] for n, m in mm.items() if n in names and m.startswith("val_")})
        missing = [d for d in denoms if d not in panel.columns]
        if missing:
            self.logger.error(self, "run", f"denominators {missing} are not in iris_indicators: "
                              f"add them to list_indicators and run compute/indicators first", KeyError)

        raw = pd.DataFrame(panel).copy()
        out = panel.copy()
        scope = str(self.config.get("norm_minmax_scope", "global")).lower()
        if scope not in ("global", "year"):
            self.logger.error(self, "run", "norm_minmax_scope must be global or year", ValueError)
        params, rows = [], []

        for n in names:
            m = mm.get(n, "unmapped")
            x = self._num(raw[n])
            den, sc, formula = "", "", "x"
            if m in ("none", "unmapped"):
                res = x
            elif m == "minmax":
                sc = scope
                if scope == "year":
                    g = x.groupby(raw["year"])
                    mn, mx = g.transform("min"), g.transform("max")
                    for y, sub in x.groupby(raw["year"]):
                        params.append(dict(indicator=n, method=m, denominator="", scope=sc, year=y, min=sub.min(), max=sub.max()))
                else:
                    mn, mx = pd.Series(x.min(), index=x.index), pd.Series(x.max(), index=x.index)
                    params.append(dict(indicator=n, method=m, denominator="", scope=sc, year="all", min=x.min(), max=x.max()))
                rng = (mx - mn).where((mx - mn) > 0)
                res = (x - mn) / rng
                formula = "(x - min) / (max - min)"
                if res.isna().sum() > x.isna().sum():
                    self.logger.warning(self, "run", f"{n}: max == min in some groups -> NaN")
            else:
                den = m[4:]
                d = self._num(raw[den])
                res = x / d.where(d > 0)
                formula = f"x / {den}"
                params.append(dict(indicator=n, method=m, denominator=den, scope="", year="all", min=np.nan, max=np.nan))
            out[n] = res.replace([np.inf, -np.inf], np.nan).values
            rows.append(dict(COD_VAR=n, NORMALIZATION=m, DENOMINATOR=den, NORM_SCOPE=sc, NORM_FORMULA=formula,
                             NORM_RANGE={"none": "raw", "unmapped": "raw", "minmax": "[0, 1]"}.get(m, f"share of {den}")))

        self.logger.log(self, "run", f"{len(names)} indicators normalised")
        meta_norm = meta.merge(pd.DataFrame(rows), on="COD_VAR", how="left")
        is_geo = "geometry" in out.columns and hasattr(out, "crs")
        self.files.write("iris_indicators_norm", out, stage="final", gpkg=is_geo)
        if self.config.get_bool("panel_per_year", True):
            for y in sorted(out["year"].unique()):
                self.files.write(f"iris_indicators_norm_{y}", out[out["year"] == y].reset_index(drop=True),
                                 stage="final", gpkg=is_geo)
        self.files.write("indicator_metadata_norm", meta_norm, stage="final", parquet=False)
        self.files.write("normalization_parameters", pd.DataFrame(params), stage="final", parquet=False)
        return out
