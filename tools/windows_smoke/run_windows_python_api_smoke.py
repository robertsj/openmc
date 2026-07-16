#!/usr/bin/env python3
"""Build a tiny model with Python and run it with native Windows openmc.exe."""

from __future__ import annotations

import argparse
import math
from pathlib import Path
import sys

try:
    import h5py
    import openmc
except ImportError as exc:  # pragma: no cover - exercised by environment setup
    raise SystemExit(
        "This smoke harness requires OpenMC's Python API and h5py. "
        "Run it with the Python environment used for the Windows OpenMC package."
    ) from exc


DEFAULT_CROSS_SECTIONS = Path(r"C:\Users\Jeremy\Downloads\openmc-smoke-test\xs\cross_sections.xml")
DEFAULT_WORK_DIR = Path(r"C:\Users\Jeremy\Downloads\openmc-python-api-smoke-test")


def decode_h5_string(value) -> str:
    if hasattr(value, "decode"):
        return value.decode()
    return str(value)


def clean_work_dir(work_dir: Path) -> None:
    work_dir.mkdir(parents=True, exist_ok=True)
    for pattern in ("statepoint.*.h5", "summary.h5", "tallies.out", "*.xml"):
        for stale in work_dir.glob(pattern):
            stale.unlink()


def build_model(cross_sections: Path) -> openmc.Model:
    material = openmc.Material(name="oxygen smoke material")
    material.set_density("g/cm3", 1.0)
    material.add_nuclide("O16", 1.0)

    materials = openmc.Materials([material])
    materials.cross_sections = str(cross_sections)

    sphere = openmc.Sphere(r=5.0, boundary_type="vacuum")
    cell = openmc.Cell(name="oxygen sphere", fill=material, region=-sphere)
    geometry = openmc.Geometry([cell])

    settings = openmc.Settings()
    settings.run_mode = "fixed source"
    settings.particles = 50
    settings.batches = 2
    settings.source = openmc.IndependentSource(
        space=openmc.stats.Point((0.0, 0.0, 0.0)),
        energy=openmc.stats.Discrete([14.0e6], [1.0]),
        particle="neutron",
    )

    tally = openmc.Tally(name="flux")
    tally.scores = ["flux"]
    tallies = openmc.Tallies([tally])

    return openmc.Model(
        geometry=geometry,
        materials=materials,
        settings=settings,
        tallies=tallies,
    )


def verify_statepoint(work_dir: Path) -> None:
    statepoint_path = work_dir / "statepoint.2.h5"
    if not statepoint_path.exists():
        raise SystemExit(f"Expected statepoint was not written: {statepoint_path}")

    with h5py.File(statepoint_path, "r") as statepoint:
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
        f"Verified {statepoint_path}: run_mode={run_mode!r}, batches={batches}, "
        f"particles={particles}, flux_mean={tally_mean:.12g}"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--openmc-exe",
        type=Path,
        help="Optional path to native Windows openmc.exe. If omitted, OpenMC's normal executable discovery is used.",
    )
    parser.add_argument(
        "--cross-sections",
        type=Path,
        default=DEFAULT_CROSS_SECTIONS,
        help="Path to a cross_sections.xml containing O16 data.",
    )
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=DEFAULT_WORK_DIR,
        help="Directory where XML inputs and OpenMC outputs are written.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.openmc_exe is not None and not args.openmc_exe.exists():
        raise SystemExit(f"OpenMC executable does not exist: {args.openmc_exe}")
    if not args.cross_sections.exists():
        raise SystemExit(f"Cross-section index does not exist: {args.cross_sections}")

    clean_work_dir(args.work_dir)
    model = build_model(args.cross_sections)
    model.export_to_xml(directory=args.work_dir)

    print(f"OpenMC Python: {openmc.__version__} ({openmc.__file__})")
    print(f"OpenMC executable: {args.openmc_exe if args.openmc_exe is not None else 'default discovery'}")
    print(f"Work directory: {args.work_dir}")

    # Use the subprocess executor path deliberately. On executable-only Windows
    # builds, Model.run() may import openmc.lib while checking initialization.
    run_kwargs = {"cwd": args.work_dir, "output": True}
    if args.openmc_exe is not None:
        run_kwargs["openmc_exec"] = str(args.openmc_exe)
    openmc.run(**run_kwargs)
    verify_statepoint(args.work_dir)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
