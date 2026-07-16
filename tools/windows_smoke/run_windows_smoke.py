#!/usr/bin/env python3
"""Run and verify a tiny native-Windows OpenMC smoke test."""

from __future__ import annotations

import argparse
import math
import os
from pathlib import Path, PureWindowsPath
import platform
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

try:
    import h5py
except ImportError as exc:  # pragma: no cover - exercised by environment setup
    raise SystemExit("This smoke harness requires h5py; install OpenMC's Python dependencies.") from exc


SCRIPT_DIR = Path(__file__).resolve().parent
FIXTURE_DIR = SCRIPT_DIR / "fixture"
FIXTURE_FILES = ("geometry.xml", "materials.xml", "settings.xml", "tallies.xml")

DEFAULT_OPENMC_EXE = Path("/mnt/c/Users/Jeremy/src/openmc-win/build-msvc-serial/bin/Release/openmc.exe")
DEFAULT_CROSS_SECTIONS = Path("/mnt/c/Users/Jeremy/Downloads/openmc-smoke-test/xs/cross_sections.xml")
DEFAULT_WORK_DIR_NAME = "openmc-windows-smoke-run"


def existing_default(*candidates: str | Path | None) -> Path | None:
    for candidate in candidates:
        if not candidate:
            continue
        path = Path(candidate).expanduser()
        if path.exists():
            return path
    return None


def running_under_wsl() -> bool:
    return platform.system() == "Linux" and Path("/mnt/c/Windows/System32/cmd.exe").exists()


def is_windows_drive_path(path: str) -> bool:
    return len(path) >= 3 and path[1:3] in (":\\", ":/")


def wsl_to_windows_path(path: Path) -> str:
    raw = str(path)
    if is_windows_drive_path(raw):
        return str(PureWindowsPath(raw))

    try:
        completed = subprocess.run(
            ["wslpath", "-w", raw],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        parts = path.resolve().parts
        if len(parts) >= 4 and parts[0] == "/" and parts[1] == "mnt" and len(parts[2]) == 1:
            drive = parts[2].upper() + ":"
            return str(PureWindowsPath(drive, *parts[3:]))
        raise

    return completed.stdout.strip()


def decode_h5_string(value) -> str:
    if hasattr(value, "decode"):
        return value.decode()
    return str(value)


def material_cross_sections_path(cross_sections: Path) -> str:
    if running_under_wsl():
        return wsl_to_windows_path(cross_sections)
    return str(cross_sections)


def prepare_work_dir(work_dir: Path, cross_sections: Path) -> None:
    work_dir.mkdir(parents=True, exist_ok=True)

    for pattern in ("statepoint.*.h5", "summary.h5", "tallies.out"):
        for stale in work_dir.glob(pattern):
            stale.unlink()

    for filename in FIXTURE_FILES:
        if filename != "materials.xml":
            shutil.copy2(FIXTURE_DIR / filename, work_dir / filename)

    tree = ET.parse(FIXTURE_DIR / "materials.xml")
    root = tree.getroot()
    cross_sections_node = root.find("cross_sections")
    if cross_sections_node is None:
        cross_sections_node = ET.Element("cross_sections")
        root.insert(0, cross_sections_node)
    cross_sections_node.text = material_cross_sections_path(cross_sections)
    ET.indent(tree, space="  ")
    tree.write(work_dir / "materials.xml", encoding="utf-8", xml_declaration=True)


def choose_default_work_dir(cross_sections: Path) -> Path:
    if running_under_wsl():
        resolved = cross_sections.resolve()
        parts = resolved.parts
        if len(parts) >= 4 and parts[0] == "/" and parts[1] == "mnt":
            return resolved.parent.parent / DEFAULT_WORK_DIR_NAME

    return Path(tempfile.mkdtemp(prefix="openmc-windows-smoke-"))


def run_openmc(openmc_exe: Path, cross_sections: Path, work_dir: Path) -> None:
    env = os.environ.copy()
    env["OPENMC_CROSS_SECTIONS"] = material_cross_sections_path(cross_sections)
    completed = subprocess.run(
        [str(openmc_exe)],
        cwd=work_dir,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    if completed.stdout:
        print(completed.stdout, end="")
    if completed.stderr:
        print(completed.stderr, end="", file=sys.stderr)

    if completed.returncode != 0:
        raise SystemExit(f"OpenMC smoke run failed with exit code {completed.returncode}")


def verify_statepoint(work_dir: Path) -> None:
    statepoints = sorted(work_dir.glob("statepoint.*.h5"))
    if statepoints != [work_dir / "statepoint.2.h5"]:
        found = ", ".join(path.name for path in statepoints) or "none"
        raise SystemExit(f"Expected only statepoint.2.h5; found {found}")

    with h5py.File(statepoints[0], "r") as statepoint:
        filetype = decode_h5_string(statepoint.attrs["filetype"])
        run_mode = decode_h5_string(statepoint["run_mode"][()])
        batches = int(statepoint["n_batches"][()])
        particles = int(statepoint["n_particles"][()])
        tallies_present = int(statepoint.attrs["tallies_present"])
        tally_results = statepoint["tallies/tally 1/results"][()]
        tally_sum = float(tally_results[0, 0, 0])
        tally_mean = tally_sum / batches

    checks = {
        "filetype is statepoint": filetype == "statepoint",
        "run mode is fixed source": run_mode == "fixed source",
        "2 batches": batches == 2,
        "50 particles": particles == 50,
        "tallies present": tallies_present == 1,
        "finite positive flux tally": math.isfinite(tally_mean) and tally_mean > 0.0,
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise SystemExit("Smoke verification failed: " + "; ".join(failed))

    print(
        f"Verified {statepoints[0]}: run_mode={run_mode!r}, batches={batches}, "
        f"particles={particles}, flux_mean={tally_mean:.12g}"
    )


def parse_args() -> argparse.Namespace:
    default_exe = existing_default(os.environ.get("OPENMC_WINDOWS_EXE"), DEFAULT_OPENMC_EXE)
    default_xs = existing_default(
        os.environ.get("OPENMC_WINDOWS_CROSS_SECTIONS"),
        DEFAULT_CROSS_SECTIONS,
        os.environ.get("OPENMC_CROSS_SECTIONS"),
    )

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--openmc-exe",
        type=Path,
        default=default_exe,
        help="Path to native Windows openmc.exe. Defaults to OPENMC_WINDOWS_EXE or the local workstation build.",
    )
    parser.add_argument(
        "--cross-sections",
        type=Path,
        default=default_xs,
        help="Windows-readable cross_sections.xml containing O16 data.",
    )
    parser.add_argument(
        "--work-dir",
        type=Path,
        help="Directory to stage XML inputs and OpenMC outputs. Defaults beside the cross-section fixture on WSL.",
    )
    parser.add_argument(
        "--keep-work-dir",
        action="store_true",
        help="Keep an auto-created temporary work directory after a successful run.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.openmc_exe is None:
        raise SystemExit("No OpenMC executable found; pass --openmc-exe or set OPENMC_WINDOWS_EXE.")
    if args.cross_sections is None:
        raise SystemExit("No cross_sections.xml found; pass --cross-sections or set OPENMC_CROSS_SECTIONS.")

    openmc_exe = args.openmc_exe.expanduser()
    cross_sections = args.cross_sections.expanduser()
    if not openmc_exe.exists():
        raise SystemExit(f"OpenMC executable does not exist: {openmc_exe}")
    if not cross_sections.exists():
        raise SystemExit(f"Cross-section index does not exist: {cross_sections}")

    auto_temp = args.work_dir is None
    work_dir = args.work_dir.expanduser() if args.work_dir else choose_default_work_dir(cross_sections)

    try:
        prepare_work_dir(work_dir, cross_sections)
        run_openmc(openmc_exe, cross_sections, work_dir)
        verify_statepoint(work_dir)
    finally:
        if (
            auto_temp
            and not args.keep_work_dir
            and work_dir.exists()
            and work_dir.name.startswith("openmc-windows-smoke-")
            and work_dir.name != DEFAULT_WORK_DIR_NAME
        ):
            shutil.rmtree(work_dir)


if __name__ == "__main__":
    main()
