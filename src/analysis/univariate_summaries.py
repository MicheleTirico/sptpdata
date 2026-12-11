from __future__ import annotations
from src.analysis.analysis import Analysis



class UnivariateSummaries(Analysis):
    def by_year(self, cols=None):
        cols = cols or self.variables()
        out = self.panel.groupby("year")[cols].agg(["count", "mean", "std", "min", "median", "max"])
        out = out.stack(level=0, future_stack=True).reset_index().rename(columns={"level_1": "COD_VAR"})
        self.files.write("univariate_by_year", out, stage="final", parquet=False)
        return out

    def missing_report(self):
        out = self.panel.groupby("year")[self.variables()].apply(lambda g: g.isna().mean()).T
        self.files.write("missing_share_by_year", out.reset_index(), stage="final", parquet=False)
        return out
