from __future__ import annotations
import re
from pathlib import Path
import pandas as pd
from src.get_files.base import SourceReader

IRIS_ID_COLUMNS = ("IRIS", "CODE_IRIS", "COM_IRIS", "IRIS_ID")
COM_ID_COLUMNS = ("CODGEO", "COM", "DEPCOM", "INSEE_COM", "CODE_COMMUNE")
# median column: 2012-2021 IRIS DEC_MED<yy> | 2007 RFUCQ2<yy> | communes Q2<yy> (2007: RFUCQ2<yy>)
MED_RE = re.compile(r"^(?:(?:DISP_|DEC_)?MED\d{0,2}|RFUCQ2\d{2}|Q2\d{2})$", re.IGNORECASE)
EXCEL_MAGIC = (b"\xd0\xcf\x11\xe0", b"PK\x03\x04")      # old .xls (OLE2) | .xlsx (zip)


class GetRevenus(SourceReader):
    """Income files of a year folder: an IRIS file AND (optionally) a commune file.

    revenus/<year>/ holds both files, names are free. They are told apart by `revenus_iris_pattern` (default IRI)
    and `revenus_com_pattern` (default COM), searched in the file name (several patterns: A|B).
    Files starting with / containing `meta` are ignored.
    Result: DataFrame(level, code, med) with level = iris | com. Masked values (s), empty cells and values <= 0
    are NaN. The commune values are used by IndicatorsRevenus when the IRIS value is empty or the IRIS is absent
    (communes not divided into IRIS, code <commune>0000, are not in the IRIS files).

    Robustness:
      - a file with an .xls / .xlsx extension that is really a text file (INSEE csv renamed) is read as text
        (separator ; , or tab, decimal comma);
      - the level is checked on the codes: a file declared IRIS whose codes have 5 characters is a COMMUNE file,
        and is used as such (with a warning); a file declared commune with 9-character codes is an IRIS file.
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

    @staticmethod
    def is_text_file(path):
        """True if an .xls/.xlsx file is not an Excel file (e.g. a csv renamed .xls)."""
        if Path(path).suffix.lower() not in (".xls", ".xlsx"):
            return False
        with open(path, "rb") as fh:
            return not fh.read(4).startswith(EXCEL_MAGIC)

    @staticmethod
    def read_text_table(path):
        for enc in ("utf-8-sig", "latin-1"):
            try:
                with open(path, encoding=enc) as fh:
                    head = fh.readline()
                sep = max((";", ",", "\t"), key=head.count)
                return pd.read_csv(path, sep=sep, dtype=str, encoding=enc, low_memory=False)
            except UnicodeDecodeError:
                continue
        raise ValueError(f"{Path(path).name}: cannot decode the file")

    def read_table(self, path, keys):
        if self.is_text_file(path):
            self.logger.warning(self, "read_table", f"{Path(path).name}: extension {Path(path).suffix} but the file is text: "
                                                    f"read as csv")
            return self.read_text_table(path)
        return self.files.read(path, header_groups=[keys], sheet_hint=self.SHEETS)

    def table(self, path, level):
        keys = IRIS_ID_COLUMNS if level == "iris" else COM_ID_COLUMNS
        df = self.read_table(path, keys)
        df.columns = [str(c).strip() for c in df.columns]
        idc = next((c for c in df.columns if c.upper() in keys), None)
        if idc is None:                                   # the other kind of id column?
            other = COM_ID_COLUMNS if level == "iris" else IRIS_ID_COLUMNS
            idc = next((c for c in df.columns if c.upper() in other), None)
        med = next((c for c in df.columns if MED_RE.match(c)), None)
        if idc is None or med is None:
            self.logger.warning(self, "table", f"{path.name}: id / median column not found in {list(df.columns)[:15]}")
            return None
        code = df[idc].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
        n_char = code[code.str.len() > 0].str.len().median()
        real = level
        if level == "iris" and n_char <= 5:
            real = "com"
        elif level == "com" and n_char >= 8:
            real = "iris"
        if real != level:
            self.logger.warning(self, "table", f"{path.name}: declared {level} but the codes have {int(n_char)} characters "
                                               f"-> used as a {real} file")
        if real == "com":
            code = code.str.zfill(5)
        val = pd.to_numeric(df[med].astype(str).str.replace(",", ".").str.strip(), errors="coerce")
        val = val.where(val > 0)                      # a median income <= 0 is not a value
        out = pd.DataFrame({"level": real, "code": code, "med": val}).drop_duplicates("code")
        self.logger.log(self, "table", f"{path.name} [{real}]: {len(out)} rows, {int(out['med'].notna().sum())} with a median ({med})")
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
        out = pd.concat(parts, ignore_index=True)
        if not (out["level"] == "iris").any():
            self.logger.warning(self, "read", f"revenus/{sy}: NO IRIS file found (only communes): every IRIS of a commune "
                                              f"will get the same median. Put the IRIS file in revenus/{sy}/")
        return out, sy
