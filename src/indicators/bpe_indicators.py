from __future__ import annotations
import re
import numpy as np
import pandas as pd
import geopandas as gpd
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
from src.get_files.get_bpe import GetBpe, code_filter, matches
from src.indicators.base import IndicatorGroup, Spec

NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
METRICS = ("distance", "count")
PREFIX = "list_cod_mod_"


def bpe_definitions(config):
    """{indicator name: {"codes", "label", "metric", "cutoff_m"}} defined in config.txt.

    One indicator per key  list_COD_MOD_<name> = TYPEQU codes of the BPE ('D2*' = every code starting with D2):

        list_COD_MOD_acc_bpe_var_1=A205 A206 A207
        list_COD_MOD_acc_bpe_var_2=A205 A206 A207
        list_COD_MOD_acc_bpe_var_3=B205 B206 B207
        bpe_metric_acc_bpe_var_2=count            (optional) distance (default) | count
        bpe_cutoff_m_acc_bpe_var_2=1000           (optional, metric=count) default acc_cutoff_m
        bpe_label_acc_bpe_var_1=Accessibility to ...   (optional)

    <name> must be added to list_indicators to be computed.
    """
    out = {}
    for key, val in config.config.items():
        if not key.lower().startswith(PREFIX):
            continue
        name = key[len(PREFIX):]
        if not NAME_RE.match(name):
            raise ValueError(f"config.txt: '{key}': the indicator name '{name}' must be letters, digits and _ only")
        codes = [c.upper() for c in (val if isinstance(val, list) else str(val).split()) if c]
        if not codes:
            raise ValueError(f"config.txt: {key} is empty")
        metric = str(config.get(f"bpe_metric_{name}", "distance")).lower()
        if metric not in METRICS:
            raise ValueError(f"config.txt: bpe_metric_{name} must be one of {METRICS}")
        out[name] = dict(codes=codes, label=config.get(f"bpe_label_{name}", name), metric=metric,
                         cutoff_m=float(config.get(f"bpe_cutoff_m_{name}", config.get("acc_cutoff_m", 1000))))
    return out


class IndicatorsBpe(IndicatorGroup):
    """Accessibility to BPE facilities: one indicator per list_COD_MOD_<name> key of config.txt.

    Computed ONCE (file intermediate/indicators_bpe, no year in the name), with the BPE provided in resources/bpe and
    the streets and addresses of the latest year found in resources/. The year of the BPE is its column AN (e.g. 2025),
    saved in the column bpe_year: in the final dataset the values appear ONLY in the rows of that year (add it to
    `years` of config.txt).

    metric=distance : mean, over the addresses of the IRIS, of the street-network distance (m) to the NEAREST facility
                      of the list (method of the Mistere project). Addresses that cannot reach any facility are ignored.
    metric=count    : mean, over the addresses of the IRIS, of the number of facilities of the list reachable within
                      cutoff_m on the street network.
    Streets are read inside the study area enlarged by bd_buffer_m: set it at least as large as the longest distance
    to a facility you want to measure. Facilities that are not on the street network (nearest node farther than
    bpe_snap_max_m, default 300 m) are ignored.
    """

    NAME = "bpe"

    def __init__(self, builder):
        super().__init__(builder)
        self.defs = bpe_definitions(self.config)
        self.EXTRA = {n: ["bpe_year"] for n in self.defs}      # an older file without bpe_year is recomputed
        self.SPECS = [Spec(n, d["label"],
                           ("Mean network distance (m) to the nearest" if d["metric"] == "distance"
                            else f"Mean number reachable within {int(d['cutoff_m'])} m of the")
                           + f" BPE facility of type {' '.join(d['codes'])}",
                           "mean" if d["metric"] == "distance" else "count", ("adresses", "streets", "bpe"))
                      for n, d in self.defs.items()]

    def __getattr__(self, item):
        if item.startswith("ind_") and "defs" in self.__dict__ and item[4:] in self.defs:
            name = item[4:]
            return lambda ctx: self._indicator(ctx, name)
        raise AttributeError(item)

    def computation_years(self, names):
        """BPE is computed ONCE: file indicators_bpe (no year in the name)."""
        return [None]

    def prepare(self, year, names):
        """Streets and addresses of the latest year found in resources/; the BPE file is the one provided."""
        years = self.b.computation_years(["adresses", "streets"])
        if not years:
            return {"layers": {}, "used": {}, "year": None, "net": None}
        ref = max(years)
        layers, used = self.b.load_layers(ref, ["adresses", "streets"])
        codes = sorted({c for n in names for c in self.defs[n]["codes"]})
        bpe, dy = GetBpe(self.config, self.b.files).read(None, codes)
        if bpe is not None:
            layers["bpe"] = bpe
            used["bpe"] = dy
        ids = self.b.iris["ID"].values
        return {"layers": layers, "used": used, "year": ref, "net": None,
                "extra": {"bpe_year": pd.Series(float(dy) if dy is not None else np.nan, index=ids)}}

    @staticmethod
    def _network(streets):
        a_list, b_list = [], []
        for g in streets.geometry:
            if g is None or g.is_empty:
                continue
            for ln in (g.geoms if g.geom_type == "MultiLineString" else [g]):
                c = np.asarray(ln.coords)[:, :2]
                if len(c) >= 2:
                    a_list.append(c[:-1])
                    b_list.append(c[1:])
        a, b = np.vstack(a_list), np.vstack(b_list)
        pts = np.vstack([a, b])
        codes, uniq = pd.factorize(pd.MultiIndex.from_arrays([pts[:, 0], pts[:, 1]]))
        n = len(a)
        u, v = codes[:n], codes[n:]
        df = pd.DataFrame({"u": np.minimum(u, v), "v": np.maximum(u, v), "w": np.maximum(np.hypot(*(a - b).T), 1e-6)})
        df = df[df.u != df.v].groupby(["u", "v"], as_index=False)["w"].min()
        N = len(uniq)
        G = csr_matrix((np.r_[df.w, df.w], (np.r_[df.u, df.v], np.r_[df.v, df.u])), shape=(N, N))
        return G, np.asarray(uniq.tolist(), dtype=float)

    def _net(self, ctx):
        """Graph, KD-tree and address -> (node, IRIS) table, built once per computation."""
        if ctx["net"] is None:
            adr, streets = self.layer(ctx, "adresses"), self.layer(ctx, "streets")
            iris = self.b.iris
            if adr.empty or streets.empty:
                ctx["net"] = False
            else:
                G, coords = self._network(streets)
                tree = cKDTree(coords)
                a_node = tree.query(np.c_[adr.geometry.x, adr.geometry.y])[1]
                pts = gpd.GeoDataFrame({"node": a_node}, geometry=adr.geometry.values, crs=adr.crs)
                pts = gpd.sjoin(pts, iris[["ID", "geometry"]], how="inner", predicate="intersects")
                pts = pts[~pts.index.duplicated(keep="first")]
                ctx["net"] = (G, coords, tree, pts[["node", "ID"]].reset_index(drop=True))
        return ctx["net"]

    def _indicator(self, ctx, name):
        d = self.defs[name]
        iris_ids = self.b.iris["ID"].values
        nan = pd.Series(np.nan, index=iris_ids)
        net = self._net(ctx)
        if net is False or "bpe" not in ctx["layers"]:
            self.logger.warning(self, "_indicator", f"{name}: "
                                f"{'no addresses or streets' if net is False else 'BPE layer not loaded'} -> NaN")
            return nan
        G, coords, tree, addr = net
        bpe = ctx["layers"]["bpe"]
        exact, prefixes = code_filter(d["codes"])
        t = bpe[matches(bpe["TYPEQU"], exact, prefixes)]
        if t.empty:
            self.logger.warning(self, "_indicator", f"{name}: no facility of type {d['codes']} in the BPE -> NaN")
            return nan
        snap_d, t_node = tree.query(np.c_[t.geometry.x, t.geometry.y])
        keep = snap_d <= float(self.config.get("bpe_snap_max_m", 300))
        if not keep.any():
            self.logger.warning(self, "_indicator", f"{name}: no facility near the street network -> NaN")
            return nan
        if (~keep).any():
            self.logger.log(self, "_indicator", f"{name}: {int((~keep).sum())} of {len(keep)} facilities farther than "
                            f"bpe_snap_max_m from a street: ignored")
        t_nodes = np.unique(t_node[keep])
        if d["metric"] == "distance":
            dist = dijkstra(G, directed=False, indices=t_nodes, min_only=True)
            val = pd.Series(dist[addr["node"].values]).replace(np.inf, np.nan)
            unreachable = int(val.isna().sum())
            if unreachable:
                self.logger.warning(self, "_indicator", f"{name}: {unreachable} of {len(val)} addresses cannot reach any "
                                    f"facility (outside the street network read: increase bd_buffer_m) -> ignored in the mean")
        else:
            counts = {}
            sources = np.unique(addr["node"].values)
            chunk = max(1, int(1e7 // max(G.shape[0], 1)))
            for i in range(0, len(sources), chunk):
                idx = sources[i:i + chunk]
                dm = dijkstra(G, directed=False, indices=idx, limit=d["cutoff_m"])
                counts.update(zip(idx.tolist(), np.isfinite(dm[:, t_nodes]).sum(axis=1).tolist()))
            val = addr["node"].map(counts).astype(float)
        res = pd.Series(val.values, index=addr["ID"].values).groupby(level=0).mean()
        self.logger.log(self, "_indicator", f"BPE {ctx['used'].get('bpe')}, streets/addresses {ctx['year']}: {name} ({d['metric']}), "
                        f"{len(t_nodes)} facility nodes, {int(res.notna().sum())} IRIS with a value")
        return res.reindex(iris_ids)
