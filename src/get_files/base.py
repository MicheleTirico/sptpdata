from __future__ import annotations
from src.tools.files import FileManager


class SourceReader:
    """Base reader. Subclasses set `kind` (= folder name in the input folder) and may override harmonize().

    read(year) uses <kind>/<year>/ if it exists, otherwise the closest year folder found
    (earlier first). The year of the folder actually used is returned as source_year.
    """

    kind = ""

    def __init__(self, config, files: FileManager | None = None):
        self.config = config
        self.files = files or FileManager(config)
        self.logger = config.logger

    def resolve(self, year=None, kind=None):
        return self.files.find_nearest(kind or self.kind, year)

    def load(self, path):
        return self.files.read(path)

    def harmonize(self, df):
        return df

    def read(self, year=None):
        """Return (data, source_year) or (None, None) when nothing is found."""
        p, sy = self.resolve(year)
        if p is None:
            self.logger.missing_resource(f"{self.kind} {year or ''}", "skipped")
            return None, None
        if year is not None and sy is not None and sy != year:
            self.logger.log(self, "read", f"{self.kind}: year {year} <- folder {sy}")
        return self.harmonize(self.load(p)), sy
