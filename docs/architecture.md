# Architecture

## Flow

```
run/config.txt -> Config -> Pipeline (steps of list_steps)

  check       ResourceChecker   inventory of the input files          -> final/resource_status
  area        GetStudyArea, GetIris, DatasetBuilder                   -> intermediate/iris_area
  compute     IndicatorGroup.compute for each group and each          -> intermediate/indicators_<group>_<year>[_pNN]
              computation year (only the indicators not yet computed)
  indicators  merge of the intermediate parts, closest computed       -> final/iris_indicators(_<year>)
              year per group for each year of the txt
  normalize   Normalizer                                              -> final/iris_indicators_norm(_<year>)
```

## Folders

```
sptpdata/
├── run/
│   ├── config.txt          all the settings
│   ├── run_checks.py       inventory of the input files (--init creates the kind folders)
│   ├── run_pipeline.py     runs the steps (--steps overrides list_steps)
│   └── run_analysis.py     summaries, trends, Moran, maps (--norm uses the normalised dataset)
├── src/
│   ├── tools/              Config, Logger, FileManager, ResourceChecker
│   ├── get_files/          one reader per kind of input file
│   ├── dataset/            Dataset (run state), DatasetBuilder (IRIS, INSEE, layers), validators
│   ├── indicators/         one class per group: insee, bdtopo, ocs, revenus
│   ├── normalization.py    Normalizer
│   ├── analysis/           univariate, temporal and spatial analysis
│   └── pipeline.py         Pipeline
├── docs/
├── resources/              inputs (not versioned)
└── output/                 results (not versioned)
```

## Main classes

| Class | Role |
|---|---|
| `Config` | reads `config.txt`; keys containing `list` or `years` become lists; builds `map_norm` from the `list_norm_<method>` keys |
| `FileManager` | finds files by folder (`<kind>/<year>/<any file>`), reads csv, xlsx, xls, gpkg, shp, parquet, extracts zip and 7z, writes the outputs |
| `ResourceChecker` | writes `final/resource_status`: `present`, `empty` or `missing` per kind and year; two rows per year for `revenus` (IRIS and commune files) |
| `SourceReader` and `Get*` | one reader per kind; the year folder closest to the requested year is used |
| `DatasetBuilder` | selects the IRIS of the study area, builds the INSEE table, loads and clips the layers of a year |
| `IndicatorGroup` | base class of a group: `SPECS` (name, labels, type, needed kinds) and one method `ind_<name>(ctx)` per indicator |
| `Pipeline` | runs the steps, writes and merges the intermediate parts |
| `Normalizer` | applies `none`, `val_<X>` and `minmax` |

## Incremental computation

For each group and each computation year, the files `indicators_<group>_<year>` (first part), then `_p01`, `_p02`
(parts added later) are looked at. Only the indicators of `list_indicators` that are in no part are computed and written
in a new part. The `indicators` step merges all the parts on `ID`; if a column is in two parts, the later part wins.
`final/indicators_sources` gives the file of each indicator and year.

`overwrite_intermediate=true` deletes the parts of the groups in the list and recomputes them. A part stored in an older
format (for example `med` without `med_source`) is recomputed automatically.

## Years

- Computation years: the year folders found in `resources/`, for the kinds needed by the group.
- Final years: `years` of `config.txt`. A final year takes, for each group, the closest computed year (earlier first).

## Extending

- **New indicator:** add a `Spec(...)` to the `SPECS` of its group and a method `ind_<name>(self, ctx)` returning a Series
  indexed by IRIS `ID`. Add the name to `list_indicators`.
- **Extra information column** saved only in the intermediate file: `ctx.setdefault("extra", {})["col"] = Series`
  and `EXTRA = {"indicator": ["col"]}` in the group.
- **New group:** subclass `IndicatorGroup` and register it in `src/indicators/__init__.py` (`GROUPS`).
- **New input kind:** add a reader in `src/get_files/` and register it in `DatasetBuilder.READERS`.
- **New normalisation method:** `list_norm_val_<X>` in `config.txt` needs no code; other formulas go in `Normalizer.run`.

## Logging

`Logger` writes to the console and to `output/<output_folder>/logs/<project_name>.log`.
Levels: `LOG`, `WAR` (warning), `ERR` (error, stops the run). A missing input gives a warning and NaN values.
