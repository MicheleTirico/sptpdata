from __future__ import annotations
import pandas as pd


def check_panel(df: pd.DataFrame, years, logger=None):
    """Return list of problems: duplicate (ID, year), absent years, fully empty columns."""
    problems = []
    dup = df.duplicated(["ID", "year"]).sum()
    if dup:
        problems.append(f"{dup} duplicated (ID, year) rows")
    absent = sorted(set(years) - set(df["year"].unique()))
    if absent:
        problems.append(f"years absent: {absent}")
    empty = [c for c in df.columns if c != "geometry" and df[c].isna().all()]
    if empty:
        problems.append(f"fully empty columns: {empty}")
    for p in problems:
        if logger:
            logger.warning(None, "check_panel", p)
    return problems
