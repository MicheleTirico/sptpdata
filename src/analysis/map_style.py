from __future__ import annotations
import re
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

HEX6 = re.compile(r"^[0-9a-fA-F]{6}$")
SCHEMES = ("quantiles", "equal_interval", "natural_breaks")


class MapStyle:
    """Discrete-colour choropleth: settings read from config.txt, class limits and drawing.
    Used by SpatialAnalysis.map / SpatialAnalysis.maps.


    config.txt keys (all optional, see docs/maps.md):
        map_n_classes=5                       number of classes = number of colours
        list_map_colors=ffffb2 fecc5c ...     one colour per class, light -> dark (hex WITHOUT '#', or a matplotlib name)
        map_cmap=YlOrRd                       used to build the colours when list_map_colors is absent
        map_classification=quantiles          quantiles | equal_interval | natural_breaks
        map_breaks_scope=global               global = same classes for every year (maps comparable) | year
        map_n_classes_<indicator>, list_map_colors_<indicator>, map_classification_<indicator>   per-indicator override
        map_missing_color=lightgrey  map_edge_color=white  map_edge_width=0.2  map_dpi=200  map_figsize=8
    """

    def __init__(self, config):
        self.config = config
        self.logger = config.logger

    # ---- settings ------------------------------------------------------
    def _colour(self, c):
        c = str(c).strip()
        c = "#" + c if HEX6.match(c) else c
        try:
            matplotlib.colors.to_rgba(c)
        except ValueError:
            self.logger.error(self, "_colour", f"'{c}' is not a colour: use a hex code without '#' (fef0d9) or a "
                              f"matplotlib colour name (lightgrey)", ValueError)
        return c

    def settings(self, ind):
        """(colours, scheme) of an indicator: per-indicator keys first, then the global ones."""
        get = self.config.get
        own_colors = get(f"list_map_colors_{ind}")
        colors = own_colors or get("list_map_colors")
        n_key = get(f"map_n_classes_{ind}")
        n = int(n_key if n_key is not None else get("map_n_classes", 5))
        if colors:
            colors = [self._colour(c) for c in colors]
            if own_colors and n_key is None:
                n = len(colors)
            elif len(colors) != n:
                self.logger.error(self, "settings", f"{ind}: map_n_classes={n} but {len(colors)} colours in the list "
                                  f"(list_map_colors{'_' + ind if own_colors else ''})", ValueError)
        else:
            cmap = plt.get_cmap(get("map_cmap", "YlOrRd"))
            colors = [matplotlib.colors.to_hex(cmap(v)) for v in np.linspace(0.15, 0.95, n)]
        if n < 2:
            self.logger.error(self, "settings", f"{ind}: map_n_classes must be >= 2", ValueError)
        scheme = str(get(f"map_classification_{ind}") or get("map_classification", "quantiles")).lower()
        if scheme not in SCHEMES:
            self.logger.error(self, "settings", f"map_classification={scheme}: use one of {SCHEMES}", ValueError)
        return colors, scheme

    # ---- classes -------------------------------------------------------
    def inner_breaks(self, values, n, scheme):
        """Upper bounds of the first n-1 classes (class i = ]b[i-1], b[i]], the first one includes the minimum)."""
        v = np.asarray(values, dtype=float)
        v = v[np.isfinite(v)]
        if scheme == "equal_interval":
            b = np.linspace(v.min(), v.max(), n + 1)[1:-1]
        elif scheme == "natural_breaks":
            try:
                import mapclassify
                b = np.asarray(mapclassify.FisherJenks(v, k=min(n, len(np.unique(v)))).bins)[:-1]
            except ImportError:
                self.logger.warning(self, "inner_breaks", "natural_breaks needs mapclassify (pip install mapclassify): "
                                    "quantiles used")
                b = np.quantile(v, np.linspace(0, 1, n + 1)[1:-1])
        else:
            b = np.quantile(v, np.linspace(0, 1, n + 1)[1:-1])
        b = np.unique(np.round(b, 10))
        return b[(b > v.min()) & (b < v.max())]

    @staticmethod
    def _fmt(x, span):
        if abs(span) >= 100:
            return f"{x:,.0f}".replace(",", " ")
        if abs(span) >= 5:
            return f"{x:.1f}"
        return f"{x:.3g}"

    # ---- drawing -------------------------------------------------------
    def draw(self, g, ind, year, colors, edges, title, subtitle, path):
        """g: GeoDataFrame of one year with column `ind`; edges = [min, b1, ..., max]."""
        get = self.config.get
        x = pd.to_numeric(g[ind], errors="coerce").replace([np.inf, -np.inf], np.nan).to_numpy(float)
        inner = np.asarray(edges[1:-1])
        cls = np.where(np.isnan(x), -1, np.digitize(np.nan_to_num(x), inner, right=True))
        missing = get("map_missing_color", "lightgrey")
        face = [colors[c] if c >= 0 else missing for c in cls]
        size = float(get("map_figsize", 8))
        fig, ax = plt.subplots(figsize=(size, size))
        g.plot(ax=ax, color=face, edgecolor=get("map_edge_color", "white"), linewidth=float(get("map_edge_width", 0.2)))
        ax.set_axis_off()
        span = edges[-1] - edges[0]
        handles = []
        for i, col in enumerate(colors):
            k = int((cls == i).sum())
            handles.append(Patch(facecolor=col, edgecolor="grey", linewidth=0.3,
                                 label=f"{self._fmt(edges[i], span)} - {self._fmt(edges[i + 1], span)}  (n={k})"))
        n_na = int((cls == -1).sum())
        if n_na:
            handles.append(Patch(facecolor=missing, edgecolor="grey", linewidth=0.3, label=f"no data  (n={n_na})"))
        ax.legend(handles=handles, loc="lower left", fontsize=8, frameon=True)
        ax.set_title(title, fontsize=12, loc="left")
        if subtitle:
            ax.text(0.0, 1.0, subtitle, transform=ax.transAxes, fontsize=8, va="bottom", color="dimgrey")
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.tight_layout()
        fig.savefig(path, dpi=int(get("map_dpi", 200)))
        plt.close(fig)
