# Windows OpenMC restart memo

Paused on 2026-07-28. This memo preserves the state of the local Windows
OpenMC development path so it can be restarted after a few weeks away.

## Git state

Primary checkout:

```text
/home/robertsj/opt/openmc/source
```

Active branch:

```text
win-dll-python-api
```

Remotes:

```text
origin   https://github.com/openmc-dev/openmc.git
robertsj git@github.com:robertsj/openmc.git
```

The active branch tracks `robertsj/win-dll-python-api` and, before committing
this memo, was 11 commits ahead of that remote branch. These 11 development
commits are local-only unless they have been pushed after this memo was written:

```text
9967c0b26 Use distinct HDF5 files in mesh unit tests
2993de419 Fix mesh unit test HDF5 cleanup
6b1cfca83 Export model globals needed by Windows C++ tests
a6ed1ce0d Use static MSVC runtime for Windows wheel builds
3012c2b3e Bundle Windows shared library in smoke wheel
0cf7e50e2 Allow Model.run without loadable C API
b73fe061c Add Windows executable wheel builder
0f85e2c9c Document Windows wheel smoke path
4abfb3a83 Use Python-agnostic tag for bundled executable wheels
8da999a13 Resolve bundled OpenMC executable
e1768e4bb Add Windows smoke harness
```

Remote tracking branch at pause time:

```text
robertsj/win-dll-python-api -> d1c1d2a48 Mark wheels with bundled library as platform wheels
```

Upstream base observed nearby:

```text
origin/develop -> e783e0147 Add chain parameter to Material.get_activity for half-life data (#3957)
```

Untracked paths existed and were not touched while writing this memo:

```text
tools/deploy/
vendor/xtensor/
vendor/xtl/
```

Before restarting, run:

```bash
git -C /home/robertsj/opt/openmc/source status --short --branch
git -C /home/robertsj/opt/openmc/source log --oneline --decorate --graph --max-count=20
git -C /home/robertsj/opt/openmc/source remote -v
```

## Local and Windows paths

WSL/Linux OpenMC checkout:

```text
/home/robertsj/opt/openmc/source
```

Windows executable-only source/build tree from the first milestone:

```text
C:\Users\Jeremy\src\openmc-win
C:\Users\Jeremy\src\openmc-win\build-msvc-serial
```

Windows DLL source/build tree for the current path:

```text
C:\Users\Jeremy\src\openmc-win-dll
C:\Users\Jeremy\src\openmc-win-dll\build-msvc-serial-dll
C:\Users\Jeremy\src\openmc-win-dll\build-msvc-staticcrt-dll
C:\Users\Jeremy\src\openmc-win-dll\build-msvc-serial-dll-tests
```

Current useful native binaries:

```text
C:\Users\Jeremy\src\openmc-win-dll\build-msvc-serial-dll\bin\Release\openmc.exe
C:\Users\Jeremy\src\openmc-win-dll\build-msvc-serial-dll\bin\Release\libopenmc.dll
C:\Users\Jeremy\src\openmc-win-dll\build-msvc-staticcrt-dll\bin\Release\openmc.exe
C:\Users\Jeremy\src\openmc-win-dll\build-msvc-staticcrt-dll\bin\Release\libopenmc.dll
```

The C++ unit-test build also produced all nine Release test executables in:

```text
C:\Users\Jeremy\src\openmc-win-dll\build-msvc-serial-dll-tests\bin\Release
```

At pause time, Windows `cmd.exe` did not have `git` on `PATH`, and no standard
Git for Windows install was found under Program Files or
`AppData\Local\Programs\Git`. WSL git was used for Windows-side clones.

Windows Python:

```text
C:\Users\Jeremy\anaconda3\python.exe
```

The `py` launcher was not installed/on `PATH`.

## Nuclear data

WSL data:

```text
/home/robertsj/opt/openmc/data/endfb-viii.1-hdf5/cross_sections.xml
```

Windows-local data:

```text
C:\Users\Jeremy\OpenMCData\endfb-viii.1-hdf5\cross_sections.xml
```

Both source and destination had 769 files at pause time. The
`cross_sections.xml` SHA-256 matched on WSL and Windows-local copies:

```text
b8ffb6104a946bf951dc0f3b9a1f57a60f7f57c4b308cd66df4fd3dd4bc557ce
```

Important: native Windows OpenMC/HDF5 could see the WSL UNC path
`\\wsl.localhost\Ubuntu\home\robertsj\opt\openmc\data\endfb-viii.1-hdf5\cross_sections.xml`,
but failed to open nuclide HDF5 files through the UNC share because of HDF5
file-locking errors. Setting `HDF5_USE_FILE_LOCKING=FALSE` or `0` did not fix
it. Use the Windows-local data copy for real Windows runs.

The practical Windows data-copy command was:

```powershell
robocopy "\\wsl.localhost\Ubuntu\home\robertsj\opt\openmc\data\endfb-viii.1-hdf5" "$HOME\OpenMCData\endfb-viii.1-hdf5" /E /MT:16
```

Then set:

```powershell
$env:OPENMC_CROSS_SECTIONS = "$HOME\OpenMCData\endfb-viii.1-hdf5\cross_sections.xml"
```

## What was built and verified

The development started with a least-invasive Windows goal: build a native
Windows serial executable with MSVC, static HDF5 from vcpkg, no OpenMP, no MPI,
no DAGMC, and no libMesh. Then let Python generate XML and launch the native
executable by subprocess.

The first native Windows smoke used:

```text
C:\Users\Jeremy\src\openmc-win\build-msvc-serial\bin\Release\openmc.exe
```

It ran a tiny fixed-source O16 sphere case with 50 particles and 2 batches,
using self-contained test data under:

```text
C:\Users\Jeremy\Downloads\openmc-smoke-test
```

Known smoke result:

```text
run_mode = fixed source
n_batches = 2
n_particles = 50
tally 1 flux mean = 5.234736874529174
tally 1 flux std dev = 0.018113921492440926
leakage fraction = 0.97000 +/- 0.01000
```

Durable smoke harnesses were added under this directory:

```text
tools/windows_smoke/run_windows_smoke.py
tools/windows_smoke/run_windows_python_api_smoke.py
tools/windows_smoke/build_windows_executable_wheel.py
tools/windows_smoke/fixture/
```

The Python-facing milestone was:

```python
sp_path = model.run(cwd=work_dir)
```

or, for lower-level subprocess checks:

```python
model.export_to_xml(directory=work_dir)
openmc.run(cwd=work_dir)
```

`openmc.run(...)` and uninitialized `Model.run(...)` now use packaged
executable discovery on Windows when no explicit `openmc_exec` is provided.

## Wheel artifacts

Wheel output directory in the WSL checkout:

```text
/home/robertsj/opt/openmc/source/dist/windows-executable
```

Windows copies:

```text
C:\Users\Jeremy\Downloads\openmc-0.15.4.dev210+g4abfb3a83-py3-none-win_amd64.whl
C:\Users\Jeremy\Downloads\openmc-0.15.4.dev212-py3-none-win_amd64.whl
C:\Users\Jeremy\Downloads\openmc-0.15.4.dev213-py3-none-win_amd64.whl
C:\Users\Jeremy\Downloads\openmc-0.15.4.dev214-py3-none-win_amd64.whl
C:\Users\Jeremy\Downloads\openmc-0.15.4.dev215-py3-none-win_amd64.whl
```

The most recent wheel at pause time is:

```text
openmc-0.15.4.dev215-py3-none-win_amd64.whl
```

Earlier useful checkpoints:

```text
dev212: executable-only wheel, TestPyPI-shaped candidate, subprocess smoke passed.
dev213: Model.run executable fallback passed in clean Windows venv.
dev214: first rebuilt wheel with bundled libopenmc.dll; openmc.lib loaded and O16 C API smoke passed.
dev215: static MSVC runtime change; bundled openmc.lib smoke passed after rebuild.
```

The rebuilt `dev214` wheel SHA-256 was:

```text
076fd687ca95908cfd4ea386641a78ac1943cbcaa1a0e4fd729798c3e270b014
```

The user reported the rebuilt `dev214` wheel appeared to work for a depletion
case progressing through multiple statepoints after reinstalling with:

```powershell
& "$HOME\openmc-wheel-test\Scripts\python.exe" -m pip install --force-reinstall "$HOME\Downloads\openmc-0.15.4.dev214-py3-none-win_amd64.whl"
```

For Windows wheel testing, TestPyPI is not needed yet. Direct wheel install is
enough for external-machine validation. If a TestPyPI project name is needed
later, `openmc-windows-preview` was the preferred temporary name.

## Main source changes

Windows executable discovery:

```text
openmc/executable.py
openmc/executor.py
```

When `openmc_exec` is omitted or left as `"openmc"` on Windows,
`find_openmc_executable()` prefers:

```text
openmc/bin/openmc.exe
```

inside the installed Python package.

Python packaging:

```text
pyproject.toml
setup.py
```

Packaging now includes native artifacts when staged in the source tree:

```text
openmc/bin/openmc.exe
openmc/lib/libopenmc.dll
```

Wheels containing native artifacts are tagged as Windows platform wheels:

```text
py3-none-win_amd64
```

`Model.run()` fallback:

```text
openmc/model/model.py
tests/unit_tests/test_model.py
```

`Model.is_initialized` now catches both `ImportError` and `OSError`. This lets
executable-only Windows wheels fall back to subprocess execution when importing
`openmc.lib` fails because the C API DLL is missing or unloadable.

Windows shared library loading:

```text
openmc/lib/__init__.py
include/openmc/export.h
```

On Windows, `openmc.lib` adds its package DLL directory with
`os.add_dll_directory(...)` before loading `libopenmc.dll`.

Export/import macro:

```text
OPENMC_API
```

`OPENMC_API` expands to `__declspec(dllexport)` for the DLL build,
`__declspec(dllimport)` for Windows DLL consumers, and nothing off Windows.

CMake:

```text
CMakeLists.txt
```

Relevant changes:

- MSVC defaults `CMAKE_MSVC_RUNTIME_LIBRARY` to
  `MultiThreaded$<$<CONFIG:Debug>:Debug>` when the user has not set it.
- MSVC prefers static HDF5 so `libopenmc.dll` can load from Python without
  separately finding HDF5 DLLs.
- `libopenmc` is explicitly built as a shared library.
- MSVC sets `WINDOWS_EXPORT_ALL_SYMBOLS` and defines `OPENMC_DLL_EXPORTS`.
- Off Windows, `OPENMC_API` expands to nothing and Linux still builds
  `lib/libopenmc.so` and `bin/openmc`.

Exported globals needed by Python `ctypes.in_dll()` and C++ tests include
settings/simulation constants plus model containers such as:

```text
openmc::model::meshes
openmc::model::mesh_map
openmc::model::surfaces
openmc::model::surface_map
openmc::model::filter_map
```

The latest two commits modified:

```text
tests/cpp_unit_tests/test_mesh.cpp
```

They address HDF5 cleanup/file reuse problems in mesh unit tests.

## Build configuration observed

The useful Windows builds used Visual Studio generator:

```text
Visual Studio 18 2026
```

Common options observed in CMake caches:

```text
OPENMC_USE_OPENMP=OFF
OPENMC_USE_MPI=OFF
OPENMC_USE_DAGMC=OFF
OPENMC_USE_LIBMESH=OFF
OPENMC_BUILD_TESTS=OFF for smoke/library builds
OPENMC_BUILD_TESTS=ON for the C++ unit-test probe
CMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded$<$<CONFIG:Debug>:Debug>
```

Representative Windows configure/build commands to reconstruct from a Developer
PowerShell or equivalent environment:

```powershell
cmake -S C:\Users\Jeremy\src\openmc-win-dll `
  -B C:\Users\Jeremy\src\openmc-win-dll\build-msvc-serial-dll `
  -G "Visual Studio 18 2026" `
  -A x64 `
  -DOPENMC_USE_OPENMP=OFF `
  -DOPENMC_USE_MPI=OFF `
  -DOPENMC_USE_DAGMC=OFF `
  -DOPENMC_USE_LIBMESH=OFF `
  -DOPENMC_BUILD_TESTS=OFF `
  -DCMAKE_BUILD_TYPE=Release

cmake --build C:\Users\Jeremy\src\openmc-win-dll\build-msvc-serial-dll `
  --config Release
```

Representative C++ test build:

```powershell
cmake -S C:\Users\Jeremy\src\openmc-win-dll `
  -B C:\Users\Jeremy\src\openmc-win-dll\build-msvc-serial-dll-tests `
  -G "Visual Studio 18 2026" `
  -A x64 `
  -DOPENMC_USE_OPENMP=OFF `
  -DOPENMC_USE_MPI=OFF `
  -DOPENMC_USE_DAGMC=OFF `
  -DOPENMC_USE_LIBMESH=OFF `
  -DOPENMC_BUILD_TESTS=ON `
  -DCMAKE_BUILD_TYPE=RelWithDebInfo

cmake --build C:\Users\Jeremy\src\openmc-win-dll\build-msvc-serial-dll-tests `
  --config Release
```

Representative wheel build from WSL:

```bash
/home/robertsj/miniforge3/envs/openmc/bin/python \
  tools/windows_smoke/build_windows_executable_wheel.py \
  --openmc-exe /mnt/c/Users/Jeremy/src/openmc-win-dll/build-msvc-serial-dll/bin/Release/openmc.exe \
  --libopenmc-dll /mnt/c/Users/Jeremy/src/openmc-win-dll/build-msvc-serial-dll/bin/Release/libopenmc.dll \
  --python /home/robertsj/miniforge3/envs/openmc/bin/python \
  --version 0.15.4.devNNN \
  --require-public-version
```

Use a new public version for each index upload or external test candidate.
Package indexes do not allow replacing a file for the same project version.

Run metadata checks with:

```bash
/home/robertsj/miniforge3/envs/openmc/bin/python -m twine check dist/windows-executable/*.whl
```

`twine` was installed in the WSL `openmc` conda environment. Checks passed for
the candidate wheels with only the existing warnings about missing
`long_description` and `long_description_content_type`.

## Windows smoke commands

From WSL, native executable smoke:

```bash
/home/robertsj/miniforge3/envs/openmc/bin/python \
  tools/windows_smoke/run_windows_smoke.py \
  --openmc-exe /mnt/c/Users/Jeremy/src/openmc-win-dll/build-msvc-serial-dll/bin/Release/openmc.exe \
  --cross-sections /mnt/c/Users/Jeremy/OpenMCData/endfb-viii.1-hdf5/cross_sections.xml
```

From Windows, after installing a wheel in a venv:

```powershell
& "$HOME\openmc-wheel-test\Scripts\python.exe" -m pip install --force-reinstall "$HOME\Downloads\openmc-0.15.4.dev215-py3-none-win_amd64.whl"
$env:OPENMC_CROSS_SECTIONS = "$HOME\OpenMCData\endfb-viii.1-hdf5\cross_sections.xml"
```

PowerShell venv executables should be invoked as either:

```powershell
& ".\openmc-wheel-test\Scripts\python.exe"
.\openmc-wheel-test\Scripts\python.exe
```

If activation is needed:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

For notebook-style `xfnrp` work, Jupyter can be launched without activation by
installing `jupyterlab ipykernel` into the wheel-test venv, then running from:

```text
C:\Users\Jeremy\Documents\xfnrp
```

with:

```powershell
..\..\openmc-wheel-test\Scripts\python.exe -m jupyter lab
```

The `xfnrp` Windows clone was made from:

```text
/home/robertsj/Classes/xfnrp
```

to:

```text
C:\Users\Jeremy\Documents\xfnrp
```

Its origin was reset to:

```text
git@github.com:robertsj/xfnrp.git
```

and the clone was at commit:

```text
4683f3d1b378950cd925018e887b802c2730e43c
```

## Validation status

Verified good:

- Native Windows executable smoke passed.
- Python API can build/export the O16 model and run native Windows OpenMC by
  subprocess.
- Packaged executable discovery works from outside the source tree.
- `Model.run(cwd=...)` fallback works for executable-only wheels when
  `openmc.lib` is unavailable.
- `openmc.lib` loaded from bundled `libopenmc.dll` in a clean Windows venv.
- `openmc.lib.init()`, `openmc.lib.run()`, and `openmc.lib.finalize()` worked
  for the O16 fixed-source smoke.
- User-reported `dev214` depletion case progressed through multiple
  statepoints.
- Linux configure/build still produced `lib/libopenmc.so` and `bin/openmc`
  after the Windows DLL changes.
- Focused Linux `Model.run()` fallback unit test passed.
- Linux `openmc.lib` C API O16 smoke initialized, ran, finalized, and wrote a
  statepoint.
- Linux `Model.run()` subprocess smoke passed.
- Windows C++ unit-test executables linked after exporting additional model
  globals.

Not yet verified:

- Full Windows CTest runtime. The executables built, but running them was
  blocked by Windows Application Control policy:

```text
0xc0e90002
PowerShell: "An Application Control policy has blocked this file"
```

- Full Windows regression parity.
- Broad depletion coverage beyond the user-reported case.
- Notebooks or scripts that call advanced `openmc.lib` entry points such as
  `next_batch()` and `source_bank()`.
- CI behavior for a Windows job.

Likely CI expectation at pause time:

- Existing Linux-only OpenMC CI should probably stay green.
- A small Windows build/import/smoke CI job is plausible.
- Full Windows regression parity remains the hard part. Prior PR #2919 hit
  test portability, CI HDF5 discovery, path/line-ending, plot/source-dlopen,
  and other issues. Issue #3820 documents compiler/math-library output
  divergence.

## Strategic boundary

This branch has moved beyond an executable-only bridge. The useful bridge is
still there, but the stronger current direction is:

1. Keep the executable subprocess path working for simple student-facing
   notebooks.
2. Package `openmc.exe` and `libopenmc.dll` together in Windows wheels.
3. Make `openmc.lib` usable enough for depletion and runtime-control workflows.
4. Add the smallest possible Windows CI smoke before attempting broad test
   parity.

Do not assume the Windows port is done just because the O16 and one depletion
path work. Treat it as a promising preview wheel plus a real shared-library
prototype.

## Suggested restart checklist

1. Re-check `git status`, remotes, and whether the 11 local commits were pushed.
2. Decide whether to push `win-dll-python-api` to `robertsj/openmc.git` before
   doing more local work. Pushing is external and was not done while writing this
   memo.
3. Rebase or merge current `origin/develop` if upstream has moved
   significantly.
4. Rebuild the Windows DLL/exe from the current branch.
5. Build a fresh wheel with a new public version, probably `0.15.4.dev216` or
   later.
6. Install it into a clean Windows venv from outside the source tree.
7. Run the O16 executable smoke and the Python API smoke against the
   Windows-local ENDF/B-VIII.1 data.
8. Re-run a depletion smoke similar to the user-reported successful `dev214`
   case.
9. Resolve the Windows Application Control block or move the test executables to
   an allowed location, then run CTest.
10. If preparing a PR, split or at least narrate the work as:
    executable discovery/package-data, Windows DLL/export/CMake changes, smoke
    tooling, and C++ test portability fixes.

## Practical PR notes

The branch touches these tracked files relative to `robertsj/win-dll-python-api`:

```text
CMakeLists.txt
include/openmc/mesh.h
include/openmc/surface.h
include/openmc/tallies/filter.h
openmc/executable.py
openmc/executor.py
openmc/model/model.py
pyproject.toml
setup.py
tests/cpp_unit_tests/test_mesh.cpp
tests/unit_tests/test_model.py
tools/windows_smoke/README.md
tools/windows_smoke/build_windows_executable_wheel.py
tools/windows_smoke/fixture/geometry.xml
tools/windows_smoke/fixture/materials.xml
tools/windows_smoke/fixture/settings.xml
tools/windows_smoke/fixture/tallies.xml
tools/windows_smoke/run_windows_python_api_smoke.py
tools/windows_smoke/run_windows_smoke.py
```

Possible review sensitivities:

- `WINDOWS_EXPORT_ALL_SYMBOLS` is convenient but broad. The explicit
  `OPENMC_API` globals remain important for Python `ctypes.in_dll()`.
- Static MSVC runtime default is MSVC-only and overrideable, but reviewers may
  want justification because it changes the Windows default.
- Static HDF5 preference is MSVC-only and intended to make Python DLL loading
  simpler.
- `Model.is_initialized` catching `OSError` is what makes executable-only
  wheels degrade gracefully.
- The bundled executable resolver only changes default discovery on Windows
  when the caller has not provided an explicit `openmc_exec`.
- The smoke harness intentionally does not vendor the O16 HDF5 file.
