from __future__ import annotations
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from src.analysis.analysis import Analysis


class TemporalAnalysis(Analysis):
    def change(self, var, y0, y1, relative=False):
        a = self.year(y0).set_index("ID")[var]
        b = self.year(y1).set_index("ID")[var]
        d = (b - a) / a.where(a != 0) if relative else b - a
        return d.rename(f"d_{var}_{y0}_{y1}").reset_index()

    def mean_trend(self, cols=None):
        return self.panel.groupby("year")[cols or self.variables()].mean()

    def plot_trend(self, cols=None, name="trend"):
        tr = self.mean_trend(cols)
        z = (tr - tr.mean()) / tr.std(ddof=0)
        ax = z.plot(marker="o", figsize=(8, 5))
        ax.set_ylabel("standardised mean")
        ax.set_xticks(tr.index)
        path = self.config.figure_dir / f"{name}.png"
        plt.tight_layout(); plt.savefig(path, dpi=200); plt.close()
        return path
