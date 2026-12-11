from __future__ import annotations
from collections import Counter
import geopandas as gpd
import numpy as np
import pandas as pd
from src.get_files.base import SourceReader

COLS = ("TYPEQU", "DEPCOM", "DEP", "DCIRIS", "LAMBERT_X", "LAMBERT_Y", "LONGITUDE", "LATITUDE", "EPSG",
        "NOMRS", "LIBCOM", "AN")


def code_filter(codes):
    """(exact codes, prefixes) from a list of COD_MOD; 'D2*' means every code starting with D2."""
    codes = [str(c).strip().upper() for c in codes if str(c).strip()]
    return {c for c in codes if not c.endswith("*")}, tuple(c[:-1] for c in codes if c.endswith("*"))


def matches(series, exact, prefixes):
    s = series.astype(str).str.strip().str.upper()
    m = s.isin(exact)
    return m | s.str.startswith(prefixes) if prefixes else m


class GetBpe(SourceReader):
    """BPE (INSEE permanent facilities base): one row per facility, TYPEQU = facility type (= COD_MOD of the dictionary).

    Folder: bpe/ or bpe/<year>/ holds the facilities file (the file having a TYPEQU column) and, optionally, the
    dictionary (COD_VAR, LIB_VAR, COD_MOD, LIB_MOD), which is ignored. The file is national: only the rows whose
    TYPEQU is in `codes` are kept (read by chunks). Points are built from LAMBERT_X / LAMBERT_Y in the EPSG of the row
    (EPSG column, e.g. 2154 metropolitan France, 5490 Guadeloupe), else from LONGITUDE / LATITUDE (WGS84), then
    projected to config.crs. The year of the data is the column AN of the file (most frequent value).
    """

    kind = "bpe"
    CHUNK = 200_000

    def locate(self, year):
        """(path, year of the folder): the latest BPE if year is None, else the closest year; works without year folder."""
        sc = self.files.scan(self.kind)
        if not sc:
            return None, None
        if year is None:
            dated = [(y, p) for y, p in sc if y is not None]
            return (max(dated)[1], max(dated)[0]) if dated else (sc[0][1], None)
        return self.resolve(year)

    @staticmethod
    def siblings(path):
        ok = {".csv", ".xlsx", ".xls", ".parquet"}
        return [path] + sorted(p for p in path.parent.iterdir() if p.is_file() and p.suffix.lower() in ok and p != path)

    def _csv_params(self, path):
        for enc in ("utf-8", "latin-1"):
            for sep in (";", ","):
                try:
                    head = pd.read_csv(path, sep=sep, nrows=0, dtype=str, encoding=enc)
                except UnicodeDecodeError:
                    break
                if head.shape[1] > 1:
                    return sep, enc, [c.strip() for c in head.columns]
        return ";", "latin-1", []

    def pick_file(self, files):
        for f in files:
            if f.suffix.lower() == ".csv":
                if "TYPEQU" in self._csv_params(f)[2]:
                    return f
            else:
                try:
                    if "TYPEQU" in self.files.read(f, header_keys=("TYPEQU",)).columns:
                        return f
                except Exception:
                    continue
        return None

    def rows(self, path, exact, prefixes):
        """Rows of the wanted types; self.an_counts = frequency of the column AN over the WHOLE file."""
        self.an_counts = Counter()
        if path.suffix.lower() != ".csv":
            df = self.files.read(path, header_keys=("TYPEQU",))
            if "AN" in df.columns:
                self.an_counts.update(df["AN"].dropna().astype(str).str.strip())
            return df[matches(df["TYPEQU"], exact, prefixes)].copy()
        sep, enc, _ = self._csv_params(path)
        parts = []
        for ch in pd.read_csv(path, sep=sep, dtype=str, encoding=enc, usecols=lambda c: c.strip() in COLS,
                              chunksize=self.CHUNK, low_memory=False):
            ch.columns = [c.strip() for c in ch.columns]
            if "AN" in ch.columns:
                self.an_counts.update(ch["AN"].dropna().astype(str).str.strip())
            parts.append(ch[matches(ch["TYPEQU"], exact, prefixes)])
        return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=list(COLS))

    def data_year(self, fallback=None):
        """Year of the BPE = most frequent value of the column AN; `fallback` (year folder) if there is no valid AN."""
        years = Counter()
        for k, n in self.an_counts.items():
            try:
                years[int(float(k))] += n
            except ValueError:
                continue
        return years.most_common(1)[0][0] if years else fallback

    @staticmethod
    def _num(s):
        return pd.to_numeric(s.astype(str).str.replace(",", ".").str.strip(), errors="coerce")

    def points(self, df):
        """GeoDataFrame (TYPEQU, geometry) in config.crs; rows without coordinates are dropped."""
        df = df.reset_index(drop=True)
        nan = pd.Series(np.nan, index=df.index)
        x, y = self._num(df.get("LAMBERT_X", nan)), self._num(df.get("LAMBERT_Y", nan))
        epsg = self._num(df.get("EPSG", nan)).fillna(2154).astype(int)
        lon, lat = self._num(df.get("LONGITUDE", nan)), self._num(df.get("LATITUDE", nan))
        frames = []
        has_l = x.notna() & y.notna()
        for code in sorted(epsg[has_l].unique()):
            m = has_l & (epsg == code)
            g = gpd.GeoDataFrame({"TYPEQU": df.loc[m, "TYPEQU"].values}, geometry=gpd.points_from_xy(x[m], y[m]), crs=f"EPSG:{code}")
            frames.append(g.to_crs(self.config.crs))
        m = ~has_l & lon.notna() & lat.notna()
        if m.any():
            g = gpd.GeoDataFrame({"TYPEQU": df.loc[m, "TYPEQU"].values}, geometry=gpd.points_from_xy(lon[m], lat[m]), crs="EPSG:4326")
            frames.append(g.to_crs(self.config.crs))
        dropped = int(len(df) - sum(len(f) for f in frames))
        if dropped:
            self.logger.warning(self, "points", f"{dropped} facilities without coordinates dropped")
        if not frames:
            return gpd.GeoDataFrame({"TYPEQU": []}, geometry=[], crs=self.config.crs)
        return gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), geometry="geometry", crs=self.config.crs)

    def read(self, year=None, codes=None):
        """(GeoDataFrame of the facilities of the given types, year of the data = column AN)."""
        path, sy = self.locate(year)
        if path is None:
            self.logger.missing_resource(f"bpe {year or ''}", "skipped")
            return None, None
        f = self.pick_file(self.siblings(path))
        if f is None:
            self.logger.error(self, "read", f"bpe ({path.parent}): no data file with a TYPEQU column", ValueError)
        exact, prefixes = code_filter(codes or [])
        gdf = self.points(self.rows(f, exact, prefixes))
        dy = self.data_year(sy)
        self.logger.log(self, "read", f"bpe {f.name} (year {dy}): {len(gdf)} facilities of types {sorted(exact) + [p + '*' for p in prefixes]}")
        return gdf, dy
