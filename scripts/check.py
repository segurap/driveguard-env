"""Run offline checks, including a wheel install outside the source tree."""

from pathlib import Path
import os
import subprocess
import sys
import tempfile
import venv

import yaml


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "driveguard_core"


def run(*args: str, cwd: Path = ROOT, env: dict | None = None) -> None:
    print("+", " ".join(map(str, args)), flush=True)
    subprocess.run(args, cwd=cwd, env=env, check=True)


def main() -> None:
    run(sys.executable, "-m", "ruff", "check", ".")
    run(sys.executable, "-m", "pytest", "-q")
    with tempfile.TemporaryDirectory(prefix="driveguard-check-") as temporary:
        work = Path(temporary)
        wheels = work / "wheels"
        run(sys.executable, "-m", "build", "--wheel", "--no-isolation",
            "--outdir", str(wheels), str(PACKAGE))
        wheel = next(wheels.glob("driveguard_core-*.whl"))
        isolated = work / "venv"
        # Reuse installed dependencies so this verification does not need network access.
        # The package itself must come from the wheel, never an editable/source import.
        venv.EnvBuilder(with_pip=True, system_site_packages=True).create(isolated)
        python = isolated / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        clean_env = dict(os.environ)
        clean_env.pop("PYTHONPATH", None)
        run(str(python), "-m", "pip", "install", "--no-deps", "--no-index", str(wheel),
            cwd=work, env=clean_env)
        smoke = """
import sys
from pathlib import Path
# Reuse only dependency lookup from the development environment, after wheel site-packages.
sys.path.append(sys.argv[1])
from driveguard_core import scenario
from driveguard_core.scenario import load_scenario
prefix = Path(sys.prefix).resolve()
assert Path(scenario.__file__).resolve().is_relative_to(prefix), scenario.__file__
share = prefix / 'share' / 'driveguard_core'
assert (share / 'package.xml').is_file()
assert (prefix / 'share/ament_index/resource_index/packages/driveguard_core').is_file()
parsed = load_scenario(share / 'scenarios/shinjuku_baseline.yaml')
assert parsed.scenario_id == 'shinjuku_baseline_01'
print('Installed wheel, ament marker, metadata and scenario: OK')
"""
        run(str(python), "-I", "-c", smoke, str(Path(yaml.__file__).resolve().parent.parent),
            cwd=work, env=clean_env)
    print("All offline checks passed.")


if __name__ == "__main__":
    main()
