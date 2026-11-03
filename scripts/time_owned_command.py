"""Linux-only bounded command measurement using the standard library."""

import argparse
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--seconds', type=float, default=120)
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    if not command or args.seconds <= 0:
        parser.error('A command and positive timeout are required')
    started = time.monotonic()
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, start_new_session=True)
    timed_out = False
    try:
        code = process.wait(timeout=args.seconds)
    except subprocess.TimeoutExpired:
        timed_out = True
        for sig, grace in ((signal.SIGINT, 15), (signal.SIGTERM, 5), (signal.SIGKILL, 5)):
            try:
                os.killpg(process.pid, sig)
            except ProcessLookupError:
                break
            try:
                process.wait(timeout=grace)
                break
            except subprocess.TimeoutExpired:
                continue
        code = process.wait()
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    result = {'command': command, 'returncode': code, 'timed_out': timed_out,
              'elapsed_seconds': time.monotonic() - started, 'max_rss_kib': usage.ru_maxrss,
              'scope': 'Linux RUSAGE_CHILDREN maximum resident size; not summed concurrent memory'}
    args.output.write_text(json.dumps(result, indent=2))
    print('TIMED COMMAND RESULT: ' + json.dumps(result), flush=True)
    return 124 if timed_out else code


if __name__ == '__main__':
    raise SystemExit(main())
