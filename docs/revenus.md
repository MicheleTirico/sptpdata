# Median income (med)

## Why two files
The IRIS income files (FiLoSoFi / revenus fiscaux localisés) contain only the communes that are divided into IRIS.
A commune that is not divided into IRIS has the IRIS code `<commune code>0000` in the IRIS contours but NO row in the
IRIS income file (checked on the 2007, 2012, 2017 and 2021 files: no IRIS code ends with 0000). In the IRIS files the
median of a small IRIS can also be hidden (`s`) or empty. For these IRIS the median of the COMMUNE is used.

## Files (one IRIS file and one commune file per year, same folder `revenus/<year>/`, names free)

| Year | IRIS file (sheet) | median column | commune file (sheet) | commune code | median column |
|---|---|---|---|---|---|
| 2007 | RFDU2007IRI.xls (D_UC) | RFUCQ207 | RFDU2007COM.xls (D_UC) | COM | RFUCQ207 |
| 2012 | BASE_TD_FILO_DEC_IRIS_2012.xls (IRIS_DEC) | DEC_MED12 | FILO_DEC_COM.xls (ENSEMBLE) | CODGEO | Q212 |
| 2017 | BASE_TD_FILO_DEC_IRIS_2017.xlsx (IRIS_DEC) | DEC_MED17 | FILO2017_DEC_COM.xlsx (ENSEMBLE) | CODGEO | Q217 |
| 2021 | BASE_TD_FILO_IRIS_2021_DEC.csv | DEC_MED21 | FILO2021_DEC_COM.csv | CODGEO | Q221 |

## Rules
- The IRIS file is the one whose name contains `revenus_iris_pattern` (default IRI), the commune file the one containing
  `revenus_com_pattern` (default COM). Files starting with / containing `meta` are ignored (not read, not listed).
- The header row is the row holding the id column AND at least 3 filled cells (a title cell "Iris" alone is not a header).
- Masked values (`s`), empty cells, decimal commas and values <= 0 are handled: they are NaN, never 0.
- `med` = IRIS median; if the IRIS is absent from the IRIS file or its median is empty, the median of the commune
  (first 5 characters of the IRIS code) is used.
- `med_source` (intermediate file only): iris | commune | missing. The log gives the counts per year.
- `med` stays NaN only if the commune median is also empty (small communes in the 2007 commune file, for example).
- Arrondissements (Paris, Lyon, Marseille): the commune value is used only if the commune file has the arrondissement code.
- The check step (`resource_status`) lists the two files of every year and warns when the commune file is absent.
