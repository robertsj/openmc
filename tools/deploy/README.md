# OpenMC Deployment Helpers

This directory is a local staging area for wheel-deployment helpers. It is kept
outside the OpenMC package so it can be dropped before an upstream merge.

## Install Selected Data

From an Anaconda Prompt after installing the OpenMC wheel:

```bat
cd path\to\openmc\tools\deploy
python -m pip install -r requirements.txt
python install_openmc_data --elements=H,O,U --version=endf7.1
```

The installer prints the selected library, destination, number of files, and an
estimated download size before it downloads anything. The user must type `Y` to
continue.

If `--elements` is omitted, or if `--elements=all` is used, the installer selects
all available neutron data for the requested ENDF/B library. The default version
is the newest ENDF/B library exposed by `openmc_data_downloader`.

By default, data is stored under:

```text
~/openmc-data/<library-name>/
```

The generated `cross_sections.xml` is rebuilt from all HDF5 files in that
directory, so later runs can add more elements to the same library directory.

When run inside a conda environment, the installer writes conda activation
scripts that set `OPENMC_CROSS_SECTIONS` to the generated XML file. Deactivate
and reactivate the environment after the installer finishes.

Useful examples:

```bat
python install_openmc_data --elements=H,O,U --version=endf7.1
python install_openmc_data --elements=H,O,U --version=endf8.0
python install_openmc_data --elements=all --version=latest
python install_openmc_data --elements=H,O --sab c_H_in_H2O --version=endf8.0
python install_openmc_data --elements=H,O,U --destination C:\openmc-data\course
```

Use `--dry-run` to preview the plan without downloading.
