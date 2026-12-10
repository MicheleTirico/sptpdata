from __future__ import annotations
import re
import zipfile
from pathlib import Path
import pandas as pd
import geopandas as gpd

DATA_EXT = (".gpkg", ".shp", ".parquet", ".geojson", ".csv", ".xlsx", ".xls")   # priority order
YEAR_RE = re.compile(r"^(19|20)\d{2}$")
IRIS_KEYS = ("IRIS", "CODE_IRIS", "COM_IRIS")
MULTI_FILE_KINDS = ("revenus",)      # kinds whose year folder holds several data files (IRIS + commune)


def nearest_year(target, available):
    """Closest available year to target, earlier years first (<= target), else the closest later one."""
    if not available:
        return None
    return sorted(available, key=lambda y: (y > target, abs(y - target)))[0]


class FileManager:
    """Find (by folder, not by file name), read and write files.

    Input layout:  <input_dir>/<kind>/<year>/<any file>   (or <input_dir>/<kind>/<any file> if no year folders)
    Years are DISCOVERED from the folder names. Files whose name contains `meta` are never used.
    """

    def __init__(self, config):
        self.config = config
        self.logger = config.logger

    # ---- discovery -----------------------------------------------------
    def kind_dir(self, kind):
        return self.config.input_dir / kind

    def year_folders(self, kind):
        d = self.kind_dir(kind)
        if not d.exists():
            return []
        return sorted(int(p.name) for p in d.iterdir() if p.is_dir() and YEAR_RE.match(p.name))

    def _extract_archives(self, folder, kind, year):
        cache = self.config.intermediate_dir / "_extracted" / kind / str(year or "all")
        for arc in sorted(list(folder.rglob("*.zip")) + list(folder.rglob("*.7z"))):
            target = cache / arc.stem
            if target.exists():
                continue
            try:
                if arc.suffix.lower() == ".zip":
                    with zipfile.ZipFile(arc) as zf:
                        zf.extractall(target)
                else:
                    import py7zr
                    with py7zr.SevenZipFile(arc) as zf:
                        zf.extractall(path=target)
                self.logger.log(self, "_extract_archives", f"extracted {arc.name}")
            except Exception as exc:
                self.logger.warning(self, "_extract_archives", f"{arc.name}: {exc}")
        return cache

    @staticmethod
    def _data_files(folder):
        if not folder.exists():
            return []
        return [p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in DATA_EXT]

    def find_all(self, kind, year=None):
        """All data files of a kind (and year folder), best format first. `meta*` files are ignored.
        Optional config key `file_<kind>` is a substring filter (not used for MULTI_FILE_KINDS)."""
        folder = self.kind_dir(kind) / str(year) if year is not None else self.kind_dir(kind)
        if not folder.exists():
            return []
        files = self._data_files(folder)
        if year is None:
            files = [p for p in files if not any(YEAR_RE.match(part) for part in p.relative_to(folder).parts[:-1])]
        if not files:
            files = self._data_files(self._extract_archives(folder, kind, year))
        files = [p for p in files if not p.name.lower().startswith("meta") and "meta_" not in p.name.lower()]
        flt = self.config.get(f"file_{kind}") if kind not in MULTI_FILE_KINDS else None
        if flt:
            files = [p for p in files if flt.lower() in p.name.lower()]
        files.sort(key=lambda p: (DATA_EXT.index(p.suffix.lower()), p.name))
        return files

    def find(self, kind, year=None):
        """One data file of a kind (and year folder); several files -> the first, with a warning."""
        files = self.find_all(kind, year)
        if not files:
            return None
        if kind not in MULTI_FILE_KINDS and len({p.stem for p in files}) > 1:
            self.logger.warning(self, "find", f"{kind} {year or ''}: {len({p.stem for p in files})} candidate files, "
                                              f"using {files[0].name}. Set file_{kind}=<substring> to choose.")
        return files[0]

    def scan(self, kind):
        """[(year, path)] for every year folder of the kind holding a data file; [(None, path)] if no year folders."""
        years = self.year_folders(kind)
        if not years:
            p = self.find(kind, None)
            return [(None, p)] if p is not None else []
        return [(y, p) for y in years if (p := self.find(kind, y)) is not None]

    def available_years(self, kind):
        return [y for y, _ in self.scan(kind) if y is not None]

    def find_nearest(self, kind, target=None):
        """(path, source_year) from the year folder closest to target; year-less kinds -> (path, None)."""
        sc = self.scan(kind)
        if not sc:
            return None, None
        if sc[0][0] is None or target is None:
            return sc[0][1], sc[0][0]
        sy = nearest_year(target, [y for y, _ in sc])
        return dict(sc)[sy], sy

    # ---- reading -------------------------------------------------------
    @staticmethod
    def _header_row(raw, groups, min_cells):
        """Index of the header row: it holds a cell of EVERY group and at least `min_cells` filled cells
        (title cells such as 'Iris' alone in a row are not headers). Several consecutive matching rows
        (label row then code row): the LAST one."""
        def match(i):
            cells = {str(v).strip().upper() for v in raw.iloc[i] if pd.notna(v) and str(v).strip()}
            return len(cells) >= min_cells and all(g & cells for g in groups)

        for i in range(min(25, len(raw))):
            if match(i):
                while i + 1 < len(raw) and match(i + 1):
                    i += 1
                return i
        return None

    def read_excel(self, path, header_keys=IRIS_KEYS, header_groups=None, min_cells=3, sheet_hint=None):
        """Read the first sheet having a header row with a cell from every group (default: header_keys).
        `sheet_hint`: sheet names tried first (avoids parsing the 30 sheets of the INSEE commune files).
        Engines: calamine (fast, pip install python-calamine) then the pandas default."""
        path, last, xl = Path(path), None, None
        for engine in ("calamine", None):
            try:
                xl = pd.ExcelFile(path, engine=engine)
                break
            except Exception as exc:
                last = exc
        if xl is None:
            raise RuntimeError(f"Cannot read {path.name}: {last}. Run: pip install python-calamine xlrd openpyxl "
                               f"(or re-save the file as .xlsx).")
        groups = [{k.upper() for k in g} for g in (header_groups or [header_keys])]
        names = list(xl.sheet_names)
        if sheet_hint:
            names = [s for s in sheet_hint if s in names] + [s for s in names if s not in sheet_hint]
        for name in names:
            head = xl.parse(name, header=None, nrows=30, dtype=str)
            i = self._header_row(head, groups, min_cells)
            if i is None:
                continue
            raw = xl.parse(name, header=None, dtype=str)
            df = raw.iloc[i + 1:].copy()
            df.columns = [str(c).strip() for c in raw.iloc[i]]
            return df.reset_index(drop=True)
        raise ValueError(f"{path.name}: no sheet with a header row containing {[sorted(g) for g in groups]}")

    def read(self, path, sep=";", header_keys=None, header_groups=None, sheet_hint=None, **kw):
        path = Path(path)
        s = path.suffix.lower()
        if s in (".shp", ".gpkg", ".geojson"):
            return gpd.read_file(path, **kw)
        if s == ".parquet":
            try:
                return gpd.read_parquet(path)
            except Exception:
                return pd.read_parquet(path)
        if s in (".xls", ".xlsx"):
            return self.read_excel(path, header_keys or IRIS_KEYS, header_groups, sheet_hint=sheet_hint)
        df = pd.read_csv(path, sep=sep, low_memory=False, dtype=str, **kw)
        if df.shape[1] == 1:
            df = pd.read_csv(path, sep=",", low_memory=False, dtype=str, **kw)
        return df

    # ---- writing -------------------------------------------------------
    def _dir(self, stage):
        return self.config.intermediate_dir if stage == "intermediate" else self.config.final_dir

    def write(self, name, df, stage="intermediate", csv=True, parquet=True, gpkg=False):
        d = self._dir(stage)
        d.mkdir(parents=True, exist_ok=True)
        is_geo = isinstance(df, gpd.GeoDataFrame)
        if csv:
            (df.drop(columns="geometry") if is_geo else df).to_csv(d / f"{name}.csv", index=False, sep=";")
        if parquet:
            try:
                df.to_parquet(d / f"{name}.parquet")
            except ImportError:
                if not getattr(self, "_warned_pq", False):
                    self.logger.warning(self, "write", "pyarrow not installed: parquet files skipped (CSV only)")
                    self._warned_pq = True
            except Exception as exc:
                self.logger.warning(self, "write", f"parquet skipped for {name}: {str(exc)[:120]}")
        if gpkg and is_geo:
            df.to_file(d / f"{name}.gpkg", driver="GPKG")
        self.logger.log(self, "write", f"[{stage}] {name}: {len(df)} rows, {df.shape[1]} cols")
        return d / name

    def exists_stage(self, name, stage="intermediate"):
        d = self._dir(stage)
        return any((d / f"{name}{e}").exists() for e in (".parquet", ".gpkg", ".csv"))

    def delete_stage(self, name, stage="intermediate"):
        d = self._dir(stage)
        for e in (".parquet", ".gpkg", ".csv"):
            (d / f"{name}{e}").unlink(missing_ok=True)

    def read_stage(self, name, stage="intermediate"):
        d = self._dir(stage)
        pq, gp, cs = d / f"{name}.parquet", d / f"{name}.gpkg", d / f"{name}.csv"
        if pq.exists():
            return self.read(pq)
        if gp.exists():
            return self.read(gp)
        if cs.exists():
            return pd.read_csv(cs, sep=";", dtype={"ID": str, "INSEE_COM": str})
        raise FileNotFoundError(f"{name} not found in {stage}")
