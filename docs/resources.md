# Input resources: where to download them

- Input files go in `resources/<input_folder>/<kind>/<year>/` (`<input_folder>` is set in `run/config.txt`).
- `resources/` is not versioned. File names are free; files whose name contains `meta` are ignored.
- Check the result with `python run/run_checks.py`.
- follow the informative structure in resource ([resources/empty_structure](resources/empty_structure):) for managing files  

| Kind (folder) | Year folders | Content |
|---|---|---|
| `iris` | no | IRIS contours (code column `CODE_IRIS`) |
| `study_area` | no | polygon file or commune table |
| `population`, `couples`, `activite`, `logement` | yes | INSEE census, infra-communal base (IRIS) |
| `buildings`, `streets`, `adresses` | yes | BDTOPO layers |
| `ocs` | yes | land-cover polygons |
| `revenus` | yes | two files per year: IRIS file and commune file |

## IRIS contours (`iris`)

- Product: Contours... IRIS (INSEE and IGN).
- IGN page: <https://geoservices.ign.fr/contoursiris>
- data.gouv.fr: <https://www.data.gouv.fr/datasets/contours-iris-r-2>
- Put the shapefile or GeoPackage in `resources/<input_folder>/iris/`. The code column is `CODE_IRIS` (`iris_code_column`).

## Study area (`study_area`)
- Defined by area boundaries in shapefile :
    * Geographical area, any polygon file with an area id column also works.
    * table of French id areas  
- area boundaries in shapefile :
    * Exemple input file : Urban attraction areas 2020 (AAV) :  <https://www.insee.fr/fr/information/4803954>
    * Example config: `study_area_column=aav2020`, `study_area_id=014` (metropolitan urban area of Grenoble).
    * Example config: `study_area_column=CODGEO`, `study_area_id=02015` (city of Paris).

## INSEE census, IRIS base (`population`, `couples`, `activite`, `logement`)

- Source: INSEE, Recensement de la population, base infracommunale (IRIS), one dataset per theme and census year.
- Example (couples, families, households): <https://www.insee.fr/fr/statistiques/9058978>
- Download the xlsx, csv or parquet of each theme and put it in `resources/<input_folder>/<theme>/<year>/`.
- The year is the census year of the file (folder name = 4 digits).
- For instance, data for year 2021 are 
    * Population en 2021, Recensement de la population - Base infracommunale (IRIS) : https://www.insee.fr/fr/statistiques/8268806
    * Couples - Familles - Ménages en 2021, Recensement de la population - Base infracommunale (IRIS) : https://www.insee.fr/fr/statistiques/8268828
    * Logement en 2021, Recensement de la population - Base infracommunale (IRIS) : https://www.insee.fr/fr/statistiques/8268838
    * Activité des résidents en 2021, Recensement de la population - Base infracommunale (IRIS) : https://www.insee.fr/fr/statistiques/8268843
  
## BDTOPO (`buildings`, `streets`, `adresses`)

- Source: IGN, BD TOPO. Download by department (Shapefile) or by region (GeoPackage).
- IGN page: <https://geoservices.ign.fr/bdtopo>
- data.gouv.fr: <https://www.data.gouv.fr/datasets/bd-topo-r>
- Layers used: buildings (`BATIMENT`, with `USAGE1`), streets (`TRONCON_DE_ROUTE`).
- `adresses`: address points (for example the BAN or the BDTOPO address layer).
- If a folder holds several data files, choose one with `file_streets`, `file_buildings` or `file_adresses` in `config.txt`.
 jlll

## Land cover (`ocs`)

- Source: IGN, OCS GE (large-scale land cover).
- IGN page: <https://geoservices.ign.fr/ocsge>
- Download page: <https://cartes.gouv.fr/rechercher-une-donnee/dataset/IGNF_OCS-GE>
- The class column is set with `ocs_class_column` (default `code_us`).

## Income (`revenus`)

Each year folder holds two files (names free): an IRIS file (name contains `IRI`) and a commune file (name contains `COM`).

- Source: INSEE, Filosofi (and the earlier Revenus fiscaux localisés for 2007).
- Filosofi series: <https://www.insee.fr/fr/metadonnees/source/serie/s1172>
- IRIS 2021 (declared incomes): <https://www.insee.fr/fr/statistiques/8229323>
- Download the "declared incomes" IRIS base and the commune base of the same year.
- Files used for French census data :

| Year | IRIS file | Commune file |
|---|---|---|
| 2007 | `RFDU2007IRI.xls` | `RFDU2007COM.xls` |
| 2012 | `BASE_TD_FILO_DEC_IRIS_2012.xls` | `FILO_DEC_COM.xls` |
| 2017 | `BASE_TD_FILO_DEC_IRIS_2017.xlsx` | `FILO2017_DEC_COM.xlsx` |
| 2021 | `BASE_TD_FILO_IRIS_2021_DEC.csv` | `FILO2021_DEC_COM.csv` |

- The `meta_*` files of the downloads can stay in the folder; they are ignored.
- TODO: add the direct links of the 2007, 2012 and 2017 files.

## Example layout

```
resources/grenoble/v01/
├── iris/                IRIS contours
├── study_area/          AAV2020.xlsx
├── population/2012/     ...
├── couples/2012/
├── activite/2012/
├── logement/2012/
├── buildings/2012/
├── streets/2012/
├── adresses/2012/
├── ocs/2012/
└── revenus/
    ├── 2007/            RFDU2007IRI.xls, RFDU2007COM.xls
    ├── 2012/            BASE_TD_FILO_DEC_IRIS_2012.xls, FILO_DEC_COM.xls
    ├── 2017/
    └── 2021/
```
