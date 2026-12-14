from __future__ import annotations
import pandas as pd


def clean_id(values):
    """IRIS / commune codes as plain Python strings: no spaces, no trailing '.0', never a pandas string extension type.
    Every ID used as a join key goes through this function, so tables read from csv, xls, xlsx, parquet or gpkg
    always match each other."""
    s = pd.Series(values).astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    return s.astype(object).reset_index(drop=True)
