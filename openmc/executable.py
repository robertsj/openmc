"""Helpers for locating the OpenMC executable bundled with a Python package."""

from __future__ import annotations

import importlib.resources
import os
from pathlib import Path
import sys


def _is_default_executable(openmc_exec) -> bool:
    return openmc_exec is None or str(openmc_exec) == "openmc"


def find_openmc_executable(openmc_exec: str | os.PathLike | None = "openmc") -> str:
    """Return an executable path for subprocess-based OpenMC runs.

    If *openmc_exec* is left at the normal default, prefer a native executable
    bundled in the installed Python package. Otherwise, return the caller's
    explicit executable value unchanged.
    """
    if not _is_default_executable(openmc_exec):
        return str(openmc_exec)

    if sys.platform == "win32":
        bundled = importlib.resources.files("openmc") / "bin" / "openmc.exe"
        if Path(bundled).exists():
            return str(bundled)

    return "openmc"
