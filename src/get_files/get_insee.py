from __future__ import annotations
import re
import pandas as pd
from src.get_files.base import SourceReader

KINDS = ["population", "couples", "activite", "logement"]
DROP = ["COM", "TYP_IRIS", "MODIF_IRIS", "LAB_IRIS", "DEP", "REG", "UU2010", "GRD_QUART"]


class GetInsee(SourceReader):
    """INSEE base-ic: one folder per theme, one sub-folder per year.
    The year prefix of the columns is removed (P17_POP -> P_POP, C22_MEN -> C_MEN)."""

    @staticmethod
    def strip_year_prefix(col):
        return re.sub(r"^([PCD])\d{2}_", r"\1_", col)

    def harmonize(self, df):
        df = df.rename(columns={c: self.strip_year_prefix(str(c).strip()) for c in df.columns})
        df = df.rename(columns={"IRIS": "ID"})
        df["ID"] = df["ID"].astype(str).str.strip()
        for c in df.columns.difference(["ID"] + DROP):
            df[c] = pd.to_numeric(df[c].astype(str).str.replace(",", ".").str.strip(), errors="coerce")
        return df.drop(columns=[c for c in DROP if c in df.columns])

    def read(self, year=None):
        used, frames = {}, []
        for kind in KINDS:
            p, sk = self.resolve(year, kind)
            if p is None:
                self.logger.missing_resource(f"insee {kind} {year}", "theme skipped")
                continue
            used[kind] = sk
            frames.append(self.harmonize(self.files.read(p)))
        if not frames:
            return None, None
        df = frames[0]
        for f in frames[1:]:
            new = [c for c in f.columns if c not in df.columns]
            df = df.merge(f[["ID"] + new], on="ID", how="outer")
        return df, used
