"""Finish an isolated build using only the changed component; Linux container only."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import shlex
import signal
import subprocess
import time


def processes(session, names):
    found = []
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit() or int(proc.name) == os.getpid():
            continue
        try:
            arguments = (proc / 'cmdline').read_bytes().split(b'\0')
            cwd = (proc / 'cwd').resolve()
            if cwd.is_relative_to(session) and any(Path(arg.decode()).name in names for arg in arguments if arg):
                found.append(int(proc.name))
        except (OSError, ValueError):
            continue
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', type=Path)
    args = parser.parse_args()
    session = args.session.resolve()
    if session.parent != Path('/tmp') or not session.name.startswith('driveguard-pointcloud-build-'):
        raise RuntimeError('Not an isolated pointcloud build directory')
    package = 'autoware_pointcloud_preprocessor'
    build = session / 'build' / package
    source = session / 'src/sensing' / package / 'src/outlier_filter/ring_outlier_filter_node.cpp'
    targets = [path.parent for path in (build / 'CMakeFiles').glob('*.dir/build.make')
               if str(source) in path.read_text()]
    if len(targets) != 1:
        raise RuntimeError('Expected one target compiling the patched source: ' + str(targets))
    target = targets[0].name.removesuffix('.dir')
    tools = {'colcon', 'cmake', 'make', 'gmake', 'ninja', 'cc1plus', 'c++', 'g++', 'gcc'}
    for pid in processes(session, tools):
        print('Stopping isolated build process ' + str(pid), flush=True)
        try:
            os.kill(pid, signal.SIGINT)
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + 45
    while processes(session, tools):
        if time.monotonic() >= deadline:
            raise RuntimeError('Previous build still active; refusing concurrent compilation')
        time.sleep(0.2)
    print('Building changed target only: ' + target, flush=True)
    subprocess.run(['cmake', '--build', str(build), '--target', target, '--parallel', '1'], check=True)
    library = build / ('lib' + target + '.so')
    if not library.is_file():
        raise RuntimeError('Changed shared library was not produced')
    prefix = session / 'component-install' / package
    if prefix.exists():
        raise RuntimeError('Refusing to overwrite an existing package overlay')
    # Dereference the underlay symlinks: replacing the copied library must never
    # follow a symlink back into the installed package or original build tree.
    shutil.copytree(Path('/home/dev/autoware/install') / package, prefix, symlinks=False)
    destination = prefix / 'lib' / library.name
    if destination.is_symlink() or not destination.parent.resolve().is_relative_to(session):
        raise RuntimeError('Unexpected library destination')
    shutil.copy2(library, destination)
    setup = session / 'component-install/setup.bash'
    setup.write_text('export AMENT_PREFIX_PATH=' + shlex.quote(str(prefix)) + ':"${AMENT_PREFIX_PATH:-}"\n'
                     'export LD_LIBRARY_PATH=' + shlex.quote(str(prefix / 'lib')) + ':"${LD_LIBRARY_PATH:-}"\n')
    report = {'status': 'component_built', 'runtime_verified': False, 'activated': False,
              'scope': 'Underlay package copy with only ring-outlier shared library replaced; no public ABI change',
              'target': target, 'prefix': str(prefix), 'setup': str(setup),
              'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
              'library_sha256': hashlib.sha256(destination.read_bytes()).hexdigest()}
    (session / 'component-build.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2), flush=True)


if __name__ == '__main__':
    main()
