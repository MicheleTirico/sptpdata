from __future__ import annotations
import geopandas as gpd
import pandas as pd
from shapely.geometry import box
from src.get_files.base import SourceReader
from src.tools.files import dept_of_iris


class _Bd(SourceReader):
    """BDTOPO layer split into one file (or folder of files) per department and per year.

        <kind>/<year>/<department>/<any file>        e.g. streets/2022/38/TRONCON_DE_ROUTE.shp or .../D038/...
        <kind>/<year>/<file with the department>     e.g. streets/2022/TRONCON_DE_ROUTE_D038.gpkg

    Files are chosen in two steps: the departments of the study IRIS (IRIS code 38185xxxx -> 38) are always read;
    a file of ANOTHER department is also read when its extent touches the study area enlarged by `bd_buffer_m`
    (default 2 x acc_cutoff_m), so streets and buildings just across a department border are not lost.
    A file whose department cannot be found is always read. Inside each file only that enlarged zone is read.
    All the files are merged into ONE layer (CRS = config.crs).
    """

    def study_zone(self):
        """(departments of the study IRIS, enlarged bounding box as GeoSeries), or (None, None) before the area step."""
        try:
            iris = self.files.read_stage("iris_area")
        except FileNotFoundError:
            return None, None
        deps = {dept_of_iris(c) for c in iris["ID"]}
        if not isinstance(iris, gpd.GeoDataFrame) or iris.geometry.isna().all():
            return deps, None
        buf = float(self.config.get("bd_buffer_m", 2 * float(self.config.get("acc_cutoff_m", 1000))))
        x0, y0, x1, y1 = iris.total_bounds
        zone = gpd.GeoSeries([box(x0 - buf, y0 - buf, x1 + buf, y1 + buf)], crs=iris.crs or self.config.crs)
        return deps, zone

    @staticmethod
    def touches(path, zone):
        """True if the extent of the file intersects the zone; True too when the extent cannot be read."""
        try:
            import pyogrio
            info = pyogrio.read_info(path)
            x0, y0, x1, y1 = info["total_bounds"]
            z = zone.to_crs(info["crs"]) if info.get("crs") else zone
            return bool(z.iloc[0].intersects(box(x0, y0, x1, y1)))
        except Exception:
            return True

    def read(self, year=None):
        path, sy = self.resolve(year)
        if path is None:
            self.logger.missing_resource(f"{self.kind} {year or ''}", "skipped")
            return None, None
        if year is not None and sy is not None and sy != year:
            self.logger.log(self, "read", f"{self.kind}: year {year} <- folder {sy}")
        by_dept = self.files.find_by_dept(self.kind, sy)
        deps, zone = self.study_zone()
        wanted = set(by_dept) if deps is None else {d for d in by_dept if d is None or d in deps}
        if deps is not None:
            for d in sorted(deps - {k for k in by_dept if k is not None}):
                if None not in by_dept:
                    self.logger.warning(self, "read", f"{self.kind}/{sy}: no file for department {d} (study area): "
                                                      f"its part of the study area is empty")
            if zone is not None:
                for d in sorted(set(by_dept) - wanted, key=str):
                    if any(self.touches(f, zone) for f in by_dept[d]):
                        wanted.add(d)
                        self.logger.log(self, "read", f"{self.kind}/{sy}: department {d} is outside the study IRIS but "
                                                      f"touches the study area buffer: read")
            skipped = sorted(str(d) for d in set(by_dept) - wanted)
            if skipped:
                self.logger.log(self, "read", f"{self.kind}/{sy}: departments far from the study area, not read: {skipped}")
        frames = []
        for dep in sorted(wanted, key=str):
            for f in by_dept[dep]:
                kw = {"bbox": zone} if zone is not None and f.suffix.lower() in (".shp", ".gpkg", ".geojson") else {}
                g = self.files.read(f, **kw)
                if isinstance(g, gpd.GeoDataFrame) and len(g):
                    frames.append(self.harmonize(g))
                self.logger.log(self, "read", f"{self.kind}/{sy} dept {dep or '?'}: {f.name} -> {len(g)} rows")
        if not frames:
            self.logger.warning(self, "read", f"{self.kind}/{sy}: no feature read for the study area")
            return None, None
        data = pd.concat(frames, ignore_index=True)
        return gpd.GeoDataFrame(data, geometry="geometry", crs=frames[0].crs), sy

    def harmonize(self, df):
        return df.to_crs(self.config.crs)


class GetStreets(_Bd):
    kind = "streets"


class GetBuildings(_Bd):
    kind = "buildings"


class GetAddresses(_Bd):
    kind = "adresses"
