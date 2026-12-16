from __future__ import annotations
import os
import shutil
import subprocess
import sys
from pathlib import Path

AUX_EXT = (".aux", ".log", ".out", ".toc", ".lof", ".lot", ".fls", ".fdb_latexmk", ".synctex.gz")


def open_file(path):
    """Open a file with the default application (Windows, macOS, Linux)."""
    if sys.platform.startswith("win"):
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=False)
    else:
        subprocess.run(["xdg-open", str(path)], check=False)


def compile_tex(tex_path, engine="pdflatex", passes=2, open_pdf=False, clean_aux=False, logger=None):
    """Compile a .tex file next to itself. Returns the PDF path, or None if the compilation fails.

    Never raises: a LaTeX problem must not make the analysis fail. Errors are printed/logged.
    """
    def say(msg, warn=False):
        if logger is not None:
            (logger.warning if warn else logger.log)(None, "compile_tex", msg)
        else:
            print(msg)

    tex = Path(tex_path).resolve()
    if not tex.exists():
        say(f"compile_tex: {tex} not found", warn=True)
        return None
    if shutil.which(engine) is None:
        say(f"compile_tex: '{engine}' not found in PATH (install MiKTeX or TeX Live): {tex.name} not compiled", warn=True)
        return None

    cmd = [engine, "-interaction=nonstopmode", "-halt-on-error", "-file-line-error", tex.name]
    for i in range(passes):
        r = subprocess.run(cmd, cwd=tex.parent, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            log = tex.with_suffix(".log")
            txt = log.read_text(encoding="utf-8", errors="replace") if log.exists() else r.stdout
            errs = [l for l in txt.splitlines() if l.startswith("!") or ".tex:" in l]
            say(f"compile_tex: pass {i + 1} failed for {tex.name}, see {log}\n" + ("\n".join(errs[:20]) or txt[-1500:]), warn=True)
            return None

    pdf = tex.with_suffix(".pdf")
    if clean_aux:
        for ext in AUX_EXT:
            tex.with_suffix(ext).unlink(missing_ok=True)
    say(f"compile_tex: {pdf}")
    if open_pdf:
        try:
            open_file(pdf)
        except Exception as exc:
            say(f"compile_tex: cannot open {pdf.name}: {exc}", warn=True)
    return pdf


def compile_latest(reports_dir, pattern="*.tex", **kw):
    """Compile the most recent .tex of a folder (the report just written)."""
    files = sorted(Path(reports_dir).glob(pattern), key=lambda p: p.stat().st_mtime)
    return compile_tex(files[-1], **kw) if files else None