from __future__ import annotations
from pathlib import Path
import pandas as pd

REPORT_COLUMNS = ["variable", "old_value", "new_value"]


def fix_negatives(df, columns, keys):
    """Set the negative values of `columns` to 0. Returns (fixed copy, report).

    report: one row per corrected value = `keys` + variable, old_value, new_value."""
    out = df.copy()
    rows = []
    for c in columns:
        if c not in out.columns:
            continue
        x = pd.to_numeric(out[c], errors="coerce")
        neg = x < 0
        if not neg.any():
            continue
        part = pd.DataFrame(out.loc[neg, keys]).copy()
        part["variable"] = c
        part["old_value"] = x[neg].values
        part["new_value"] = 0.0
        rows.append(part)
        out[c] = x.mask(neg, 0.0)
    report = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=[*keys, *REPORT_COLUMNS])
    return out, report


def reports_dir(config):
    d = Path(config.output_dir) / "reports"
    d.mkdir(parents=True, exist_ok=True)
    return d


def write_report(config, name, df):
    """Write df as reports/<name>.csv (separator ;). Returns the path."""
    path = reports_dir(config) / f"{name}.csv"
    df.to_csv(path, sep=";", index=False, encoding="utf-8-sig")
    return path


def report_negatives(config, owner, report, name, label):
    """Log the corrections and write reports/<name>.csv; an old report of the same name is removed if nothing is found."""
    path = reports_dir(config) / f"{name}.csv"
    if report.empty:
        path.unlink(missing_ok=True)
        config.logger.log(owner, "report_negatives", f"{label}: no negative value")
        return None
    write_report(config, name, report)
    top = report["variable"].value_counts().head(5)
    config.logger.warning(owner, "report_negatives",
                          f"{label}: {len(report)} negative values set to 0 in {report['variable'].nunique()} variables "
                          f"({', '.join(f'{k}: {v}' for k, v in top.items())}) -> {path}")
    return path
