"""Read-only local capability inventory; no remote jobs or hidden installations."""
from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import sys

from .storage import now

def doctor(project=None):
    modules = {name: importlib.util.find_spec(name) is not None for name in
               ["yaml", "jsonschema", "docx", "docxcompose", "pypandoc", "pypdf", "pypdfium2", "PIL", "bibtexparser", "markdown_it", "sympy", "pint", "matplotlib", "numpy", "scipy"]}
    binaries = {name: shutil.which(name) for name in ["pandoc", "pdftoppm", "soffice", "xelatex", "latexmk", "git"]}
    try:
        from .documents import pandoc_path
        binaries["pandoc"] = pandoc_path()
    except Exception:
        pass
    word = None
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\WINWORD.EXE") as key:
                word = winreg.QueryValue(key, None)
        except OSError:
            pass
    missing = [name for name in ["yaml", "jsonschema"] if not modules[name]]
    return {"checked_at": now(), "status": "blocked" if missing else "pass", "python": sys.version,
            "executable": sys.executable, "platform": platform.platform(), "modules": modules, "binaries": binaries,
            "word": word, "missing_required": missing, "project": str(project.root) if project else None,
            "network_policy": project.config.get("tools", {}).get("network", "auto") if project else "not_probed",
            "limitations": ["Word installation does not establish successful COM rendering", "Network and remote compute were not executed"]}
