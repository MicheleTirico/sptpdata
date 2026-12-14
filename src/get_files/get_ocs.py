from __future__ import annotations
import geopandas as gpd
import pandas as pd
from shapely.geometry import box
from src.get_files.base import SourceReader


class GetOcs(SourceReader):
    """Land cover (OCS), one folder per year and per department: <input>/ocs/<year>/<department folder>/<file>.

    Example: <input>/ocs/2008/D038/ocs.shp, <input>/ocs/2008/D073/ocs.gpkg. The year folder closest to the requested
    year is used; ALL the files found inside it (all department folders) are read and concatenated, so a study area
    crossing several departments is covered. If the same file exists in several formats, only the best one is read.
    Only the polygons inside the bounding box of the study IRIS are read (when the IRIS file of the run exists).
    Without year folders, the files of <input>/ocs/ are read.
    """

    kind = "ocs"

    def harmonize(self, df):
        if df.crs is None:
            self.logger.warning(self, "harmonize", f"OCS file without CRS: {self.config.crs} assumed")
            return df.set_crs(self.config.crs)
        return df.to_crs(self.config.crs)

    def _zone(self):
        """Bounding box (GeoSeries) of the study IRIS, or None if it is not available yet."""
        try:
            iris = self.files.read_stage("iris_area")
            crs = iris.crs or self.config.crs
            return gpd.GeoSeries([box(*iris.total_bounds)], crs=crs).to_crs(self.config.crs)
        except Exception:
            return None

    def _read_file(self, path, zone):
        if zone is None:
            return self.files.read(path)
        if path.suffix.lower() == ".parquet":
            g = self.files.read(path)
            if isinstance(g, gpd.GeoDataFrame) and g.crs is not None:
                g = g.to_crs(self.config.crs)
                x0, y0, x1, y1 = zone.total_bounds
                g = g.cx[x0:x1, y0:y1]
            return g
        try:
            return self.files.read(path, bbox=zone)
        except (TypeError, ValueError):
            return self.files.read(path)

    def read(self, year=None):
        """(GeoDataFrame, source_year) or (None, None) when nothing is found."""
        _, sy = self.files.find_nearest(self.kind, year)
        files = self.files.find_all(self.kind, sy)
        selected, seen = [], set()
        for p in files:                                   # files are sorted best format first
            key = (p.parent, p.stem.lower())
            if key not in seen:
                seen.add(key)
                selected.append(p)
        if not selected:
            self.logger.missing_resource(f"{self.kind} {year or ''}", "skipped")
            return None, None
        if year is not None and sy is not None and sy != year:
            self.logger.log(self, "read", f"{self.kind}: year {year} <- folder {sy}")
        zone = self._zone()
        frames, folders = [], set()
        for p in selected:
            try:
                g = self._read_file(p, zone)
            except Exception as exc:
                self.logger.warning(self, "read", f"{p.name}: {type(exc).__name__}: {str(exc)[:100]} -> skipped")
                continue
            if not isinstance(g, gpd.GeoDataFrame) or g.empty:
                continue
            frames.append(self.harmonize(g))
            folders.add(p.parent.name)
        if not frames:
            self.logger.missing_resource(f"{self.kind} {sy or year or ''}: no polygon in the study area ({len(selected)} files)",
                                         "skipped")
            return None, None
        out = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), geometry="geometry", crs=self.config.crs)
        self.logger.log(self, "read", f"{self.kind} {sy if sy is not None else '(no year)'}: {len(selected)} files, "
                                      f"{len(folders)} folders with polygons ({', '.join(sorted(folders))}), {len(out)} polygons")
        return out, sy
