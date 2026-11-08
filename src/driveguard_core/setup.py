from glob import glob

from setuptools import find_packages, setup

package_name = "driveguard_core"

setup(
    name=package_name,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    package_data={package_name: ["result.schema.json"]},
    entry_points={"console_scripts": ["driveguard=driveguard_core.cli:main"]},
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        ("share/" + package_name + "/scenarios", glob("scenarios/*.yaml")),
        ("share/" + package_name + "/fixtures", glob("fixtures/*.json")),
        ("share/" + package_name + "/launch", glob("launch/*.launch.py")),
    ],
    python_requires=">=3.10",
    install_requires=["setuptools", "PyYAML>=6,<7"],
    zip_safe=True,
    maintainer="DriveGuard Team",
    maintainer_email="driveguard@example.com",
    description="Stack-neutral scenario contracts and validation for DriveGuard.",
    license="Apache-2.0",
)
