from __future__ import annotations
from src.tools.files import FileManager



class Analysis:
    """Base class: loads final/iris_indicators (or the normalised one with norm=True) and the metadata."""

    def __init__(self, config, norm=False):
        self.config = config
        self.logger = config.logger
        self.files = FileManager(config)
        sfx = "_norm" if norm else ""
        self.panel = self.files.read_stage(f"iris_indicators{sfx}", "final")
        self.meta = self.files.read_stage(f"indicator_metadata{sfx}", "final")

    def variables(self, group=None):
        m = self.meta if group is None else self.meta[self.meta.NAME_INDICATOR == group]
        return [c for c in m.COD_VAR if c in self.panel.columns]

    def year(self, y):
        return self.panel[self.panel.year == y]
