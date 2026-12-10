# Normalisation of the indicators

Normalisation is a step of the pipeline (`list_steps` of config.txt, or `python run/run_pipeline.py --steps normalize`).
It reads `final/iris_indicators` (raw values, never modified) and writes `final/iris_indicators_norm` with the SAME column names.

## Configuration

`config.txt` holds the map indicator -> method, one key per method (`list_norm_<method>`). It is the equivalent of
the dictionary `map_norm` (available as `config.map_norm`):

    list_norm_none          = year organic_ratio land_use_mix ...
    list_norm_val_pop       = age_less_19 age_20_64 ...
    list_norm_val_household = car_one car_no ...
    list_norm_val_employed  = employed_moto employed_car ...
    list_norm_minmax        = household pop density_pop med
    norm_minmax_scope       = global        # or: year

The method name decides the formula, so a new method needs no code: `list_norm_val_<X>` divides by the indicator `X`.

## Methods

| Method | Formula | Result |
|---|---|---|
| `none` | \(x\) | unchanged (ratios, indices, averages already comparable) |
| `val_pop` | \(x / \text{pop}\) | share of the population |
| `val_household` | \(x / \text{household}\) | share of the households |
| `val_employed` | \(x / \text{employed}\) | share of the employed inhabitants |
| `minmax` | \((x - \min) / (\max - \min)\) | value in [0, 1] |

Rules:
- The denominators (`pop`, `household`, `employed`) are the RAW values of the same IRIS and the same year, even if
  they are themselves min-max normalised in the output. They must be in `list_indicators`.
- A denominator \(\le 0\) or missing gives NaN (never 0). Infinite values become NaN.
- `minmax` uses the min and max over all IRIS and all years when `norm_minmax_scope=global` (default; keeps the
  years comparable) or per year when `year`. If max = min, the result is NaN.
- `year` in a list is ignored (it is not an indicator). An indicator of the map that is not in the dataset is ignored.
  An indicator of the dataset that is in no list is left unchanged with a warning (`unmapped`).
- Provenance columns (`year_computed_<group>`, `year_gap_<group>`) are copied unchanged.

## Outputs (`final/`)

| File | Content |
|---|---|
| `iris_indicators_norm`, `iris_indicators_norm_<year>` | same columns as `iris_indicators`, normalised values |
| `indicator_metadata_norm` | `indicator_metadata` + `NORMALIZATION`, `DENOMINATOR`, `NORM_SCOPE`, `NORM_FORMULA`, `NORM_RANGE` |
| `normalization_parameters` | min / max (per scope) and denominator used by each indicator |

## Choices to confirm

- The denominator of each `val_*` method is deduced from its name (`val_pop` -> `pop`); the old project code that
  produced the `_nor` columns was not found.
- The scope of the min-max (all years or one year) is a parameter; the default is global.
