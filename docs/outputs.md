# Outputs

Everything is written to `output/<output_folder>/`. Formats: csv (separator `;`), parquet (if `pyarrow` is installed),
gpkg for tables with geometry.

## intermediate/

Partial results reused by the next runs.

| File | Content |
|---|---|
| `study_area` | study area (polygons or list of communes) |
| `iris_area` | selected IRIS: `ID`, `area_km2`, geometry |
| `insee_<year>` | INSEE columns of the selected IRIS for a computation year |
| `context_<kind>_<year>` | layer read and clipped to the study area (parquet) |
| `indicators_<group>_<year>` | first computed indicators of a group and year |
| `indicators_<group>_<year>_p01`, `_p02` | indicators added later |
| `_extracted/` | content of zip and 7z archives found in `resources/` |

`indicators_revenus_<year>` also holds `med_source` (`iris`, `commune`, `missing`).

## final/

| File | Content |
|---|---|
| `iris_indicators` | final dataset, one row per IRIS and year |
| `iris_indicators_<year>` | same, one file per year (`panel_per_year=true`) |
| `iris_indicators_norm`, `iris_indicators_norm_<year>` | normalised dataset (same columns) |
| `indicator_metadata` | code, short and long label, type and group of each indicator |
| `indicator_metadata_norm` | metadata + method, denominator, scope and formula of the normalisation |
| `normalization_parameters` | min, max and denominator used by each indicator |
| `year_mapping` | for each group and final year, the computed year used and the gap |
| `indicators_sources` | intermediate file each indicator comes from |
| `descriptive_statistics` | count, mean, stdev, min, median, max per year and indicator |
| `resource_status` | inventory of the input files (kind, role, year, status, path) |
| `audit` | what was computed, read or missing in the run |
| `run_report.md` | summary of the run |

## Columns of `iris_indicators`

| Column | Meaning |
|---|---|
| `ID` | IRIS code |
| `year` | final year |
| `<indicator>` | one column per name of `list_indicators`, in the same order |
| `year_computed_<group>` | computed year used for the group (insee, bdtopo, ocs, revenus) |
| `year_gap_<group>` | `year` minus `year_computed_<group>` |
| `geometry` | IRIS geometry (gpkg and parquet only) |

A value that could not be computed is empty (NaN), never 0.

## figures/ and logs/

- `figures/`: charts and maps of `run_analysis.py`.
- `logs/<project_name>.log`: log of the last run.
