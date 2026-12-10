from __future__ import annotations
import re
import pandas as pd
from src.get_files.base import SourceReader


class GetStudyArea(SourceReader):
    """Study area as a polygon file OR as a commune table (e.g. INSEE AAV xlsx/csv).

    `study_area_id` may hold several ids (study_area_id=014 012 015 or 014,012,015): the areas are merged
    into ONE study area.
    Polygon file -> GeoDataFrame filtered on study_area_column in ids.
    Table        -> DataFrame with INSEE_COM (communes of the areas, duplicates removed).
    """

    kind = "study_area"
    COMMUNE_COLUMNS = ("CODGEO", "INSEE_COM", "DEPCOM", "COM", "CODE_COMMUNE")

    def load(self, path):
        user = self.config.get("study_area_commune_column")
        communes = (user,) if user else self.COMMUNE_COLUMNS
        return self.files.read(path, header_groups=[(self.config.study_area_column,), communes])

    @staticmethod
    def _col(df, name):
        return next((c for c in df.columns if str(c).strip().upper() == name.upper()), None)

    def ids(self):
        return [v for v in re.split(r"[;,\s]+", str(self.config.study_area_id).strip()) if v]

    def harmonize(self, df):
        col = self._col(df, self.config.study_area_column)
        if col is None:
            self.logger.error(self, "harmonize", f"column {self.config.study_area_column} not found in {list(df.columns)[:15]}", KeyError)
        ids = self.ids()
        s = df[col].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
        mask = pd.Series(False, index=df.index)
        for val in ids:
            t = s.str.zfill(len(val)) if val.isdigit() else s
            hit = t == val
            if not hit.any():
                self.logger.warning(self, "harmonize", f"{col}={val}: no row found")
            mask |= hit
        df = df[mask].copy()
        if df.empty:
            self.logger.error(self, "harmonize", f"No study area with {col} in {ids}", ValueError)
        self.logger.log(self, "harmonize", f"study areas {ids}: {len(df)} rows")
        if hasattr(df, "geometry"):
            return df.to_crs(self.config.crs)
        user = self.config.get("study_area_commune_column")
        ccol = self._col(df, user) if user else next((self._col(df, c) for c in self.COMMUNE_COLUMNS if self._col(df, c)), None)
        if ccol is None:
            self.logger.error(self, "harmonize", f"no commune column among {self.COMMUNE_COLUMNS} (set study_area_commune_column)", KeyError)
        return pd.DataFrame({"INSEE_COM": df[ccol].astype(str).str.strip().str.zfill(5)}).drop_duplicates().reset_index(drop=True)


class GetIris(SourceReader):
    kind = "iris"

    def harmonize(self, df):
        code = self.config.get("iris_code_column", "CODE_IRIS")
        if code not in df.columns:
            self.logger.error(self, "harmonize", f"column {code} not in IRIS file: {list(df.columns)}", KeyError)
        if "ID" in df.columns and code != "ID":
            df = df.rename(columns={"ID": "ID_SOURCE"})
        df = df.rename(columns={code: "ID"})
        df["ID"] = df["ID"].astype(str).str.strip()
        return df.to_crs(self.config.crs)
