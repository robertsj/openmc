# Windows OpenMC smoke test

This directory contains a tiny fixed-source smoke test for native Windows
`openmc.exe` builds. It is intended to prove that a Windows executable can:

- start from a normal command prompt,
- read a cross-section library,
- run transport,
- write `statepoint.2.h5`, and
- produce a finite flux tally.

The fixture uses an oxygen-only sphere with 50 source particles and 2 batches.
It deliberately does not vendor HDF5 nuclear data. Point the harness at a
Windows-readable `cross_sections.xml` that contains O16 data. The harness writes
that path into the staged `materials.xml`, so it does not rely on environment
variable propagation into the Windows process.

From WSL on Jeremy's workstation, the current local smoke command is:

```bash
python tools/windows_smoke/run_windows_smoke.py \
  --openmc-exe /mnt/c/Users/Jeremy/src/openmc-win/build-msvc-serial/bin/Release/openmc.exe \
  --cross-sections /mnt/c/Users/Jeremy/Downloads/openmc-smoke-test/xs/cross_sections.xml
```

The same command can be run without arguments on that workstation while the
default executable and cross-section paths exist.

For a packaged wheel or CI job, pass the installed `openmc.exe` path and the
test-data `cross_sections.xml` path explicitly. `OPENMC_WINDOWS_EXE` and
`OPENMC_WINDOWS_CROSS_SECTIONS` can also be used as defaults.

## Windows executable wheel

`build_windows_executable_wheel.py` builds from a temporary detached worktree,
stages a native Windows `openmc.exe` into `openmc/bin/openmc.exe`, creates a
`py3-none-win_amd64` wheel, and verifies that the wheel is platform-tagged and
contains the executable.

From WSL on Jeremy's workstation:

```bash
python tools/windows_smoke/build_windows_executable_wheel.py \
  --python /home/robertsj/miniforge3/envs/openmc/bin/python \
  --version 0.15.4.devNNN \
  --require-public-version
```

The explicit version is important for TestPyPI trials. The default
setuptools-scm version for an unreleased commit may include a local `+g...`
suffix; `--version` produces a public, unique version suitable for a package
index. Change the version before each upload attempt because package indexes do
not allow replacing an existing file for the same project version.

The checked wheel is copied to:

```text
dist/windows-executable/
```

Before uploading, run:

```bash
python -m twine check dist/windows-executable/*.whl
```

To upload to TestPyPI after logging in and creating an API token:

```bash
python -m twine upload --repository testpypi dist/windows-executable/*.whl
```

TestPyPI has a separate account and project namespace from PyPI. If the `openmc`
project name is not available to the uploader on TestPyPI, use the wheel file
directly or publish from an account that owns that TestPyPI project.

On another Windows machine, install from TestPyPI with PyPI enabled for
dependencies:

```powershell
py -m venv openmc-wheel-test
openmc-wheel-test\Scripts\python.exe -m pip install --upgrade pip
openmc-wheel-test\Scripts\python.exe -m pip install `
  --index-url https://test.pypi.org/simple/ `
  --extra-index-url https://pypi.org/simple/ `
  openmc==0.15.4.devNNN
```

## Python API smoke path

`run_windows_python_api_smoke.py` tests the first student-facing workflow:
Windows Python builds the model with the OpenMC Python API, exports XML, runs
the native Windows executable through `openmc.run(...)`, and verifies
the resulting statepoint.

On Jeremy's workstation:

```powershell
C:\Users\Jeremy\anaconda3\python.exe tools\windows_smoke\run_windows_python_api_smoke.py
```

This script intentionally uses `openmc.run(...)` rather than `Model.run(...)`.
The executable-only Windows build does not yet provide a working `openmc.lib`,
and `Model.run()` checks library initialization before taking the subprocess
path.

To test an installed wheel from a normal Windows command prompt, run the smoke
script from outside the source checkout and omit `--openmc-exe`. This verifies
that OpenMC's default executable discovery finds the `openmc.exe` bundled in
the Python package:

```batch
cd /d C:\Users\Jeremy\Downloads
C:\Users\Jeremy\Downloads\openmc-wheel-smoke-venv\Scripts\python.exe ^
  C:\Users\Jeremy\Downloads\openmc-wheel-python-api-smoke.py ^
  --work-dir C:\Users\Jeremy\Downloads\openmc-cmd-python-api-smoke-test
```

For executable-only Windows wheels, the supported Python-facing path is:

```python
model.export_to_xml(directory=work_dir)
openmc.run(cwd=work_dir)
```

If this limitation is surfaced as an exception later, use wording like:

```text
Model.run() requires a loadable OpenMC shared library through openmc.lib. This
Windows package only includes the OpenMC executable. Export the model to XML
and call openmc.run(cwd=...) to run the bundled openmc.exe.
```
