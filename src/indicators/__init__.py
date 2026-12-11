from __future__ import annotations
from src.indicators.insee_indicators import IndicatorsInsee
from src.indicators.bdtopo_indicators import IndicatorsBdtopo
from src.indicators.ocs_indicators import IndicatorsOcs
from src.indicators.revenus_indicators import IndicatorsRevenus
from src.indicators.bpe_indicators import IndicatorsBpe, bpe_definitions

GROUPS = {c.NAME: c for c in (IndicatorsInsee, IndicatorsBdtopo, IndicatorsOcs, IndicatorsRevenus, IndicatorsBpe)}
INDEX = {s.name: g for g, c in GROUPS.items() for s in c.SPECS}      # static indicators; the bpe ones come from config.txt
RESERVED = ("ID", "year", "geometry")


def resolve_indicators(requested, config=None):
    """(ordered names, {group: names}). `config` lets the indicators defined by list_COD_MOD_<name> be recognised."""
    index = dict(INDEX)
    if config is not None:
        bpe = bpe_definitions(config)
        clash = [n for n in bpe if n in index]
        if clash:
            raise ValueError(f"list_COD_MOD_<name>: {clash} already exist as indicators, choose another name")
        index.update({n: "bpe" for n in bpe})
    names = [n for n in dict.fromkeys(requested) if n not in RESERVED]
    unknown = [n for n in names if n not in index]
    if unknown:
        raise KeyError(f"Unknown indicators in list_indicators: {unknown}. Available: {sorted(index)}")
    by_group = {g: [n for n in names if index[n] == g] for g in GROUPS}
    return names, {g: v for g, v in by_group.items() if v}
