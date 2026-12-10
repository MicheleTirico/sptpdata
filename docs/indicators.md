# Indicators: methodology

Indicators are grouped by family of input files. Only those listed in `list_indicators` (`run/config.txt`) are computed.
Each group is computed for every year folder found in the inputs; the final years then take the closest computed year.

INSEE column names are used without the year prefix (`P17_POP` -> `P_POP`, `C22_MEN` -> `C_MEN`).
Non-numeric values and missing columns give NaN, never 0.

## Group insee (population, couples, activite, logement)

| Indicator | Definition | INSEE columns |
|---|---|---|
| `pop` | Inhabitants | `P_POP` (else `P_PMEN`) |
| `density_pop` | Inhabitants per hectare: `pop / (area_km2 * 100)` | `P_POP`, IRIS area |
| `age_less_19` | Inhabitants aged under 20 | `P_POP0019` |
| `age_20_64` | Inhabitants aged 20-64 | `P_POP2064` |
| `age_more_65` | Inhabitants aged 65+ | `P_POP65P` |
| `foreigner` | Foreign inhabitants | `P_POP_ETR` |
| `retired` | Retired inhabitants aged 15+ | `C_POP15P_STAT_GSEC32` (else `C_POP15P_CS7`) |
| `household` | Households | `C_MEN` |
| `household_with_children` | `C_MEN - (C_MENPSEUL + C_MENCOUPSENF + C_MENSFAM)` | `C_MEN`, `C_MENPSEUL`, `C_MENCOUPSENF`, `C_MENSFAM` |
| `household_home_owner` | Main residences occupied by their owner | `P_RP_PROP` |
| `household_size` | `pop / household` (NaN if households <= 0) | `P_POP`, `C_MEN` |
| `car_parking` | Main residences with a parking space | `P_RP_GARL` |
| `car_at_least_one` | Households with at least one car | `P_RP_VOIT1P` |
| `car_one` | Households with exactly one car | `P_RP_VOIT1` |
| `car_at_least_two` | Households with two cars or more | `P_RP_VOIT2P` |
| `car_no` | `C_MEN - P_RP_VOIT1P` | `C_MEN`, `P_RP_VOIT1P` |
| `employed` | Employed inhabitants aged 15+ | `C_ACTOCC15P` |
| `employed_act` | On foot + by bike: `C_ACTOCC15P_MAR + C_ACTOCC15P_VELO` (bike = 0 if the column does not exist) | `C_ACTOCC15P_MAR`, `C_ACTOCC15P_VELO` |
| `employed_moto` | Motorised two-wheelers | `C_ACTOCC15P_2ROUESMOT` (else `C_ACTOCC15P_DROU`) |
| `employed_car` | By car | `C_ACTOCC15P_VOIT` |
| `employed_pt` | By public transport | `C_ACTOCC15P_TCOM` |

Notes:
- All counts are raw counts. Shares are obtained in the normalisation step (`val_pop`, `val_household`, `val_employed`).
- IRIS codes change between INSEE releases. There is no spatial reconciliation: an IRIS absent from a release gets NaN.

## Group bdtopo (buildings, streets, adresses)

| Indicator | Definition |
|---|---|
| `buildings_ratio` | Sum of the building footprints inside the IRIS divided by the IRIS area |
| `organic_ratio` | \((V_1 + V_3) / V\): street nodes (ends of the street lines) of degree 1 or 3 over all nodes of the IRIS. Streets are clipped to the study area |
| `acc_15min_points` | Mean over the addresses of the IRIS of the number of target points reachable on the street network within `acc_cutoff_m` (default 1000 m) |

`acc_15min_points` method:
1. The street graph is built from the vertices and segments of the street lines (edge weight = length).
2. Addresses and target points are snapped to the nearest vertex.
3. For each address, the distinct target vertices within the network distance cutoff are counted (Dijkstra with a limit).
4. The counts are averaged per IRIS.

Targets are the centroids of the BDTOPO buildings whose `USAGE1` is in `acc_points_usage` (default `Commercial et services`).
This target definition has to be confirmed.

## Group ocs (land cover)

OCS classes are grouped on the first `ocs_group_length` characters (default 3) of `ocs_class_column` (default `code_us`):
`US1` ... `US6`.

| Indicator | Definition |
|---|---|
| `res_cover_ratio` | Area of the residential group (`ocs_residential_group`, default `US5`) inside the IRIS divided by the IRIS area |
| `land_use_mix` | Shannon entropy of the OCS groups in the IRIS divided by \(\ln k\), with \(k\) the number of groups present in the study area: \(-\sum p_i \ln p_i / \ln k\). NaN if \(k < 2\) |

## Group revenus

| Indicator | Definition |
|---|---|
| `med` | Median income per consumption unit of the IRIS. If the IRIS is absent from the IRIS file or its value is empty or masked, the median of its commune is used |

The origin of each value is saved in `med_source` (`iris`, `commune`, `missing`) in the intermediate file.
Details: [revenus.md](revenus.md).

## Spatial and temporal rules

- Areas are computed in the project CRS (`crs`, e.g. EPSG:2154), so ratios use metric areas.
- IRIS are selected with the study area: polygons with at least `iris_overlap_threshold` (0.9) of their area inside it,
  or all IRIS of the communes of a commune table.
- Several `study_area_id` values are merged into one study area.
- For a group, a final year takes the computed year closest to it (earlier years first); the gap is in `year_gap_<group>`.

## Normalisation

See [normalization.md](normalization.md): `none`, `val_<indicator>` and `minmax`.
