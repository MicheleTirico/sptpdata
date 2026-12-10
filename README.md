# sptpdata

Python library that builds a spatio-temporal dataset of IRIS indicators (one row per IRIS and year) from INSEE, BDTOPO,
land-cover (OCS) and income data, and normalises it.

## Install (conda + PyCharm)

1. Install [Miniconda](https://docs.conda.io/en/latest/miniconda.html) or Anaconda, and PyCharm.
2. Get the code:

```bash
git clone https://github.com/MicheleTirico/sptpdata.git
cd sptpdata
```

3. Create the conda environment (name `sptpdata`, defined in `environment.yaml`):

```bash
conda env create -f environment.yaml
```

4. Open the `sptpdata` folder in PyCharm (File > Open).
5. Select the environment as interpreter:
   - Click the interpreter selector (bottom right) > Add Interpreter > Add Local Interpreter.
   - Choose Conda, then Existing environment (Select existing).
   - If PyCharm does not find conda, set the path of the conda executable
     (`<conda folder>\Scripts\conda.exe` on Windows, `<conda folder>/bin/conda` on macOS and Linux).
   - Select `sptpdata` in the environment list and click OK.
6. Check the install: open the PyCharm Terminal (it uses the selected environment) and run

```bash
python run/run_checks.py --init
```

To update the environment after a change of `environment.yml`:

```bash
conda env update -f environment.yml --prune
```

Without conda: `pip install -r requirements.txt` in a Python 3.12 virtual environment (geopandas can be hard to
install with pip on Windows; conda is recommended).

## Run

1. Put the input files in `resources/<input_folder>/<kind>/<year>/` (see [docs/resources.md](docs/resources.md)).
2. Edit `run/config.txt`: study area, years, indicators (`list_indicators`), normalisation (`list_norm_*`).
3. Run, from the PyCharm Terminal or with a right click on the script > Run:

```bash
python run/run_checks.py        # inventory of the input files
python run/run_pipeline.py      # steps of list_steps: check area compute indicators normalize
python run/run_pipeline.py --steps normalize
python run/run_analysis.py [--norm]
```

In PyCharm, to pass `--steps normalize`: Run > Edit Configurations > select `run_pipeline` > Parameters.

Results are written to `output/<output_folder>/` (`intermediate/`, `final/`, `figures/`, `logs/`).
The main file is `final/iris_indicators`; the normalised one is `final/iris_indicators_norm`.

## Principles

- Only the indicators of `list_indicators` are computed. Adding one later computes only that one.
- Years are read from the input year folders. The `years` of `config.txt` build the final dataset, each year taking the
  closest computed year (columns `year_computed_<group>`, `year_gap_<group>`).
- A missing input gives NaN (never 0), with a warning in the log.
- `resources/` and `output/` are not versioned (empty folders only).

## Documentation

- [docs/indicators.md](docs/indicators.md): methodology of each indicator
- [docs/resources.md](docs/resources.md): where to download the input files and how to organise them
- [docs/revenus.md](docs/revenus.md): income files and commune fallback
- [docs/normalization.md](docs/normalization.md): normalisation methods
- [docs/outputs.md](docs/outputs.md): output files
- [docs/architecture.md](docs/architecture.md): code structure
