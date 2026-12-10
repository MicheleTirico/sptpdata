from __future__ import annotations
import geopandas as gpd
import pandas as pd
from src.dataset.dataset import Dataset
from src.get_files import (GetStudyArea, GetIris, GetInsee, GetStreets, GetBuildings,
                           GetAddresses, GetOcs, GetRevenus)


def union_geom(geoms):
    return geoms.union_all() if hasattr(geoms, "union_all") else geoms.unary_union


class DatasetBuilder:
    """Builds the spatial base (study area, IRIS), the INSEE table and the layers of a computation year.

    Computation years come from the year folders found in the input folder (not from the txt).
    """

    READERS = {"streets": GetStreets, "buildings": GetBuildings, "adresses": GetAddresses,
               "ocs": GetOcs, "revenus": GetRevenus}

    def __init__(self, dataset: Dataset):
        self.ds = dataset
        self.config = dataset.config
        self.logger = dataset.logger
        self.files = dataset.files
        self._layer_cache: dict = {}
        self._iris = None

    # ---- study area and IRIS -------------------------------------------
    def build_study_area(self):
        area, _ = GetStudyArea(self.config, self.files).read()
        return self.ds.register("study_area", area)

    def build_iris(self, area=None):
        area = area if area is not None else self.ds.get_or_load("study_area")
        iris, _ = GetIris(self.config, self.files).read()
        if isinstance(area, gpd.GeoDataFrame):
            thr = float(self.config.get("iris_overlap_threshold", 0.9))
            inter = iris.geometry.intersection(union_geom(area.geometry)).area / iris.geometry.area
            iris = iris[inter >= thr].copy()
            self.logger.log(self, "build_iris", f"{len(iris)} IRIS kept (overlap >= {thr})")
        else:
            ccol = self.config.get("iris_commune_column", "INSEE_COM")
            if ccol not in iris.columns:
                self.logger.error(self, "build_iris", f"commune column {ccol} not in IRIS file: {list(iris.columns)}", KeyError)
            iris = iris[iris[ccol].astype(str).str.strip().isin(set(area["INSEE_COM"]))].copy()
            self.logger.log(self, "build_iris", f"{len(iris)} IRIS kept ({area['INSEE_COM'].nunique()} communes)")
        if iris.empty:
            self.logger.error(self, "build_iris", "no IRIS selected: check study_area_id and the commune codes", ValueError)
        iris["area_km2"] = iris.geometry.area / 1e6
        keep = ["ID", "area_km2", "geometry"] + [c for c in ("NOM_IRIS", "INSEE_COM") if c in iris.columns]
        self._iris = None
        return self.ds.register("iris_area", iris[keep], gpkg=True)

    @property
    def iris(self):
        """GeoDataFrame ID, area_km2, geometry (valid geometries)."""
        if self._iris is None:
            g = self.ds.get_or_load("iris_area")
            g = gpd.GeoDataFrame(g, geometry="geometry", crs=self.config.crs).reset_index(drop=True)
            g["geometry"] = g.geometry.make_valid()
            self._iris = g
        return self._iris

    # ---- years ---------------------------------------------------------
    def computation_years(self, kinds):
        """Union of the year folders (holding data) of the given kinds."""
        return sorted({y for k in kinds for y in self.files.available_years(k)})

    # ---- INSEE ---------------------------------------------------------
    def insee(self, year):
        """INSEE columns of the study IRIS for a computation year (each theme: closest year folder)."""
        key = f"insee_{year}"
        if key in self.ds.frames:
            return self.ds.frames[key]
        if self.ds.can_skip(key):
            self.logger.log(self, "insee", f"{key}: already exists, not recomputed")
            return self.ds.get_or_load(key)
        df, used = GetInsee(self.config, self.files).read(year)
        base = pd.DataFrame({"ID": self.iris["ID"].values})
        if df is not None:
            base = base.merge(df, on="ID", how="left")
            n_un = int(base.drop(columns="ID").isna().all(axis=1).sum())
            if n_un:
                self.logger.warning(self, "insee", f"{year}: {n_un} IRIS without INSEE row (IRIS codes change between releases)")
        self.ds.note("insee", year, "read" if df is not None else "missing", str(used))
        return self.ds.register(key, base)

    # ---- layers --------------------------------------------------------
    def load_layer(self, kind, year):
        """Layer from the folder closest to `year`, clipped to the study IRIS, cached. Returns (data, folder_year)."""
        _, sy = self.files.find_nearest(kind, year)
        if (kind, sy) in self._layer_cache:
            return self._layer_cache[(kind, sy)], sy
        data, sy = self.READERS[kind](self.config, self.files).read(year)
        if isinstance(data, gpd.GeoDataFrame):
            zone = union_geom(self.iris.geometry)
            data = data[data.intersects(zone)].copy()
        self._layer_cache[(kind, sy)] = data
        if data is not None:
            name = f"context_{kind}_{sy or year}"
            if not self.files.exists_stage(name):
                self.ds.register(name, data, csv=False)
        return data, sy

    def load_layers(self, year, kinds):
        layers, used = {}, {}
        for k in kinds:
            data, sy = self.load_layer(k, year)
            if data is not None:
                layers[k], used[k] = data, sy
        return layers, used
