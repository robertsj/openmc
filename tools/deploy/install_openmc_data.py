#!/usr/bin/env python3
"""Install selected OpenMC HDF5 data for local wheel deployments.

This helper intentionally lives outside the OpenMC package. It wraps
openmc_data_downloader with a course-friendly interactive workflow:

* ENDF/B version aliases such as endf7.1 and endf8.0
* element selection such as --elements=H,O,U
* a visible size/location confirmation before any download
* cross_sections.xml generation from all HDF5 files present in the destination
* conda activation scripts that set OPENMC_CROSS_SECTIONS by default
"""

from __future__ import annotations

import argparse
import contextlib
import io
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


DEFAULT_SIZE_SAMPLE_LIMIT = 50
DEFAULT_PARTICLES = ("neutron",)


@dataclass(frozen=True)
class DownloadPlan:
    library: str
    elements: tuple[str, ...]
    particles: tuple[str, ...]
    sab: tuple[str, ...]
    destination: Path
    dataframe: object
    selected_file_count: int


@dataclass(frozen=True)
class SizeEstimate:
    selected_count: int
    already_present_count: int
    download_count: int
    existing_bytes: int
    estimated_download_bytes: int | None
    exact: bool
    sampled_count: int
    known_sample_count: int


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Interactively download OpenMC cross-section data and configure "
            "OPENMC_CROSS_SECTIONS for the active conda environment."
        )
    )
    parser.add_argument(
        "--elements",
        nargs="*",
        default=None,
        metavar="ELEMENT",
        help=(
            "Element symbols to install, either comma-separated or space-separated "
            "(for example --elements=H,O,U or --elements H O U). Omit or use "
            "--elements=all to install all available neutron data for the library."
        ),
    )
    parser.add_argument(
        "--version",
        default="latest",
        help=(
            "ENDF/B version alias such as endf7.1, endf8.0, latest, or an exact "
            "openmc_data_downloader library name. Defaults to latest available ENDF/B."
        ),
    )
    parser.add_argument(
        "--destination",
        type=Path,
        default=None,
        help=(
            "Directory where HDF5 files and cross_sections.xml will be stored. "
            "Defaults to ~/openmc-data/<library>."
        ),
    )
    parser.add_argument(
        "--particles",
        nargs="+",
        choices=("neutron", "photon"),
        default=list(DEFAULT_PARTICLES),
        help="Particle data to install. Defaults to neutron.",
    )
    parser.add_argument(
        "--sab",
        nargs="*",
        default=[],
        metavar="NAME",
        help="Optional thermal scattering S(a,b) data names accepted by openmc_data_downloader.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Redownload files even if they already exist in the destination.",
    )
    parser.add_argument(
        "--no-set-env",
        action="store_true",
        help="Download data and write cross_sections.xml without configuring OPENMC_CROSS_SECTIONS.",
    )
    parser.add_argument(
        "--full-size-check",
        action="store_true",
        help=(
            "Use HTTP HEAD requests for every selected file when estimating size. "
            "By default, large installs sample the first 50 files to avoid a slow prompt."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show the install plan and size estimate without prompting or downloading.",
    )
    return parser.parse_args(argv)


def load_downloader_modules():
    try:
        import pandas as pd
        import openmc
        import openmc_data_downloader as odd
        from openmc_data_downloader.cross_sections_directory import NATURAL_ABUNDANCE
        from openmc_data_downloader.utils import (
            download_data_frame_of,
            identify_elements_to_download,
            identify_isotopes_to_download,
            identify_sabs_to_download,
        )
    except ModuleNotFoundError as exc:
        missing = exc.name or "a required module"
        raise SystemExit(
            f"Missing dependency: {missing}\n\n"
            "Install the OpenMC wheel first, then install the downloader helper:\n"
            "  python -m pip install openmc_data_downloader\n"
        ) from exc

    return {
        "pd": pd,
        "openmc": openmc,
        "odd": odd,
        "natural_abundance": NATURAL_ABUNDANCE,
        "download_data_frame_of": download_data_frame_of,
        "identify_elements_to_download": identify_elements_to_download,
        "identify_isotopes_to_download": identify_isotopes_to_download,
        "identify_sabs_to_download": identify_sabs_to_download,
    }


def normalize_elements(values: list[str] | None) -> tuple[str, ...]:
    if not values:
        return ("all",)

    tokens: list[str] = []
    for value in values:
        for token in re.split(r"[,\s]+", value.strip()):
            if token:
                tokens.append(token)

    if not tokens:
        return ("all",)

    if any(token.lower() == "all" for token in tokens):
        if len(tokens) > 1:
            raise SystemExit("--elements=all cannot be combined with specific elements.")
        return ("all",)

    return tuple(token[:1].upper() + token[1:].lower() for token in tokens)


def endfb_version_tuple(library: str) -> tuple[int, int] | None:
    match = re.match(r"ENDFB-(\d+)\.(\d+)", library, flags=re.IGNORECASE)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


def requested_endfb_version(value: str) -> tuple[int, int] | None:
    cleaned = value.strip().lower()
    if cleaned in {"", "latest", "default", "recent", "newest"}:
        return None

    compact = re.sub(r"[^a-z0-9.]", "", cleaned)
    match = re.search(r"endf(?:b)?v?(\d+)(?:\.(\d+))?", compact)
    if not match:
        return None

    major = int(match.group(1))
    minor = int(match.group(2) or 0)
    return major, minor


def resolve_library(requested: str, lib_options: Iterable[str]) -> str:
    lib_options = tuple(lib_options)
    if requested in lib_options:
        return requested

    endfb_libraries = [
        (version, library)
        for library in lib_options
        if (version := endfb_version_tuple(library)) is not None
    ]
    if not endfb_libraries:
        raise SystemExit(
            "openmc_data_downloader did not report any ENDF/B libraries. "
            f"Available libraries: {', '.join(lib_options)}"
        )

    desired = requested_endfb_version(requested)
    if desired is None:
        return max(endfb_libraries, key=lambda item: item[0])[1]

    matches = [library for version, library in endfb_libraries if version == desired]
    if matches:
        return matches[0]

    available = ", ".join(
        f"endf{major}.{minor} ({library})"
        for (major, minor), library in sorted(endfb_libraries)
    )
    raise SystemExit(
        f"No ENDF/B {desired[0]}.{desired[1]} library is available through "
        f"openmc_data_downloader. Available ENDF/B libraries: {available}"
    )


def library_slug(library: str) -> str:
    return re.sub(r"[^A-Za-z0-9.]+", "-", library).strip("-").lower()


def default_destination(library: str) -> Path:
    return Path.home() / "openmc-data" / library_slug(library)


def validate_elements(elements: tuple[str, ...], natural_abundance: dict[str, list[str]]) -> None:
    if elements == ("all",):
        return

    unknown = [element for element in elements if element not in natural_abundance]
    if unknown:
        raise SystemExit(
            "Unknown element symbol(s): "
            + ", ".join(unknown)
            + "\nUse symbols such as H, O, U, or use --elements=all."
        )

    empty = [element for element in elements if not natural_abundance[element]]
    if empty:
        raise SystemExit(
            "The downloader cannot expand these elements to naturally occurring "
            f"nuclides: {', '.join(empty)}"
        )


def quiet_call(func, *args, **kwargs):
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        return func(*args, **kwargs)


def build_dataframe(modules: dict[str, object], library: str, elements: tuple[str, ...],
                    particles: tuple[str, ...], sab: tuple[str, ...]):
    pd = modules["pd"]
    natural_abundance = modules["natural_abundance"]
    odd = modules["odd"]
    identify_elements_to_download = modules["identify_elements_to_download"]
    identify_isotopes_to_download = modules["identify_isotopes_to_download"]
    identify_sabs_to_download = modules["identify_sabs_to_download"]

    frames = []
    libraries = [library]

    if "neutron" in particles:
        if elements == ("all",):
            isotopes = ["all"]
        else:
            isotopes = sorted(
                {nuclide for element in elements for nuclide in natural_abundance[element]}
            )
        frames.append(
            quiet_call(
                identify_isotopes_to_download,
                libraries=libraries,
                isotopes=isotopes,
            )
        )

    if "photon" in particles:
        photon_elements = ["all"] if elements == ("all",) else list(elements)
        frames.append(
            quiet_call(
                identify_elements_to_download,
                libraries=libraries,
                elements=photon_elements,
            )
        )

    if sab:
        requested_sab = ["all"] if sab == ("all",) else list(sab)
        frames.append(
            quiet_call(
                identify_sabs_to_download,
                libraries=libraries,
                sabs=requested_sab,
            )
        )

    if not frames:
        raise SystemExit("No data categories were selected.")

    dataframe = pd.concat(frames, ignore_index=True)
    if len(dataframe) == 0:
        raise SystemExit(
            "No matching HDF5 files were found for the selected library and elements."
        )

    dataframe = dataframe.drop_duplicates(subset=["url"], keep="first")
    dataframe = dataframe.sort_values(by=["local_file"]).reset_index(drop=True)
    return dataframe


def build_plan(args: argparse.Namespace, modules: dict[str, object]) -> DownloadPlan:
    odd = modules["odd"]
    natural_abundance = modules["natural_abundance"]
    library = resolve_library(args.version, odd.LIB_OPTIONS)
    elements = normalize_elements(args.elements)
    validate_elements(elements, natural_abundance)

    particles = tuple(dict.fromkeys(args.particles))
    sab = tuple(args.sab or ())
    destination = (args.destination or default_destination(library)).expanduser()
    dataframe = build_dataframe(modules, library, elements, particles, sab)

    return DownloadPlan(
        library=library,
        elements=elements,
        particles=particles,
        sab=sab,
        destination=destination,
        dataframe=dataframe,
        selected_file_count=len(dataframe),
    )


def dataframe_rows(dataframe) -> list[dict[str, str]]:
    return [
        {"url": str(row["url"]), "local_file": str(row["local_file"])}
        for _, row in dataframe.iterrows()
    ]


def content_length(url: str, timeout: float = 8.0) -> int | None:
    request = Request(url, method="HEAD", headers={"User-Agent": "install_openmc_data/0.1"})
    try:
        with urlopen(request, timeout=timeout) as response:
            value = response.headers.get("Content-Length")
            return int(value) if value is not None else None
    except (HTTPError, URLError, TimeoutError, OSError, ValueError):
        return None


def estimate_size(plan: DownloadPlan, overwrite: bool, full_size_check: bool) -> SizeEstimate:
    rows = dataframe_rows(plan.dataframe)
    existing_bytes = 0
    already_present_count = 0
    to_download: list[dict[str, str]] = []

    for row in rows:
        target = plan.destination / row["local_file"]
        if target.is_file() and not overwrite:
            already_present_count += 1
            existing_bytes += target.stat().st_size
        else:
            to_download.append(row)

    if not to_download:
        return SizeEstimate(
            selected_count=len(rows),
            already_present_count=already_present_count,
            download_count=0,
            existing_bytes=existing_bytes,
            estimated_download_bytes=0,
            exact=True,
            sampled_count=0,
            known_sample_count=0,
        )

    if full_size_check or len(to_download) <= DEFAULT_SIZE_SAMPLE_LIMIT:
        sample = to_download
    else:
        sample = to_download[:DEFAULT_SIZE_SAMPLE_LIMIT]

    lengths: list[int] = []
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = {executor.submit(content_length, row["url"]): row for row in sample}
        for future in as_completed(futures):
            length = future.result()
            if length is not None:
                lengths.append(length)

    if not lengths:
        estimated_download_bytes = None
        exact = False
    elif len(sample) == len(to_download) and len(lengths) == len(sample):
        estimated_download_bytes = sum(lengths)
        exact = True
    else:
        average = sum(lengths) / len(lengths)
        estimated_download_bytes = int(average * len(to_download))
        exact = False

    return SizeEstimate(
        selected_count=len(rows),
        already_present_count=already_present_count,
        download_count=len(to_download),
        existing_bytes=existing_bytes,
        estimated_download_bytes=estimated_download_bytes,
        exact=exact,
        sampled_count=len(sample),
        known_sample_count=len(lengths),
    )


def format_bytes(value: int | None) -> str:
    if value is None:
        return "unknown"

    units = ("B", "KiB", "MiB", "GiB", "TiB")
    amount = float(value)
    for unit in units:
        if amount < 1024 or unit == units[-1]:
            if unit == "B":
                return f"{int(amount)} {unit}"
            return f"{amount:.1f} {unit}"
        amount /= 1024

    return f"{value} B"


def describe_elements(elements: tuple[str, ...]) -> str:
    return "all available" if elements == ("all",) else ", ".join(elements)


def print_plan(plan: DownloadPlan, estimate: SizeEstimate, set_env: bool) -> None:
    xml_path = plan.destination / "cross_sections.xml"
    approx_label = "" if estimate.exact else " approximately"

    print("\nOpenMC data install plan")
    print(f"  Library:            {plan.library}")
    print(f"  Elements:           {describe_elements(plan.elements)}")
    print(f"  Particles:          {', '.join(plan.particles)}")
    if plan.sab:
        print(f"  S(a,b):             {', '.join(plan.sab)}")
    print(f"  Destination:        {plan.destination}")
    print(f"  Cross sections XML: {xml_path}")
    print(f"  Files selected:     {estimate.selected_count}")
    print(f"  Already present:    {estimate.already_present_count}")
    print(f"  Files to download:  {estimate.download_count}")
    print(
        "  Download size:      "
        f"{format_bytes(estimate.estimated_download_bytes)}{approx_label}"
    )
    if not estimate.exact and estimate.sampled_count:
        print(
            "  Size check:         "
            f"{estimate.known_sample_count}/{estimate.sampled_count} sampled files reported sizes"
        )
    print(f"  Existing data size: {format_bytes(estimate.existing_bytes)}")
    print(f"  Configure env:      {'yes' if set_env else 'no'}")
    print()


def confirm() -> bool:
    response = input("Proceed with download and setup? Type Y to continue: ")
    return response.strip() == "Y"


def rebuild_cross_sections_xml(destination: Path, openmc_module) -> Path:
    h5_files = sorted(destination.glob("*.h5"))
    if not h5_files:
        raise SystemExit(f"No HDF5 files were found in {destination}")

    library = openmc_module.data.DataLibrary()
    skipped: list[tuple[Path, Exception]] = []
    for h5_file in h5_files:
        try:
            library.register_file(h5_file)
        except Exception as exc:  # pragma: no cover - depends on data file contents
            skipped.append((h5_file, exc))

    xml_path = destination / "cross_sections.xml"
    library.export_to_xml(xml_path)

    if skipped:
        print("\nWarning: some HDF5 files could not be registered:")
        for h5_file, exc in skipped:
            print(f"  {h5_file.name}: {exc}")

    return xml_path.resolve()


def sh_quote(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def configure_conda_environment(xml_path: Path) -> list[Path]:
    conda_prefix = os.environ.get("CONDA_PREFIX")
    if not conda_prefix:
        print(
            "No active conda environment was detected. Set this manually in your shell:\n"
            f"  OPENMC_CROSS_SECTIONS={xml_path}"
        )
        return []

    prefix = Path(conda_prefix)
    activate_dir = prefix / "etc" / "conda" / "activate.d"
    deactivate_dir = prefix / "etc" / "conda" / "deactivate.d"
    activate_dir.mkdir(parents=True, exist_ok=True)
    deactivate_dir.mkdir(parents=True, exist_ok=True)

    xml_text = str(xml_path)
    written = [
        activate_dir / "openmc_cross_sections.sh",
        deactivate_dir / "openmc_cross_sections.sh",
        activate_dir / "openmc_cross_sections.bat",
        deactivate_dir / "openmc_cross_sections.bat",
        activate_dir / "openmc_cross_sections.ps1",
        deactivate_dir / "openmc_cross_sections.ps1",
    ]

    written[0].write_text(
        "\n".join(
            [
                'if [ -n "${OPENMC_CROSS_SECTIONS+x}" ]; then',
                '  export _OPENMC_PREV_CROSS_SECTIONS="$OPENMC_CROSS_SECTIONS"',
                "fi",
                f"export OPENMC_CROSS_SECTIONS={sh_quote(xml_text)}",
                "",
            ]
        ),
        encoding="utf-8",
    )
    written[1].write_text(
        "\n".join(
            [
                'if [ -n "${_OPENMC_PREV_CROSS_SECTIONS+x}" ]; then',
                '  export OPENMC_CROSS_SECTIONS="$_OPENMC_PREV_CROSS_SECTIONS"',
                "  unset _OPENMC_PREV_CROSS_SECTIONS",
                "else",
                "  unset OPENMC_CROSS_SECTIONS",
                "fi",
                "",
            ]
        ),
        encoding="utf-8",
    )
    written[2].write_text(
        "\r\n".join(
            [
                '@if not "%OPENMC_CROSS_SECTIONS%"=="" set "_OPENMC_PREV_CROSS_SECTIONS=%OPENMC_CROSS_SECTIONS%"',
                f'@set "OPENMC_CROSS_SECTIONS={xml_text}"',
                "",
            ]
        ),
        encoding="utf-8",
    )
    written[3].write_text(
        "\r\n".join(
            [
                '@if not "%_OPENMC_PREV_CROSS_SECTIONS%"=="" (',
                '  @set "OPENMC_CROSS_SECTIONS=%_OPENMC_PREV_CROSS_SECTIONS%"',
                '  @set "_OPENMC_PREV_CROSS_SECTIONS="',
                ") else (",
                '  @set "OPENMC_CROSS_SECTIONS="',
                ")",
                "",
            ]
        ),
        encoding="utf-8",
    )
    written[4].write_text(
        "\n".join(
            [
                "if (Test-Path Env:OPENMC_CROSS_SECTIONS) {",
                "  $env:_OPENMC_PREV_CROSS_SECTIONS = $env:OPENMC_CROSS_SECTIONS",
                "}",
                f"$env:OPENMC_CROSS_SECTIONS = {ps_quote(xml_text)}",
                "",
            ]
        ),
        encoding="utf-8",
    )
    written[5].write_text(
        "\n".join(
            [
                "if (Test-Path Env:_OPENMC_PREV_CROSS_SECTIONS) {",
                "  $env:OPENMC_CROSS_SECTIONS = $env:_OPENMC_PREV_CROSS_SECTIONS",
                "  Remove-Item Env:_OPENMC_PREV_CROSS_SECTIONS -ErrorAction SilentlyContinue",
                "} else {",
                "  Remove-Item Env:OPENMC_CROSS_SECTIONS -ErrorAction SilentlyContinue",
                "}",
                "",
            ]
        ),
        encoding="utf-8",
    )

    return written


def install(plan: DownloadPlan, modules: dict[str, object], overwrite: bool,
            set_env: bool) -> Path:
    download_data_frame_of = modules["download_data_frame_of"]
    openmc_module = modules["openmc"]

    plan.destination.mkdir(parents=True, exist_ok=True)
    download_data_frame_of(
        dataframe=plan.dataframe,
        destination=plan.destination,
        overwrite=overwrite,
    )
    xml_path = rebuild_cross_sections_xml(plan.destination, openmc_module)
    print(f"\nWrote {xml_path}")

    if set_env:
        written = configure_conda_environment(xml_path)
        if written:
            print("Configured OPENMC_CROSS_SECTIONS for this conda environment.")
            print("Deactivate and reactivate the environment for the setting to appear.")

    return xml_path


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    modules = load_downloader_modules()
    plan = build_plan(args, modules)
    estimate = estimate_size(plan, args.overwrite, args.full_size_check)
    set_env = not args.no_set_env
    print_plan(plan, estimate, set_env)

    if args.dry_run:
        print("Dry run only; no files were downloaded.")
        return 0

    if not confirm():
        print("Aborted. No files were downloaded.")
        return 1

    install(plan, modules, args.overwrite, set_env)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
