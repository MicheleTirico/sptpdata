from __future__ import annotations
import re
import pandas as pd
from src.get_files.base import SourceReader

IRIS_ID_COLUMNS = ("IRIS", "CODE_IRIS", "COM_IRIS", "IRIS_ID")
COM_ID_COLUMNS = ("CODGEO", "COM", "DEPCOM", "INSEE_COM", "CODE_COMMUNE")
# median column: 2012-2021 IRIS DEC_MED<yy> | 2007 RFUCQ2<yy> | communes Q2<yy> (2007: RFUCQ2<yy>)
MED_RE = re.compile(r"^(?:(?:DISP_|DEC_)?MED\d{0,2}|RFUCQ2\d{2}|Q2\d{2})$", re.IGNORECASE)


class GetRevenus(SourceReader):
    """Income files of a year folder: an IRIS file AND (optionally) a commune file.

    revenus/<year>/ holds both files, names are free. They are told apart by `revenus_iris_pattern` (default IRI)
    and `revenus_com_pattern` (default COM), searched in the file name (several patterns: A|B).
    Files starting with / containing `meta` are ignored.
    Result: DataFrame(level, code, med) with level = iris | com. Masked values (s), empty cells and values <= 0
    are NaN. The commune values are used by IndicatorsRevenus when the IRIS value is empty or the IRIS is absent
    (communes not divided into IRIS, code <commune>0000, are not in the IRIS files).
    """

    kind = "revenus"
    SHEETS = ["IRIS_DEC", "D_UC", "ENSEMBLE"]

    def _patterns(self, key, default):
        return [p.strip().upper() for p in str(self.config.get(key, default)).split("|") if p.strip()]

    def split_files(self, files):
        """(IRIS file or None, commune file or None) among the data files of a year folder."""
        iris_p = self._patterns("revenus_iris_pattern", "IRI")
        com_p = self._patterns("revenus_com_pattern", "COM")
        iris_f = com_f = None
        for f in files:
            name = f.name.upper()
            is_iris = any(p in name for p in iris_p)
            is_com = any(p in name for p in com_p) and not is_iris
            if is_iris and iris_f is None:
                iris_f = f
            elif is_com and com_f is None:
                com_f = f
        if iris_f is None and com_f is None and files:
            iris_f = files[0]
        return iris_f, com_f

    def table(self, path, level):
        keys = IRIS_ID_COLUMNS if level == "iris" else COM_ID_COLUMNS
        df = self.files.read(path, header_groups=[keys], sheet_hint=self.SHEETS)
        df.columns = [str(c).strip() for c in df.columns]
        idc = next((c for c in df.columns if c.upper() in keys), None)
        med = next((c for c in df.columns if MED_RE.match(c)), None)
        if idc is None or med is None:
            self.logger.warning(self, "table", f"{path.name}: id / median column not found in {list(df.columns)[:15]}")
            return None
        code = df[idc].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
        if level == "com":
            code = code.str.zfill(5)
        val = pd.to_numeric(df[med].astype(str).str.replace(",", ".").str.strip(), errors="coerce")
        val = val.where(val > 0)                      # a median income <= 0 is not a value
        out = pd.DataFrame({"level": level, "code": code, "med": val}).drop_duplicates("code")
        self.logger.log(self, "table", f"{path.name} [{level}]: {len(out)} rows, {int(out['med'].notna().sum())} with a median ({med})")
        return out

    def read(self, year=None):
        path, sy = self.files.find_nearest(self.kind, year)
        if path is None:
            self.logger.missing_resource(f"revenus {year or ''}", "skipped")
            return None, None
        if year is not None and sy is not None and sy != year:
            self.logger.log(self, "read", f"revenus: year {year} <- folder {sy}")
        iris_f, com_f = self.split_files(self.files.find_all(self.kind, sy))
        parts = []
        if iris_f is not None:
            parts.append(self.table(iris_f, "iris"))
        if com_f is not None:
            parts.append(self.table(com_f, "com"))
        else:
            self.logger.warning(self, "read", f"revenus/{sy}: no commune file (name with COM): no commune fallback")
        parts = [p for p in parts if p is not None]
        if not parts:
            return None, None
        return pd.concat(parts, ignore_index=True), sy
