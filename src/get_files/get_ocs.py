from __future__ import annotations
from src.get_files.base import SourceReader


class GetOcs(SourceReader):
    kind = "ocs"

    def harmonize(self, df):
        return df.to_crs(self.config.crs)
