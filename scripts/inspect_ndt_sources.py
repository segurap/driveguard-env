"""Retain pinned localization/map source for offline diagnosis; no stack launch."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--distro', default='Ubuntu-22.04')
    args = parser.parse_args()
    code = """import json
from pathlib import Path
root=Path('/home/dev/autoware/src')
names={'autoware_ndt_scan_matcher','autoware_pose_initializer','autoware_map_height_fitter','autoware_map_loader'}
files={}
for repository in ('core/autoware_core','universe/autoware_universe'):
 for group in ('localization','map'):
  base=root/repository/group
  if not base.exists(): continue
  for package in base.iterdir():
   if package.name not in names: continue
   for file in package.rglob('*'):
    if file.is_file() and file.suffix in ('.cpp','.hpp','.h','.yaml','.xml','.py'):
     files[str(file.relative_to(root))]=file.read_text()
print(json.dumps(files))
"""
    command = ['wsl.exe','-d',args.distro,'-u','root','--exec','docker','exec','driveguard-dev','python3','-c',code]
    print('SOURCE INSPECTION: exporting localization/map code; no runtime changes',flush=True)
    result = subprocess.run(command, capture_output=True, text=True, encoding='utf-8', check=True, timeout=60)
    files = json.loads(result.stdout)
    if not any('autoware_ndt_scan_matcher/' in name for name in files):
        raise RuntimeError('Pinned NDT source not found')
    root = Path(__file__).resolve().parents[1]
    output = root/'artifacts/phase1'/('ndt-source-inspection-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    output.mkdir(parents=True)
    inputs = []
    for name,text in files.items():
        target=output/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(text.encode())
        inputs.append({'path':name,'sha256':hashlib.sha256(target.read_bytes()).hexdigest()})
    (output/'inspect_ndt_sources.py').write_bytes(Path(__file__).read_bytes())
    (output/'source-index.json').write_text(json.dumps({'status':'exported','files':inputs},indent=2))
    print(f'Exported {len(files)} source/configuration files to {output}',flush=True)


if __name__ == '__main__':
    main()
