from __future__ import annotations
from src.get_files.base import SourceReader


class _Bd(SourceReader):
    def harmonize(self, df):
        return df.to_crs(self.config.crs)


class GetStreets(_Bd):
    kind = "streets"


class GetBuildings(_Bd):
    kind = "buildings"


class GetAddresses(_Bd):
    kind = "adresses"
