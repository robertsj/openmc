from pathlib import Path

from setuptools import setup
from wheel.bdist_wheel import bdist_wheel


class BinaryDistributionWheel(bdist_wheel):
    def finalize_options(self):
        super().finalize_options()
        package_dir = Path(__file__).parent / "openmc"
        lib_dir = package_dir / "lib"
        bin_dir = package_dir / "bin"
        if any(lib_dir.glob("libopenmc.*")) or any(bin_dir.glob("openmc*")):
            self.root_is_pure = False

    def get_tag(self):
        python, abi, plat = super().get_tag()
        if not self.root_is_pure:
            python, abi = "py3", "none"
        return python, abi, plat


setup(cmdclass={"bdist_wheel": BinaryDistributionWheel})
