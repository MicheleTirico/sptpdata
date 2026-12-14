from __future__ import annotations
import datetime
import platform
import re
import sys
from collections import Counter
from importlib import metadata
from pathlib import Path
import numpy as np
import pandas as pd

STEP_TEXT = {
    "check": ("Check resources", "Lists the files found in the input folder for each source needed by the indicators."),
    "area": ("Study area and IRIS", "Builds the study area and selects the IRIS of the area (intermediate iris_area)."),
    "compute": ("Compute indicators", "For each group and computation year, computes only the indicators not yet stored "
                "in intermediate/ and writes them in a new part."),
    "indicators": ("Merge indicators", "For each handling year, each group takes its closest computed year; the parts are "
                   "merged on ID into the final panel (final/iris_indicators)."),
    "normalize": ("Normalise", "Normalises the final indicators with the methods given by list_norm_<method>."),
}

SECTIONS = [
    ("Project and study area", r"^(project_name|input_folder|output_folder|resources_root|output_root|crs|study_area.*)$"),
    ("Years and steps", r"^(years|list_steps|overwrite_intermediate|panel_per_year|log_per_run)$"),
    ("Indicators", r"^(list_indicators)$"),
    ("Accessibility and street network", r"^(acc_.*|bd_.*|bpe_.*|list_cod_mod_.*)$"),
    ("Normalisation", r"^(list_norm_.*|norm.*)$"),
]
EFFECTIVE = [("acc_cutoff_m", 1000, "walking cut-off (m) of acc_15min_points and of the metric 'count'"),
             ("bd_buffer_m", None, "margin (m) around the study area when reading BDTOPO (default 2 x acc_cutoff_m)"),
             ("acc_points_usage", "Commercial et services", "USAGE1 of the buildings used as targets of acc_15min_points"),
             ("bpe_snap_max_m", 300, "BPE facilities farther than this from a street are ignored"),
             ("overwrite_intermediate", "false", "recompute the intermediate files"),
             ("panel_per_year", "true", "one final file per year in addition to the panel")]


def esc(s):
    table = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_", "{": r"\{",
             "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
    return "".join(table.get(c, c) for c in str(s))


def tt(s):
    """Escaped monospaced text that may break after / _ . - (long paths)."""
    out = "".join(esc(c) + (r"\allowbreak{}" if c in "/\\_.-" else "") for c in str(s))
    return r"\texttt{" + out + "}"


def num(x, digits=4):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "--"
    if isinstance(x, (int, np.integer)):
        return str(int(x))
    return f"{x:.{digits}g}"


def table(headers, rows, spec, mono=()):
    if not rows:
        return "\\emph{none}\n"
    head = " & ".join(r"\textbf{" + esc(h) + "}" for h in headers) + r" \\"
    body = []
    for r in rows:
        body.append(" & ".join(tt(c) if i in mono else esc(c) for i, c in enumerate(r)) + r" \\")
    return ("{\\small\n\\begin{longtable}{" + spec + "}\n\\toprule\n" + head + "\n\\midrule\n\\endfirsthead\n\\toprule\n" + head
            + "\n\\midrule\n\\endhead\n\\bottomrule\n\\endfoot\n" + "\n".join(body) + "\n\\end{longtable}\n}\n")


L = r">{\raggedright\arraybackslash}"


def version(pkg):
    try:
        return metadata.version(pkg)
    except Exception:
        return "?"


def input_rows(pipe):
    rows = []
    for kind, who in sorted(pipe.needed_by().items()):
        try:
            years = pipe.ds.files.scan(kind)
            txt = "; ".join(f"{y if y is not None else 'no year'}: {Path(p).name}" for y, p in years) if years else "NOT FOUND"
        except Exception as exc:
            txt = f"? ({exc})"
        rows.append((kind, ", ".join(dict.fromkeys(who)), txt))
    return rows


def stats_rows(pipe):
    panel = getattr(pipe, "panel", None)
    cfg = pipe.config
    if panel is None:
        for name, reader in (("iris_indicators.parquet", pd.read_parquet), ("iris_indicators.csv", pd.read_csv)):
            f = cfg.final_dir / name
            if f.exists():
                try:
                    panel = reader(f)
                    break
                except Exception:
                    panel = None
    if panel is None:
        return []
    from src.indicators.summary import describe
    d = describe(pd.DataFrame(panel).drop(columns=["geometry"], errors="ignore"), pipe.names)
    n_iris = pd.DataFrame(panel).groupby("year")["ID"].nunique()
    rows = []
    for r in d.itertuples():
        tot = n_iris.get(r.year, np.nan)
        rows.append((pipe.names.index(r.COD_VAR), r.year, r.COD_VAR, int(r.n), f"{100 * (1 - r.n / tot):.1f}" if tot else "--",
                     num(r.mean), num(r.stdev), num(r.min), num(r.median), num(r.max)))
    rows.sort(key=lambda t: (t[0], t[1]))
    return [t[1:] for t in rows]


def build_tex(pipe, steps, timings, total_s, failure=None):
    cfg, ds = pipe.config, pipe.ds
    now = datetime.datetime.now()
    try:
        iris = pipe.builder.iris
        n_iris, area = len(iris), iris.geometry.area.sum() / 1e6
    except Exception:
        n_iris, area = "?", np.nan
    tim = dict(timings)
    out = [r"\documentclass[10pt,a4paper]{article}", r"\usepackage[T1]{fontenc}", r"\usepackage[utf8]{inputenc}",
           r"\usepackage[margin=1.7cm]{geometry}", r"\usepackage{booktabs,longtable,array}", r"\setlength{\parindent}{0pt}",
           r"\setlength{\tabcolsep}{3pt}", r"\setlength{\parskip}{4pt}", r"\begin{document}",
           r"\begin{center}{\LARGE\bfseries Run report: " + esc(cfg.project_name) + r"}\\[2pt]"
           + esc(f"{now:%Y-%m-%d %H:%M:%S}") + r"\end{center}"]
    status = "completed" if not failure else f"FAILED at step {failure[0]}: {failure[1]}"
    out += [r"\section{Run}", table(["Item", "Value"], [
        ("Status", status), ("Date", f"{now:%Y-%m-%d %H:%M:%S}"), ("Duration", f"{total_s:.1f} s"),
        ("Script", Path(sys.argv[0]).name), ("Config file", cfg.config_path), ("Log file", getattr(cfg, "log_file", "?")),
        ("Input folder", cfg.input_dir), ("Output folder", cfg.output_dir),
        ("Python / OS", f"{platform.python_version()} / {platform.platform()}"),
        ("Packages", f"pandas {version('pandas')}, geopandas {version('geopandas')}, numpy {version('numpy')}, "
                     f"scipy {version('scipy')}, shapely {version('shapely')}"),
    ], L + "p{3.2cm} " + L + "p{13cm}")]

    out += [r"\section{Study area}", table(["Item", "Value"], [
        ("Column = id(s)", f"{cfg.study_area_column} = {' '.join(map(str, cfg.study_area_id)) if isinstance(cfg.study_area_id, list) else cfg.study_area_id}"),
        ("CRS", cfg.crs), ("Number of IRIS", n_iris), ("Area", f"{area:.1f} km2" if area == area else "--"),
        ("Handling years (final)", " ".join(map(str, cfg.years)))], L + "p{4cm} " + L + "p{12cm}")]

    out += [r"\section{Process}", "Steps asked: " + esc(" -> ".join(steps)) + ".\n"]
    rows = []
    for k in ("check", "area", "compute", "indicators", "normalize"):
        title, desc = STEP_TEXT[k]
        st = (f"{tim[k]:.1f} s" if k in tim else ("not run" if k not in steps else "not reached"))
        rows.append((title, st, desc))
    out += [table(["Step", "Time", "What it does"], rows, L + "p{3.2cm} p{1.8cm} " + L + "p{11cm}")]

    out += [r"\subsection{Input data used}", table(["Source", "Needed by", "Folders found (year: file)"], input_rows(pipe),
                                                  L + "p{2.2cm} " + L + "p{4.8cm} " + L + "p{9cm}")]
    a = pd.DataFrame(ds.audit_rows) if getattr(ds, "audit_rows", None) else pd.DataFrame()
    out += [r"\subsection{Computation (intermediate files)}",
            table(list(a.columns), a.astype(str).values.tolist(), "".join(L + "p{%.1fcm} " % w for w in
                  ([2, 1.5, 2.5, 10] if a.shape[1] == 4 else [16 / max(a.shape[1], 1)] * a.shape[1]))) if len(a) else "\\emph{none}\n"]
    try:
        ym = pd.read_csv(cfg.final_dir / "year_mapping.csv")
        out += [r"\subsection{Year mapping}", "For each group, the computed year used for each handling year.\n",
                table(list(ym.columns), ym.astype(str).values.tolist(), "llll")]
    except Exception:
        pass

    out += [r"\section{Indicators}"]
    rows = []
    for g in pipe.by_group:
        for s in pipe.groups[g].SPECS:
            if s.name in pipe.by_group[g]:
                rows.append((s.name, g, s.label, s.long))
    out += [table(["Code", "Group", "Label", "Definition"], rows, L + "p{3.2cm} p{1.5cm} " + L + "p{3.5cm} " + L + "p{8cm}", mono=(0,))]
    bpe = getattr(pipe.groups.get("bpe"), "defs", None)
    if bpe:
        out += [r"\subsection{BPE definitions}", table(["Indicator", "COD_MOD", "Metric", "Cut-off (m)"],
                [(n, " ".join(d["codes"]), d["metric"], d["cutoff_m"] if d["metric"] == "count" else "--") for n, d in bpe.items()],
                L + "p{4cm} " + L + "p{7cm} p{2cm} p{2cm}", mono=(0,))]
    if cfg.map_norm:
        out += [r"\subsection{Normalisation}", table(["Method", "Indicators"], [(m, " ".join(v)) for m, v in cfg.map_norm.items()],
                                                    L + "p{4cm} " + L + "p{12cm}")]

    out += [r"\section{Parameters}", r"\subsection{Effective values of the main parameters}"]
    ac = float(cfg.get("acc_cutoff_m", 1000))
    rows = []
    for k, dflt, desc in EFFECTIVE:
        v = cfg.get(k)
        shown = v if v is not None else (2 * ac if k == "bd_buffer_m" else dflt)
        shown = int(shown) if isinstance(shown, float) and shown.is_integer() else shown
        rows.append((k, shown, "from config.txt" if v is not None else "default", desc))
    out += [table(["Parameter", "Value", "Origin", "Meaning"], rows, L + "p{3.8cm} " + L + "p{3cm} p{2.2cm} " + L + "p{7cm}", mono=(0, 1))]
    out += [r"\subsection{config.txt}"]
    left = dict(cfg.config)
    for title, pat in SECTIONS:
        keys = [k for k in left if re.match(pat, k, re.I)]
        if keys:
            out += [r"\textbf{" + esc(title) + "}\n", table(["Key", "Value"], [(k, " ".join(map(str, left.pop(k))) if isinstance(left[k], list) else left.pop(k)) for k in keys],
                                                              L + "p{5.5cm} " + L + "p{10.5cm}", mono=(0, 1))]
    if left:
        out += [r"\textbf{Other}" + "\n", table(["Key", "Value"], [(k, " ".join(map(str, v)) if isinstance(v, list) else v) for k, v in left.items()],
                                                  L + "p{5.5cm} " + L + "p{10.5cm}", mono=(0, 1))]

    st = stats_rows(pipe)
    out += [r"\section{Results}", r"\subsection{Descriptive statistics of the final indicators}",
            table(["Year", "Indicator", "n", "NaN %", "mean", "sd", "min", "median", "max"], st, "rl" + "r" * 7, mono=(1,)) if st else "\\emph{final dataset not available}\n"]
    files = sorted(cfg.final_dir.glob("*")) if cfg.final_dir.exists() else []
    out += [r"\subsection{Files in final/}", table(["File", "Size (kB)"], [(f.name, f"{f.stat().st_size / 1024:.0f}") for f in files if f.is_file()],
                                                    "p{12cm}r", mono=(0,))]

    warns = getattr(cfg.logger, "warnings", [])
    out += [r"\section{Warnings}"]
    if warns:
        cnt = Counter(warns)
        out += [f"{len(warns)} warning(s), {len(cnt)} distinct.\n",
                table(["Count", "Message"], [(n, m) for m, n in cnt.most_common(60)], "r" + L + "p{15cm}")]
    else:
        out += ["No warning.\n"]
    out += [r"\end{document}"]
    return "\n".join(out)


def write_tex(pipe, steps, timings, total_s, failure=None):
    cfg = pipe.config
    tex = build_tex(pipe, steps, timings, total_s, failure)
    stem = Path(cfg.log_file).stem if getattr(cfg, "log_file", None) else f"run_{datetime.datetime.now():%Y%m%d_%H%M%S}"
    d = cfg.output_dir / "reports"
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{stem}.tex"
    path.write_text(tex, encoding="utf-8")
    (cfg.final_dir / "run_report.tex").write_text(tex, encoding="utf-8")
    return path
