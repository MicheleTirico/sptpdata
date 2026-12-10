from __future__ import annotations
from src.indicators.insee_indicators import IndicatorsInsee
from src.indicators.bdtopo_indicators import IndicatorsBdtopo
from src.indicators.ocs_indicators import IndicatorsOcs
from src.indicators.revenus_indicators import IndicatorsRevenus

# group name = family of input files; order = order of computation
GROUPS = {c.NAME: c for c in (IndicatorsInsee, IndicatorsBdtopo, IndicatorsOcs, IndicatorsRevenus)}
INDEX = {s.name: g for g, c in GROUPS.items() for s in c.SPECS}
RESERVED = ("ID", "year", "geometry")


def resolve_indicators(requested):
    """list_indicators -> (indicator names in the requested order, {group: [names]}).
    ID / year / geometry are ignored (always in the output). An unknown name raises KeyError."""
    names = [n for n in dict.fromkeys(requested) if n not in RESERVED]
    unknown = [n for n in names if n not in INDEX]
    if unknown:
        raise KeyError(f"Unknown indicators in list_indicators: {unknown}. Available: {sorted(INDEX)}")
    by_group = {g: [n for n in names if INDEX[n] == g] for g in GROUPS}
    return names, {g: v for g, v in by_group.items() if v}
