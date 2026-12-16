from __future__ import annotations
import numpy as np
import pandas as pd
from src.indicators.base import IndicatorGroup, Spec


class IndicatorsRevenus(IndicatorGroup):
    """med = median income per consumption unit of the IRIS.

    The IRIS files do not contain the communes that are not divided into IRIS (IRIS code <commune>0000) and
    hide (s) the small IRIS. For every IRIS of the study area:
        1. IRIS value of the IRIS file, if it is filled;
        2. otherwise the median of its COMMUNE (first 5 characters of the IRIS code) from the commune file.
    The origin of each value is saved in the intermediate file (column med_source: iris | commune | missing).
    A warning is logged when more than `revenus_max_commune_share` (default 0.3) of the IRIS get a commune value:
    the IRIS file is then probably missing or not matching the IRIS codes of the study area.
    """

    NAME = "revenus"
    SPECS = [Spec("med", "Median income", "Median income per consumption unit (EUR); commune value when the IRIS value is empty",
                  "currency", ("revenus",))]
    EXTRA = {"med": ["med_source"]}

    def ind_med(self, ctx):
        rev = self.layer(ctx, "revenus")
        ids = pd.Series(self.b.iris["ID"].astype(str).values)
        iris = rev[rev["level"] == "iris"].drop_duplicates("code").set_index("code")["med"]
        com = rev[rev["level"] == "com"].drop_duplicates("code").set_index("code")["med"]
        v_iris = ids.map(iris)
        v_com = ids.str[:5].map(com)
        med = v_iris.where(v_iris.notna(), v_com)
        source = np.where(v_iris.notna(), "iris", np.where(v_com.notna(), "commune", "missing"))
        ctx.setdefault("extra", {})["med_source"] = pd.Series(source, index=ids.values)
        n = pd.Series(source).value_counts().to_dict()
        self.logger.log(self, "ind_med", f"{ctx['year']}: med from IRIS {n.get('iris', 0)}, commune {n.get('commune', 0)}, "
                                         f"missing {n.get('missing', 0)}")
        share = n.get("commune", 0) / max(len(ids), 1)
        if share > float(self.config.get("revenus_max_commune_share", 0.3)):
            self.logger.warning(self, "ind_med", f"{ctx['year']}: {share:.0%} of the IRIS get the median of their commune "
                                                 f"(same value for all the IRIS of a commune): check the IRIS file of "
                                                 f"revenus/{ctx['used'].get('revenus')} and its IRIS codes")
        return pd.Series(med.values, index=ids.values)
