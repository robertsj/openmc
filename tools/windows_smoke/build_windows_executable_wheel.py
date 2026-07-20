#!/usr/bin/env python3
"""Build and check a Windows wheel that bundles native Windows artifacts."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile


SOURCE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OPENMC_EXE = Path(
    os.environ.get(
        "OPENMC_WINDOWS_EXE",
        "/mnt/c/Users/Jeremy/src/openmc-win/build-msvc-serial/bin/Release/openmc.exe",
    )
)
DEFAULT_LIBOPENMC_DLL = os.environ.get("OPENMC_WINDOWS_LIBOPENMC")
DEFAULT_OUT_DIR = SOURCE_ROOT / "dist" / "windows-executable"


def run(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    printable = " ".join(command)
    print(f"+ {printable}")
    return subprocess.run(command, cwd=cwd, env=env, text=True, check=True)


def git_output(args: list[str]) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=SOURCE_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=True,
    )
    return completed.stdout.strip()


def require_clean_tracked_tree() -> None:
    status = git_output(["status", "--porcelain", "--untracked-files=no"])
    if status:
        raise SystemExit(
            "Refusing to build from a tracked-dirty tree. Commit or stash "
            "tracked changes first, or pass --allow-tracked-dirty."
        )


def require_build_modules(python: Path) -> None:
    try:
        subprocess.run(
            [
                str(python),
                "-c",
                "import setuptools_scm, wheel",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
        )
    except subprocess.CalledProcessError as exc:
        raise SystemExit(
            "The build Python needs setuptools-scm and wheel installed. "
            f"Install them into {python} and retry."
        ) from exc


def add_detached_worktree(build_tree: Path) -> None:
    run(
        ["git", "worktree", "add", "--detach", str(build_tree), "HEAD"],
        cwd=SOURCE_ROOT,
    )


def remove_worktree(build_tree: Path) -> None:
    run(["git", "worktree", "remove", "--force", str(build_tree)], cwd=SOURCE_ROOT)


def copy_executable(openmc_exe: Path, build_tree: Path) -> Path:
    bundled_exe = build_tree / "openmc" / "bin" / "openmc.exe"
    bundled_exe.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(openmc_exe, bundled_exe)
    return bundled_exe


def copy_shared_library(libopenmc_dll: Path, build_tree: Path) -> Path:
    bundled_dll = build_tree / "openmc" / "lib" / "libopenmc.dll"
    bundled_dll.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(libopenmc_dll, bundled_dll)
    return bundled_dll


def build_wheel(
    *,
    build_tree: Path,
    python: Path,
    plat_name: str,
    version: str | None,
) -> Path:
    dist_dir = build_tree / "dist"
    env = os.environ.copy()
    if version is not None:
        env["SETUPTOOLS_SCM_PRETEND_VERSION"] = version

    run(
        [
            str(python),
            "setup.py",
            "bdist_wheel",
            "--plat-name",
            plat_name,
            "--dist-dir",
            str(dist_dir),
        ],
        cwd=build_tree,
        env=env,
    )

    wheels = sorted(dist_dir.glob("*.whl"))
    if len(wheels) != 1:
        found = ", ".join(path.name for path in wheels) or "none"
        raise SystemExit(f"Expected exactly one wheel in {dist_dir}; found {found}")
    return wheels[0]


def read_member_text(wheel: zipfile.ZipFile, suffix: str) -> str:
    matches = [name for name in wheel.namelist() if name.endswith(suffix)]
    if len(matches) != 1:
        found = ", ".join(matches) or "none"
        raise SystemExit(f"Expected one *{suffix} member; found {found}")
    with wheel.open(matches[0]) as member:
        return member.read().decode()


def metadata_value(metadata: str, key: str) -> str:
    prefix = f"{key}: "
    for line in metadata.splitlines():
        if line.startswith(prefix):
            return line[len(prefix) :].strip()
    raise SystemExit(f"Wheel metadata is missing {key!r}")


def check_wheel(
    wheel_path: Path,
    *,
    plat_name: str,
    require_public_version: bool,
    require_libopenmc_dll: bool,
) -> str:
    expected_tag = f"py3-none-{plat_name}"
    with zipfile.ZipFile(wheel_path) as wheel:
        names = wheel.namelist()
        exe_members = [
            name
            for name in names
            if name == "openmc/bin/openmc.exe"
            or name.endswith("/openmc/bin/openmc.exe")
        ]
        if len(exe_members) != 1:
            found = ", ".join(exe_members) or "none"
            raise SystemExit(f"Expected one bundled openmc.exe; found {found}")

        info = wheel.getinfo(exe_members[0])
        if info.file_size <= 0:
            raise SystemExit(f"Bundled executable is empty: {exe_members[0]}")

        dll_members = [
            name
            for name in names
            if name == "openmc/lib/libopenmc.dll"
            or name.endswith("/openmc/lib/libopenmc.dll")
        ]
        if require_libopenmc_dll:
            if len(dll_members) != 1:
                found = ", ".join(dll_members) or "none"
                raise SystemExit(f"Expected one bundled libopenmc.dll; found {found}")

            dll_info = wheel.getinfo(dll_members[0])
            if dll_info.file_size <= 0:
                raise SystemExit(f"Bundled shared library is empty: {dll_members[0]}")
        else:
            dll_info = None

        wheel_metadata = read_member_text(wheel, ".dist-info/WHEEL")
        if "Root-Is-Purelib: false" not in wheel_metadata:
            raise SystemExit("Wheel is not marked as a platform wheel.")
        if f"Tag: {expected_tag}" not in wheel_metadata:
            raise SystemExit(f"Wheel does not contain expected tag {expected_tag}.")

        package_metadata = read_member_text(wheel, ".dist-info/METADATA")
        version = metadata_value(package_metadata, "Version")
        name = metadata_value(package_metadata, "Name")

    if name != "openmc":
        raise SystemExit(f"Expected package name 'openmc'; found {name!r}")
    if require_public_version and "+" in version:
        raise SystemExit(
            f"Version {version!r} contains a local '+...' segment; choose an "
            "explicit --version before uploading to TestPyPI."
        )

    print(f"Verified wheel: {wheel_path.name}")
    print(f"  package: {name} {version}")
    print(f"  tag: {expected_tag}")
    print(f"  executable: {exe_members[0]} ({info.file_size} bytes)")
    if dll_info is not None:
        print(f"  shared library: {dll_members[0]} ({dll_info.file_size} bytes)")
    return version


def copy_wheel(wheel_path: Path, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / wheel_path.name
    shutil.copy2(wheel_path, target)
    print(f"Copied wheel to {target}")
    return target


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--openmc-exe",
        type=Path,
        default=DEFAULT_OPENMC_EXE,
        help="Native Windows openmc.exe to bundle.",
    )
    parser.add_argument(
        "--libopenmc-dll",
        type=Path,
        default=Path(DEFAULT_LIBOPENMC_DLL) if DEFAULT_LIBOPENMC_DLL else None,
        help=(
            "Native Windows libopenmc.dll to bundle. If omitted, the wheel "
            "contains only the executable bundle."
        ),
    )
    parser.add_argument(
        "--python",
        type=Path,
        default=Path(sys.executable),
        help="Python interpreter used to build the wheel.",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Directory where the checked wheel is copied.",
    )
    parser.add_argument(
        "--plat-name",
        default="win_amd64",
        help="Wheel platform tag passed to bdist_wheel.",
    )
    parser.add_argument(
        "--version",
        help=(
            "Explicit package version for setuptools-scm. Use this for "
            "TestPyPI candidates so the version is public and unique."
        ),
    )
    parser.add_argument(
        "--require-public-version",
        action="store_true",
        help="Reject local versions containing '+', useful before TestPyPI.",
    )
    parser.add_argument(
        "--allow-tracked-dirty",
        action="store_true",
        help="Build HEAD even when tracked files in the source tree are dirty.",
    )
    parser.add_argument(
        "--keep-worktree",
        action="store_true",
        help="Keep the temporary detached worktree after the build.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    openmc_exe = args.openmc_exe.expanduser()
    libopenmc_dll = args.libopenmc_dll.expanduser() if args.libopenmc_dll else None
    python = args.python.expanduser()
    out_dir = args.out_dir.expanduser()

    if not openmc_exe.exists():
        raise SystemExit(f"OpenMC executable does not exist: {openmc_exe}")
    if libopenmc_dll is not None and not libopenmc_dll.exists():
        raise SystemExit(f"OpenMC shared library does not exist: {libopenmc_dll}")
    if not python.exists():
        raise SystemExit(f"Build Python does not exist: {python}")
    if not args.allow_tracked_dirty:
        require_clean_tracked_tree()
    require_build_modules(python)

    build_tree = Path(tempfile.mkdtemp(prefix="openmc-win-wheel-"))
    worktree_added = False
    try:
        add_detached_worktree(build_tree)
        worktree_added = True
        bundled_exe = copy_executable(openmc_exe, build_tree)
        print(f"Bundled executable staged at {bundled_exe}")
        if libopenmc_dll is not None:
            bundled_dll = copy_shared_library(libopenmc_dll, build_tree)
            print(f"Bundled shared library staged at {bundled_dll}")

        wheel_path = build_wheel(
            build_tree=build_tree,
            python=python,
            plat_name=args.plat_name,
            version=args.version,
        )
        check_wheel(
            wheel_path,
            plat_name=args.plat_name,
            require_public_version=args.require_public_version,
            require_libopenmc_dll=libopenmc_dll is not None,
        )
        copy_wheel(wheel_path, out_dir)
    finally:
        if worktree_added and not args.keep_worktree:
            remove_worktree(build_tree)
        elif not worktree_added:
            shutil.rmtree(build_tree)
        elif args.keep_worktree:
            print(f"Kept build worktree: {build_tree}")


if __name__ == "__main__":
    main()
