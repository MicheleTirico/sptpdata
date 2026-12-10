from __future__ import annotations
import pandas as pd
from src.tools.files import FileManager


class Dataset:
    """Run state: config, files, in-memory registry of intermediate frames, audit."""

    def __init__(self, config):
        self.config = config
        self.logger = config.logger
        self.files = FileManager(config)
        self.frames: dict = {}
        self.audit_rows: list[dict] = []

    @property
    def overwrite(self):
        return self.config.get_bool("overwrite_intermediate", False)

    def can_skip(self, key, stage="intermediate"):
        """True if the file already exists and overwrite_intermediate is false."""
        return (not self.overwrite) and self.files.exists_stage(key, stage)

    def register(self, key, df, stage="intermediate", write=True, **kw):
        self.frames[key] = df
        if write:
            self.files.write(key, df, stage=stage, **kw)
        return df

    def get_or_load(self, key, stage="intermediate"):
        if key not in self.frames:
            self.frames[key] = self.files.read_stage(key, stage)
        return self.frames[key]

    def note(self, group, computed_year, status, detail=""):
        self.audit_rows.append(dict(group=group, computed_year=computed_year, status=status, detail=detail))

    def audit(self):
        df = pd.DataFrame(self.audit_rows)
        if len(df):
            self.files.write("audit", df, stage="final", parquet=False)
        return df
