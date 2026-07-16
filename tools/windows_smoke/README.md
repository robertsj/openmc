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

## Python API smoke path

`run_windows_python_api_smoke.py` tests the first student-facing workflow:
Windows Python builds the model with the OpenMC Python API, exports XML, runs
the native Windows executable through `openmc.run(openmc_exec=...)`, and verifies
the resulting statepoint.

On Jeremy's workstation:

```powershell
C:\Users\Jeremy\anaconda3\python.exe tools\windows_smoke\run_windows_python_api_smoke.py
```

This script intentionally uses `openmc.run(...)` rather than `Model.run(...)`.
The executable-only Windows build does not yet provide a working `openmc.lib`,
and `Model.run()` checks library initialization before taking the subprocess
path.
