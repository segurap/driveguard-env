"""Replay ordered truth captures and reject delayed frames from retired sessions.

Offline receiver validation only; does not exercise Unity rewind or teleport.
Provide capture directories in their known launch order.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from truth_contract import StreamOrder


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def review(directories):
    order = StreamOrder()
    previous = []
    captures, inputs = [], []
    for directory in directories:
        path = directory / 'topics.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        frames = data.get('frames', [])
        if data.get('status') != 'passed' or not frames or data.get('mode') != 'p105_exporter_stationary_capture':
            raise ValueError(f'Not a passed exporter capture: {path}')
        identity = frames[0]['session_id']
        if any(f['session_id'] != identity for f in frames):
            raise ValueError(f'Multiple sessions inside capture: {path}')
        if order.generation is not None and identity == order.generation[0]:
            raise ValueError('Expected separate player sessions in launch order')
        changes = sum(order.accept(frame) for frame in frames)
        rejected = 0
        for old_frame in previous:
            try:
                order.accept(old_frame)
            except ValueError as error:
                if 'Stale retired session' not in str(error):
                    raise
                rejected += 1
            else:
                raise ValueError('A retired-session frame was accepted')
        # Rejection must not corrupt the currently accepted generation/sequence.
        if order.generation != (identity, frames[-1]['epoch']) or order.sequence != frames[-1]['sequence']:
            raise ValueError('Rejected stale data changed active receiver state')
        captures.append({'directory': str(directory), 'session_id': identity, 'frames_accepted': len(frames),
                         'generation_changes': changes, 'retired_frames_rejected': rejected})
        inputs.append({'path': str(path.resolve()), 'sha256': digest(path)})
        previous.extend(frames)
    return {'status': 'passed', 'captures': captures, 'inputs': inputs,
            'scope': 'Offline replay of known launch order; known retired sessions rejected without state mutation.',
            'runtime_reset_qualified': False, 'truth_qualified': False, 'scoring_ready': False,
            'limitation': 'An unseen session UUID has no chronological ordering. Pin/authorize session transitions in scoring consumers.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-directory', action='append', required=True, type=Path)
    args = parser.parse_args()
    if len(args.run_directory) < 2:
        parser.error('Provide at least two captures in known launch order')
    result = review(args.run_directory)
    root = Path(__file__).resolve().parents[1]
    output = root / 'artifacts' / 'phase1' / ('truth-generation-review-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    output.mkdir(parents=True)
    for name in ('truth_contract.py', 'review_truth_generations.py'):
        source = Path(__file__).with_name(name)
        (output / name).write_bytes(source.read_bytes())
        result['inputs'].append({'path': name, 'sha256': digest(source)})
    (output / 'review.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print('TRUTH GENERATION REPLAY: passed')
    for capture in result['captures']:
        print(f"  {capture['session_id']}: {capture['frames_accepted']} accepted; "
              f"{capture['retired_frames_rejected']} stale frames rejected")
    print(f'Evidence: {output}')
    print('Live rewind/teleport, movement and collision remain unqualified.')


if __name__ == '__main__':
    main()
