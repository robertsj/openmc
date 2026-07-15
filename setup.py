from pathlib import Path

from setuptools import setup
from wheel.bdist_wheel import bdist_wheel


class BinaryDistributionWheel(bdist_wheel):
    def finalize_options(self):
        super().finalize_options()
        lib_dir = Path(__file__).parent / "openmc" / "lib"
        if any(lib_dir.glob("libopenmc.*")):
            self.root_is_pure = False


setup(cmdclass={"bdist_wheel": BinaryDistributionWheel})
