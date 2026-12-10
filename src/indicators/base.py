from __future__ import annotations
from dataclasses import dataclass
import numpy as np
import pandas as pd

INSEE_THEMES = ("population", "couples", "activite", "logement")


@dataclass(frozen=True)
class Spec:
    """One indicator: code, short label, long label, type, input kinds (folders) it needs."""
    name: str
    label: str
    long: str
    type: str
    needs: tuple


class MissingInput(Exception):
    """An input kind (folder) needed by an indicator is absent."""


class IndicatorGroup:
    """A group of indicators computed from the same family of input files.

    Subclasses define NAME and SPECS, and one method `ind_<name>(ctx)` per indicator returning a Series
    indexed by IRIS ID. Only the indicators asked for are computed. An indicator may add information columns
    (e.g. med_source) in ctx["extra"]; they are saved in the intermediate file but not in the final dataset.
    EXTRA = {indicator: [extra columns]} : an intermediate file computed WITHOUT these columns (older format)
    is recomputed automatically for that indicator.
    """

    NAME = ""
    SPECS: list[Spec] = []
    EXTRA: dict = {}

    def __init__(self, builder):
        self.b = builder
        self.config = builder.config
        self.logger = builder.logger

    @property
    def names(self):
        return [s.name for s in self.SPECS]

    def needs(self, names):
        """Input kinds needed by the given indicators."""
        return sorted({k for s in self.SPECS if s.name in names for k in s.needs})

    def metadata(self, names):
        rows = [(s.name, s.label, s.long, s.type, self.NAME) for s in self.SPECS if s.name in names]
        return pd.DataFrame(rows, columns=["COD_VAR", "LIB_VAR", "LIB_VAR_LONG", "TYPE_VAR", "NAME_INDICATOR"])

    def prepare(self, year, names):
        """Context of a computation year: layers (closest year folder) of the needed kinds."""
        kinds = [k for k in self.needs(names) if k not in INSEE_THEMES]
        layers, used = self.b.load_layers(year, kinds)
        return {"layers": layers, "used": used, "year": year}

    def layer(self, ctx, kind):
        if kind not in ctx["layers"]:
            raise MissingInput(kind)
        return ctx["layers"][kind]

    def compute(self, year, names):
        """DataFrame(ID, <names>, <extra columns>) and the source years used."""
        ctx = self.prepare(year, names)
        ids = self.b.iris["ID"].values
        out = pd.DataFrame({"ID": ids})
        for n in names:
            try:
                s = getattr(self, f"ind_{n}")(ctx)
                out[n] = pd.Series(s).reindex(ids).values
            except MissingInput as exc:
                self.logger.missing_resource(f"{exc} (indicator {n}, year {year})", "indicator is NaN")
                out[n] = np.nan
            if out[n].isna().all():
                self.logger.warning(self, "compute", f"{self.NAME}/{year}: {n} is entirely NaN")
        for k, s in ctx.get("extra", {}).items():
            out[k] = pd.Series(s).reindex(ids).values
        return out, ctx["used"]
