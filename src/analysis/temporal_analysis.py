from __future__ import annotations
from src.analysis.analysis import Analysis



class TemporalAnalysis(Analysis):
    def change(self, var, y0, y1, relative=False):
        a = self.year(y0).set_index("ID")[var]
        b = self.year(y1).set_index("ID")[var]
        d = (b - a) / a.where(a != 0) if relative else b - a
        return d.rename(f"d_{var}_{y0}_{y1}").reset_index()
