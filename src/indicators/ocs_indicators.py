from __future__ import annotations
import numpy as np
import geopandas as gpd
import pandas as pd
from src.indicators.base import IndicatorGroup, Spec


class IndicatorsOcs(IndicatorGroup):
    """Land-cover (OCS) indicators. OCS classes are grouped on the first `ocs_group_length` (3) characters
    of `ocs_class_column` (code_us): US1 ... US6."""

    NAME = "ocs"
    SPECS = [
        Spec("res_cover_ratio", "Residential cover", "Share of the IRIS area in the residential OCS group (US5)", "ratio", ("ocs",)),
        Spec("land_use_mix", "Land-use mix", "Shannon entropy of OCS groups, divided by ln(number of groups)", "index", ("ocs",)),
    ]

    def _inter(self, ctx):
        """OCS groups intersected with the IRIS (computed once per year)."""
        if "inter" not in ctx:
            ocs = self.layer(ctx, "ocs")
            col = self.config.get("ocs_class_column", "code_us")
            if col not in ocs.columns:
                self.logger.error(self, "_inter", f"OCS column '{col}' not found: {list(ocs.columns)}", KeyError)
            n = int(self.config.get("ocs_group_length", 3))
            o = ocs[[col, "geometry"]].copy()
            o["group"] = o[col].astype(str).str[:n]
            o["geometry"] = o.geometry.make_valid()
            inter = gpd.overlay(o[["group", "geometry"]], self.b.iris[["ID", "geometry"]], how="intersection", keep_geom_type=True)
            inter["area"] = inter.geometry.area
            ctx["inter"] = inter
        return ctx["inter"]

    def ind_res_cover_ratio(self, ctx):
        inter = self._inter(ctx)
        res = self.config.get("ocs_residential_group", "US5")
        area = inter.loc[inter["group"] == res].groupby("ID")["area"].sum()
        iris = self.b.iris.set_index("ID")
        return area.reindex(iris.index).fillna(0.0) / iris.geometry.area

    def ind_land_use_mix(self, ctx):
        inter = self._inter(ctx)
        by = inter.groupby(["ID", "group"])["area"].sum().reset_index()
        by["p"] = by["area"] / by.groupby("ID")["area"].transform("sum")
        k = by["group"].nunique()
        if k < 2:
            return pd.Series(np.nan, index=self.b.iris["ID"])
        by["h"] = -by["p"] * np.log(by["p"].where(by["p"] > 0))
        return by.groupby("ID")["h"].sum() / np.log(k)
