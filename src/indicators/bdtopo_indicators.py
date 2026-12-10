from __future__ import annotations
import numpy as np
import geopandas as gpd
import pandas as pd
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
from src.dataset.dataset_builder import union_geom
from src.indicators.base import IndicatorGroup, Spec


class IndicatorsBdtopo(IndicatorGroup):
    """BDTOPO indicators: buildings, streets (network) and addresses."""

    NAME = "bdtopo"
    SPECS = [
        Spec("buildings_ratio", "Building cover ratio", "Footprint of the buildings / IRIS area", "ratio", ("buildings",)),
        Spec("organic_ratio", "Organic ratio", "(V1 + V3) / V : share of street nodes of degree 1 or 3", "ratio", ("streets",)),
        Spec("acc_15min_points", "Accessibility 15 min points",
             "Mean, over the addresses of the IRIS, of the number of target points (centroids of selected buildings) "
             "reachable on the street network within acc_cutoff_m", "count", ("adresses", "streets", "buildings")),
    ]

    def ind_buildings_ratio(self, ctx):
        bld = self.layer(ctx, "buildings")[["geometry"]].copy()
        bld["geometry"] = bld.geometry.make_valid()
        iris = self.b.iris
        inter = gpd.overlay(bld, iris[["ID", "geometry"]], how="intersection", keep_geom_type=True)
        area = inter.geometry.area.groupby(inter["ID"]).sum()
        s = area.reindex(iris["ID"]).fillna(0.0).values / iris.geometry.area.values
        return pd.Series(s, index=iris["ID"].values)

    def ind_organic_ratio(self, ctx):
        streets = self.layer(ctx, "streets")[["geometry"]]
        iris = self.b.iris
        st = gpd.clip(streets, union_geom(iris.geometry))
        st = st.explode(index_parts=False, ignore_index=True)
        st = st[st.geometry.geom_type == "LineString"]
        if st.empty:
            return pd.Series(np.nan, index=iris["ID"].values)
        ends = [(g.coords[0][0], g.coords[0][1], g.coords[-1][0], g.coords[-1][1]) for g in st.geometry]
        e = np.asarray(ends)
        pts = pd.DataFrame({"x": np.r_[e[:, 0], e[:, 2]], "y": np.r_[e[:, 1], e[:, 3]]})
        deg = pts.groupby(["x", "y"]).size().rename("degree").reset_index()
        nodes = gpd.GeoDataFrame(deg, geometry=gpd.points_from_xy(deg.x, deg.y), crs=iris.crs)
        nodes = gpd.sjoin(nodes, iris[["ID", "geometry"]], how="inner", predicate="intersects")
        g = nodes.groupby("ID")["degree"]
        v, v13 = g.size(), g.apply(lambda s: int(s.isin([1, 3]).sum()))
        return (v13 / v).where(v > 0)

    def ind_acc_15min_points(self, ctx):
        adr = self.layer(ctx, "adresses")
        streets = self.layer(ctx, "streets")
        bld = self.layer(ctx, "buildings")
        cutoff = float(self.config.get("acc_cutoff_m", 1000))
        targets = self._targets(bld)
        iris = self.b.iris
        if targets.empty or adr.empty or streets.empty:
            return pd.Series(np.nan, index=iris["ID"].values)
        G, coords = self._network(streets)
        tree = cKDTree(coords)
        a_xy = np.c_[adr.geometry.x, adr.geometry.y]
        t_xy = np.c_[targets.geometry.x, targets.geometry.y]
        a_node = tree.query(a_xy)[1]
        t_nodes = np.unique(tree.query(t_xy)[1])
        counts = self._reachable_counts(G, np.unique(a_node), t_nodes, cutoff)
        pts = gpd.GeoDataFrame({"n": pd.Series(a_node).map(counts).values}, geometry=adr.geometry.values, crs=adr.crs)
        pts = gpd.sjoin(pts, iris[["ID", "geometry"]], how="inner", predicate="intersects")
        pts = pts[~pts.index.duplicated(keep="first")]
        return pts.groupby("ID")["n"].mean()

    def _targets(self, bld):
        """Centroids of the buildings whose USAGE1 is in acc_points_usage (separated by |)."""
        usage = [u.strip() for u in self.config.get("acc_points_usage", "Commercial et services").split("|") if u.strip()]
        b = bld
        if "USAGE1" in b.columns:
            b = b[b["USAGE1"].isin(usage)]
        else:
            self.logger.warning(self, "_targets", "column USAGE1 absent from buildings: all buildings are targets")
        c = b.copy()
        c["geometry"] = c.geometry.centroid
        return c[["geometry"]]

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

    @staticmethod
    def _reachable_counts(G, sources, target_nodes, cutoff):
        counts = {}
        chunk = max(1, int(1e7 // max(G.shape[0], 1)))
        for i in range(0, len(sources), chunk):
            idx = sources[i:i + chunk]
            d = dijkstra(G, directed=False, indices=idx, limit=cutoff)
            c = np.isfinite(d[:, target_nodes]).sum(axis=1)
            counts.update(zip(idx.tolist(), c.tolist()))
        return counts
