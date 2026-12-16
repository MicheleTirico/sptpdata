from __future__ import annotations
import numpy as np
import pandas as pd
from src.tools.data_checks import fix_negatives, report_negatives, write_report

KEEP = ("ID", "year", "geometry")
SHARED_TOL = 1e-6


class Normalizer:
    """Normalise the indicators of final/iris_indicators according to config `map_norm`
    (keys `list_norm_<method>` of config.txt).

    Methods:
        none      : value unchanged
        val_<X>   : value / indicator X of the same IRIS and year (val_pop -> / pop, val_household -> / household,
                    val_employed -> / employed). X must be in list_indicators. X <= 0 gives NaN.
        minmax    : (x - min) / (max - min). `norm_minmax_scope` = global (all years, default) | year.
    Column names never change. Denominators are always the RAW (not normalised) values.

    Before the normalisation, the negative raw values are set to 0 and listed in
    reports/negative_values_before_normalization.csv (`list_negative_exclude` = indicators not checked).

    Shared values (config keys `list_shared_<name>`): the indicators of a list are the parts of a same whole. After
    the normalisation of each of them, they are divided by their sum, so that for each IRIS and year the sum is 1
    (IRIS with a missing value or a sum of 0 are left unchanged). Report: reports/normalization_shared_values.csv.
    A list may be used with none or val_<X> methods (not minmax); an indicator belongs to one list only.

    Outputs (final/):
        iris_indicators_norm, iris_indicators_norm_<year>   same columns as iris_indicators
        indicator_metadata_norm                              metadata + NORMALIZATION, DENOMINATOR, SCOPE, FORMULA, SHARED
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

    def shared_groups(self, names, mm):
        """{group: [indicators]} from list_shared_<name>, checked."""
        groups = dict(getattr(self.config, "shared_groups", None) or {})
        seen = {}
        for g, members in groups.items():
            if len(members) < 2:
                self.logger.error(self, "shared_groups", f"list_shared_{g}: at least 2 indicators are needed", ValueError)
            absent = [m for m in members if m not in names]
            if absent:
                self.logger.error(self, "shared_groups", f"list_shared_{g}: {absent} are not in list_indicators / the panel", KeyError)
            for m in members:
                if m in seen:
                    self.logger.error(self, "shared_groups", f"'{m}' is in two shared lists: {seen[m]} and {g}", ValueError)
                seen[m] = g
            methods = {mm.get(m, "unmapped") for m in members}
            if "minmax" in methods:
                self.logger.error(self, "shared_groups", f"list_shared_{g}: minmax values are not shares, use none or val_<X>", ValueError)
            if len(methods) > 1:
                self.logger.warning(self, "shared_groups", f"list_shared_{g}: members have different methods {sorted(methods)}")
        return groups

    def apply_shared(self, out, groups):
        """Divide the members of each list by their sum (in place). Returns the report DataFrame."""
        rows = []
        for g, members in groups.items():
            x = out[members].apply(pd.to_numeric, errors="coerce")
            s = x.sum(axis=1, skipna=False)
            new = x.div(s.where(s > 0), axis=0)
            out[members] = new.where(s.gt(0), x)
            after = out[members].apply(pd.to_numeric, errors="coerce").sum(axis=1, skipna=False)
            for y, idx in out.groupby("year").groups.items():
                sy, sa = s.loc[idx], after.loc[idx]
                dev = (sy - 1).abs()
                rows.append(dict(shared_list=g, year=y, indicators=" ".join(members), n_iris=len(idx),
                                 n_incomplete=int(sy.isna().sum()), n_sum_zero=int((sy == 0).sum()),
                                 n_adjusted=int((dev > SHARED_TOL).sum()), max_abs_dev_before=dev.max(),
                                 min_sum_before=sy.min(), max_sum_before=sy.max(),
                                 max_abs_dev_after=(sa[sy > 0] - 1).abs().max()))
        rep = pd.DataFrame(rows)
        if len(rep):
            path = write_report(self.config, "normalization_shared_values", rep)
            for r in rep.itertuples():
                self.logger.log(self, "apply_shared", f"{r.shared_list}/{r.year}: {r.n_adjusted}/{r.n_iris} IRIS rescaled "
                                f"(sum before {r.min_sum_before:.3f}..{r.max_sum_before:.3f}), {r.n_incomplete} incomplete, "
                                f"{r.n_sum_zero} with sum 0")
            self.logger.log(self, "apply_shared", f"shared values report: {path}")
        return rep

    @staticmethod
    def _num(s):
        return pd.to_numeric(s, errors="coerce").replace([np.inf, -np.inf], np.nan)

    def run(self):
        panel = self.files.read_stage("iris_indicators", "final")
        meta = self.files.read_stage("indicator_metadata", "final")
        names = [c for c in meta["COD_VAR"] if c in panel.columns]
        mm = self.method_map()
        shared = self.shared_groups(names, mm)
        shared_of = {m: g for g, ms in shared.items() for m in ms}

        unmapped = [n for n in names if n not in mm]
        if unmapped:
            self.logger.warning(self, "run", f"indicators not in any list_norm_*: {unmapped} -> left unchanged")

        denoms = sorted({m[4:] for n, m in mm.items() if n in names and m.startswith("val_")})
        missing = [d for d in denoms if d not in panel.columns]
        if missing:
            self.logger.error(self, "run", f"denominators {missing} are not in iris_indicators: "
                              f"add them to list_indicators and run compute/indicators first", KeyError)

        # check before normalising: negative raw values -> 0 (iris_indicators itself is not modified)
        exclude = set(self.config.get("list_negative_exclude", []) or [])
        raw, neg = fix_negatives(pd.DataFrame(panel), [n for n in names if n not in exclude], ["ID", "year"])
        report_negatives(self.config, self, neg, "negative_values_before_normalization", "Indicators before normalisation")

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
            if n in shared_of:
                formula += f" ; then / sum({shared_of[n]})"
            rows.append(dict(COD_VAR=n, NORMALIZATION=m, DENOMINATOR=den, NORM_SCOPE=sc, NORM_FORMULA=formula,
                             NORM_SHARED=shared_of.get(n, ""),
                             NORM_RANGE={"none": "raw", "unmapped": "raw", "minmax": "[0, 1]"}.get(m, f"share of {den}")))

        if shared:
            self.apply_shared(out, shared)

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
