from __future__ import annotations
import pandas as pd


def describe(df, cols):
    """Descriptive statistics per year and indicator (stdev with ddof=1)."""
    rows = []
    for y, g in df.groupby("year"):
        for c in cols:
            if c in g:
                x = pd.to_numeric(g[c], errors="coerce")
                rows.append({"year": y, "COD_VAR": c, "n": x.count(), "mean": x.mean(), "stdev": x.std(ddof=1),
                             "min": x.min(), "median": x.median(), "max": x.max()})
    return pd.DataFrame(rows)
