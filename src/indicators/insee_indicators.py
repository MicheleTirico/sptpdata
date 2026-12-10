from __future__ import annotations
import numpy as np
import pandas as pd
from src.indicators.base import IndicatorGroup, Spec


class IndicatorsInsee(IndicatorGroup):
    """INSEE base-ic indicators (counts). Year prefixes are already removed: P_POP, C_MEN, ..."""

    NAME = "insee"
    SPECS = [
        Spec("pop", "Population", "Number of inhabitants", "count", ("population",)),
        Spec("density_pop", "Density", "Inhabitants per hectare (pop / (area_km2 * 100))", "density", ("population",)),
        Spec("age_less_19", "Age <20", "Inhabitants aged less than 20 years", "count", ("population",)),
        Spec("age_20_64", "Age 20-64", "Inhabitants aged 20 to 64 years", "count", ("population",)),
        Spec("age_more_65", "Age 65+", "Inhabitants aged 65 years and more", "count", ("population",)),
        Spec("foreigner", "Foreigners", "Foreign inhabitants", "count", ("population",)),
        Spec("retired", "Retired", "Retired inhabitants aged 15+", "count", ("activite",)),
        Spec("household", "Households", "Number of households", "count", ("couples",)),
        Spec("household_with_children", "Households with children",
             "Households minus (one person + couple without children + households without family)", "count", ("couples",)),
        Spec("household_home_owner", "Home owners", "Main residences occupied by their owner", "count", ("logement",)),
        Spec("household_size", "Household size", "Population / number of households", "mean", ("population", "couples")),
        Spec("car_parking", "Parking", "Main residences with at least one parking space", "count", ("logement",)),
        Spec("car_no", "No car", "Households without car (households - households with at least one car)", "count", ("couples", "logement")),
        Spec("car_at_least_one", "1+ car", "Households with at least one car", "count", ("logement",)),
        Spec("car_one", "One car", "Households with exactly one car", "count", ("logement",)),
        Spec("car_at_least_two", "2+ cars", "Households with two cars or more", "count", ("logement",)),
        Spec("employed", "Employed", "Employed inhabitants aged 15+ (commuting modes total)", "count", ("activite",)),
        Spec("employed_act", "Employed active modes", "Employed going to work on foot or by bike", "count", ("activite",)),
        Spec("employed_moto", "Employed motorbike", "Employed going to work by motorised two-wheeler", "count", ("activite",)),
        Spec("employed_car", "Employed car", "Employed going to work by car", "count", ("activite",)),
        Spec("employed_pt", "Employed public transport", "Employed going to work by public transport", "count", ("activite",)),
    ]

    def __init__(self, builder):
        super().__init__(builder)
        self._warned = set()

    def prepare(self, year, names):
        d = self.b.insee(year).copy()
        d = d.drop_duplicates("ID").set_index("ID")
        d["area_km2"] = self.b.iris.set_index("ID")["area_km2"].reindex(d.index)
        return {"d": d, "used": {"insee": year}, "year": year, "layers": {}}

    def _c(self, ctx, *names):
        """First existing INSEE column among names (numeric); NaN + warning if none."""
        d = ctx["d"]
        for n in names:
            if n in d.columns:
                return pd.to_numeric(d[n], errors="coerce")
        key = (ctx["year"], names)
        if key not in self._warned:
            self._warned.add(key)
            self.logger.warning(self, "_c", f"{ctx['year']}: INSEE column(s) {list(names)} absent -> NaN")
        return pd.Series(np.nan, index=d.index)

    # population
    def ind_pop(self, ctx):          return self._c(ctx, "P_POP", "P_PMEN")
    def ind_density_pop(self, ctx):  return self.ind_pop(ctx) / (ctx["d"]["area_km2"] * 100)
    def ind_age_less_19(self, ctx):  return self._c(ctx, "P_POP0019")
    def ind_age_20_64(self, ctx):    return self._c(ctx, "P_POP2064")
    def ind_age_more_65(self, ctx):  return self._c(ctx, "P_POP65P")
    def ind_foreigner(self, ctx):    return self._c(ctx, "P_POP_ETR")

    # activity
    def ind_retired(self, ctx):      return self._c(ctx, "C_POP15P_STAT_GSEC32", "C_POP15P_CS7")

    # households
    def ind_household(self, ctx):    return self._c(ctx, "C_MEN")

    def ind_household_with_children(self, ctx):
        return self._c(ctx, "C_MEN") - (self._c(ctx, "C_MENPSEUL") + self._c(ctx, "C_MENCOUPSENF") + self._c(ctx, "C_MENSFAM"))

    def ind_household_home_owner(self, ctx):  return self._c(ctx, "P_RP_PROP")
    def ind_household_size(self, ctx):        return self.ind_pop(ctx) / self._c(ctx, "C_MEN").where(lambda s: s > 0)
    def ind_car_parking(self, ctx):           return self._c(ctx, "P_RP_GARL")

    # cars
    def ind_car_no(self, ctx):                return self._c(ctx, "C_MEN") - self._c(ctx, "P_RP_VOIT1P")
    def ind_car_at_least_one(self, ctx):      return self._c(ctx, "P_RP_VOIT1P")
    def ind_car_one(self, ctx):               return self._c(ctx, "P_RP_VOIT1")
    def ind_car_at_least_two(self, ctx):      return self._c(ctx, "P_RP_VOIT2P")

    # commuting modes
    def ind_employed(self, ctx):              return self._c(ctx, "C_ACTOCC15P")
    def ind_employed_moto(self, ctx):         return self._c(ctx, "C_ACTOCC15P_2ROUESMOT", "C_ACTOCC15P_DROU")
    def ind_employed_car(self, ctx):          return self._c(ctx, "C_ACTOCC15P_VOIT")
    def ind_employed_pt(self, ctx):           return self._c(ctx, "C_ACTOCC15P_TCOM")

    def ind_employed_act(self, ctx):
        walk = self._c(ctx, "C_ACTOCC15P_MAR")
        if "C_ACTOCC15P_VELO" in ctx["d"].columns:
            bike = self._c(ctx, "C_ACTOCC15P_VELO")
        else:
            self.logger.warning(self, "ind_employed_act", f"{ctx['year']}: C_ACTOCC15P_VELO absent, bike set to 0")
            bike = 0.0
        return walk + bike
