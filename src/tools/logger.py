from __future__ import annotations
import datetime
from pathlib import Path


class Logger:
    """Console + file logger with class/method context."""

    def __init__(self, path_log="log.txt", store_log=True, init_store=True):
        self.path_log = Path(path_log)
        self.store_log = store_log
        self.display_log = True
        self.display_warning = True
        self.display_error = True
        if init_store and store_log:
            self.path_log.parent.mkdir(parents=True, exist_ok=True)
            self.path_log.write_text("", encoding="utf-8")

    def _fmt(self, state, cl, method, message):
        if cl is None:
            cl = "-"
        elif not isinstance(cl, str):
            cl = cl.__class__.__name__
        return f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {state:<4s} {message} (class: {cl}, method: {method or '-'})"

    def _emit(self, mess, show):
        if show:
            print(mess)
        if self.store_log:
            self.path_log.parent.mkdir(parents=True, exist_ok=True)
            with self.path_log.open("a", encoding="utf-8") as f:
                f.write(mess + "\n")

    def log(self, cl, method, message):
        self._emit(self._fmt("LOG", cl, method, message), self.display_log)

    def step(self, name):
        self._emit("# " + "-" * 90, self.display_log)
        self.log(None, "step", name)

    def warning(self, cl, method, message):
        self._emit(self._fmt("WAR", cl, method, message), self.display_warning)

    def missing_resource(self, name, consequence):
        self.warning(None, "missing_resource", f"Resource '{name}' not found -> {consequence}")

    def error(self, cl, method, message, exc=RuntimeError):
        self._emit(self._fmt("ERR", cl, method, message), self.display_error)
        raise exc(message)
