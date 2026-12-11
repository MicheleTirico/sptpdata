from __future__ import annotations
import geopandas as gpd
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from src.analysis.analysis import Analysis
from src.analysis.map_style import MapStyle



class SpatialAnalysis(Analysis):
    """Global/local Moran per year (needs libpysal + esda) and choropleth maps with discrete colours.

    SpatialAnalysis(config)             raw indicators      (final/iris_indicators)
    SpatialAnalysis(config, norm=True)  normalised          (final/iris_indicators_norm)

    maps()          -> <figures>/maps/<year>/<raw|norm>/<indicator>.png for every indicator and year,
                       + maps/maps_index_<raw|norm>.csv
    map(var, year)  -> one map
    Colours, number of classes and classification: keys map_* / list_map_* of config.txt (see MapStyle).
    """

    def __init__(self, config, norm=False):
        super().__init__(config, norm)
        self.norm = norm
        self.variant = "norm" if norm else "raw"
        self.gdf = gpd.read_file(config.final_dir / ("iris_indicators_norm.gpkg" if norm else "iris_indicators.gpkg"))
        self.style = MapStyle(config)
        self.map_index = []

    def _weights(self, g):
        from libpysal.weights import Queen
        w = Queen.from_dataframe(g, silence_warnings=True)
        w.transform = "r"
        return w

    def moran(self, var, years=None):
        from esda.moran import Moran
        rows = []
        for y in years or self.config.years:
            g = self.gdf[self.gdf.year == y].dropna(subset=[var]).reset_index(drop=True)
            if len(g) < 10:
                continue
            m = Moran(g[var], self._weights(g))
            rows.append(dict(year=y, COD_VAR=var, I=m.I, p_sim=m.p_sim, n=len(g)))
        return pd.DataFrame(rows)

    def lisa(self, var, year):
        from esda.moran import Moran_Local
        g = self.gdf[self.gdf.year == year].dropna(subset=[var]).reset_index(drop=True)
        ml = Moran_Local(g[var], self._weights(g))
        g["lisa_q"], g["lisa_p"] = ml.q, ml.p_sim
        return g[["ID", "year", "lisa_q", "lisa_p", "geometry"]]

    # ---- discrete-colour maps --------------------------------------------
    def map(self, var, year, years=None, cmap=None):
        """One map of `var` for `year`. The class limits are those of the whole period (map_breaks_scope=global,
        default) or of the year only. `cmap` (matplotlib name) replaces the colours of the config for this call."""
        cfg = self.config
        years = [int(y) for y in (years or cfg.get("list_map_years") or cfg.years)]
        scope = str(cfg.get("map_breaks_scope", "global")).lower()
        if scope not in ("global", "year"):
            self.logger.error(self, "map", "map_breaks_scope must be global or year", ValueError)
        colors, scheme = self.style.settings(var)
        if cmap:
            cm = plt.get_cmap(cmap)
            colors = [matplotlib.colors.to_hex(cm(v)) for v in np.linspace(0.15, 0.95, len(colors))]
        g = self.gdf[self.gdf["year"] == year].reset_index(drop=True)
        allv = pd.to_numeric(self.gdf[var], errors="coerce").replace([np.inf, -np.inf], np.nan)
        if g.empty or allv[self.gdf["year"] == year].notna().sum() == 0:
            self.logger.warning(self, "map", f"{self.variant}/{var}/{year}: no value -> no map")
            return None
        vals = (allv[self.gdf["year"].isin(years)] if scope == "global" else allv[self.gdf["year"] == year]).dropna()
        inner = self.style.inner_breaks(vals, len(colors), scheme)
        if len(inner) + 1 < len(colors):
            keep = np.linspace(0, len(colors) - 1, len(inner) + 1).round().astype(int)
            colors = [colors[i] for i in keep]
            self.logger.warning(self, "map", f"{self.variant}/{var}: only {len(colors)} distinct classes (few distinct values)")
        edges = [float(vals.min())] + [float(b) for b in inner] + [float(vals.max())]
        meta = self.meta.set_index("COD_VAR")
        lib = meta["LIB_VAR_LONG"].get(var, var) if "LIB_VAR_LONG" in meta else var
        grp = meta["NAME_INDICATOR"].get(var) if "NAME_INDICATOR" in meta else None
        sub = ""
        gcol = f"year_computed_{grp}"
        if gcol in g.columns and g[gcol].notna().any():
            cy = int(pd.to_numeric(g[gcol], errors="coerce").dropna().iloc[0])
            sub = f"source data year: {cy}" + ("" if cy == year else f" (map year {year})")
        if self.norm and "NORM_RANGE" in meta and meta["NORM_RANGE"].get(var):
            sub = (sub + " | " if sub else "") + f"normalised: {meta['NORM_RANGE'].get(var)}"
        path = cfg.figure_dir / "maps" / str(year) / self.variant / f"{var}.png"
        self.style.draw(g, var, year, colors, edges, f"{lib} - {year}", sub, path)
        self.map_index.append(dict(variant=self.variant, year=year, indicator=var, scheme=scheme, n_classes=len(colors),
                                   breaks=";".join(f"{e:.6g}" for e in edges), n_missing=int(g[var].isna().sum()),
                                   file=str(path.relative_to(cfg.figure_dir))))
        return path

    def maps(self, indicators=None, years=None):
        """All maps: every indicator x every year -> figures/maps/<year>/<raw|norm>/<indicator>.png.
        config.txt: list_map_indicators and list_map_years restrict the selection (default: all)."""
        cfg = self.config
        years = [int(y) for y in (years or cfg.get("list_map_years") or cfg.years)]
        wanted = indicators or cfg.get("list_map_indicators")
        inds = [c for c in self.variables() if not wanted or c in wanted]
        self.logger.log(self, "maps", f"{self.variant}: {len(inds)} indicators x {len(years)} years")
        for var in inds:
            for y in years:
                self.map(var, y, years=years)
        idx = pd.DataFrame(self.map_index)
        if len(idx):
            out = cfg.figure_dir / "maps"
            out.mkdir(parents=True, exist_ok=True)
            idx.to_csv(out / f"maps_index_{self.variant}.csv", index=False, sep=";")
        self.logger.log(self, "maps", f"{len(idx)} maps written in {cfg.figure_dir / 'maps'}")
        return idx
