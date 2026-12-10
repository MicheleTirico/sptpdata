from __future__ import annotations
import pandas as pd
from src.tools.files import FileManager, MULTI_FILE_KINDS

DEFAULT_MANIFEST = pd.DataFrame([
    ("iris", "spatial", "yes"), ("study_area", "spatial", "yes"),
    ("population", "insee", "no"), ("couples", "insee", "no"),
    ("activite", "insee", "no"), ("logement", "insee", "no"),
    ("streets", "bdtopo", "no"), ("buildings", "bdtopo", "no"), ("adresses", "bdtopo", "no"),
    ("ocs", "ocs", "no"), ("revenus", "revenus", "no"),
], columns=["kind", "category", "mandatory"])


class ResourceChecker:
    """Inventory of what is FOUND in the input folder (year folders discovered, not read from the txt).

    Writes final/resource_status.csv: one row per (kind, role, year folder) with status
    present (data file found) | empty (year folder without data file) | missing (kind or file absent),
    and `needed_by` = the requested indicators that use the kind.
    `revenus` has TWO rows per year: role `iris` (IRIS file) and role `commune` (commune file, used when the
    IRIS value is empty). Files whose name starts with / contains `meta` are never listed nor read.
    Raises only when iris or study_area is missing.
    """

    def __init__(self, config, files: FileManager | None = None, needed_by: dict | None = None):
        self.config = config
        self.files = files or FileManager(config)
        self.logger = config.logger
        self.manifest = DEFAULT_MANIFEST
        self.needed_by = needed_by or {}

    def init_structure(self):
        for k in self.manifest.kind:
            (self.config.input_dir / k).mkdir(parents=True, exist_ok=True)
        self.manifest.to_csv(self.config.input_dir / "manifest.csv", index=False)
        self.logger.log(self, "init_structure", f"kind folders created in {self.config.input_dir}")

    def _roles(self, kind, year):
        """{role: path or None} of a multi-file kind (revenus: iris + commune)."""
        from src.get_files.get_revenus import GetRevenus
        iris_f, com_f = GetRevenus(self.config, self.files).split_files(self.files.find_all(kind, year))
        return {"iris": iris_f, "commune": com_f}

    def check(self, write=True):
        rows = []
        for _, r in self.manifest.iterrows():
            scanned = dict(self.files.scan(r.kind))
            folders = self.files.year_folders(r.kind)
            nb = " ".join(self.needed_by.get(r.kind, []))
            base = dict(kind=r.kind, category=r.category, mandatory=r.mandatory, needed_by=nb)
            if not scanned and not folders:
                rows.append({**base, "role": "", "folder_year": None, "status": "missing", "path": ""})
                continue
            for y in (folders or [None]):
                if r.kind in MULTI_FILE_KINDS:
                    for role, p in self._roles(r.kind, y).items():
                        rows.append({**base, "role": role, "folder_year": y,
                                     "status": "present" if p is not None else "missing", "path": str(p) if p else ""})
                else:
                    p = scanned.get(y)
                    rows.append({**base, "role": "", "folder_year": y,
                                 "status": "present" if p is not None else "empty", "path": str(p) if p else ""})
        out = pd.DataFrame(rows)
        if write:
            self.files.write("resource_status", out, stage="final", parquet=False)
        for k in self.manifest.kind:
            ok = (out[out.kind == k].status == "present").any()
            if not ok and (self.needed_by.get(k) or k in ("iris", "study_area")):
                self.logger.missing_resource(k, f"indicators {self.needed_by.get(k, [])} will be NaN" if k not in ("iris", "study_area") else "run stops")
        for _, r in out[(out.kind.isin(MULTI_FILE_KINDS)) & (out.status == "missing") & (out.folder_year.notna())].iterrows():
            self.logger.missing_resource(f"{r.kind}/{int(r.folder_year)} {r.role} file",
                                         "no commune fallback for empty IRIS values" if r.role == "commune" else "IRIS values are NaN")
        bad = [k for k in ("iris", "study_area") if not (out[out.kind == k].status == "present").any()]
        if bad:
            self.logger.error(self, "check", f"Mandatory resources missing: {bad}", FileNotFoundError)
        return out
