from __future__ import annotations
import geopandas as gpd
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from src.analysis.analysis import Analysis


class SpatialAnalysis(Analysis):
    """Global/local Moran per year (needs libpysal + esda) and choropleth maps."""

    def __init__(self, config, norm=False):
        super().__init__(config, norm)
        self.gdf = gpd.read_file(config.final_dir / ("iris_indicators_norm.gpkg" if norm else "iris_indicators.gpkg"))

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

    def map(self, var, year, cmap="viridis"):
        g = self.gdf[self.gdf.year == year]
        ax = g.plot(column=var, cmap=cmap, legend=True, figsize=(8, 8), missing_kwds={"color": "lightgrey"})
        ax.set_axis_off(); ax.set_title(f"{var} - {year}")
        path = self.config.figure_dir / f"map_{var}_{year}.png"
        plt.tight_layout(); plt.savefig(path, dpi=200); plt.close()
        return path
