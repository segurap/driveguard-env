"""Review retained /clock traces for regressions, zero epochs and receive stalls."""
import argparse
import json
from pathlib import Path


def review(path):
    rows = []
    with path.open(encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line)
            if row.get('kind') == 'sample' and row.get('topic') == '/clock':
                rows.append(row)
    regressions = []
    gaps = []
    for previous, current in zip(rows, rows[1:]):
        if current['stamp_ns'] < previous['stamp_ns']:
            regressions.append({'before': previous, 'after': current})
        gaps.append({
            'seconds': current['received_monotonic'] - previous['received_monotonic'],
            'before_stamp_ns': previous['stamp_ns'],
            'after_stamp_ns': current['stamp_ns'],
            'before_received_monotonic': previous['received_monotonic'],
            'after_received_monotonic': current['received_monotonic'],
        })
    gaps.sort(key=lambda item: item['seconds'], reverse=True)
    zero_indices = [index for index, row in enumerate(rows) if row['stamp_ns'] == 0]
    return {
        'status': 'analyzed',
        'scope': 'Retained receive callbacks only; no claim about samples dropped before capture',
        'path': str(path),
        'sample_count': len(rows),
        'first_stamp_ns': rows[0]['stamp_ns'] if rows else None,
        'last_stamp_ns': rows[-1]['stamp_ns'] if rows else None,
        'zero_stamp_count': len(zero_indices),
        'last_zero_index': zero_indices[-1] if zero_indices else None,
        'regression_count': len(regressions),
        'regressions': regressions[:20],
        'largest_receive_gaps': gaps[:20],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True, type=Path)
    args = parser.parse_args()
    result = {
        name: review(args.run / name)
        for name in ('bridge-timestamps.jsonl', 'observer-timestamps.jsonl')
    }
    output = args.run / 'clock-trace-review.json'
    output.write_text(json.dumps(result, indent=2))
    for name, value in result.items():
        maximum = value['largest_receive_gaps'][0]['seconds'] if value['largest_receive_gaps'] else None
        print(f"CLOCK TRACE: {name} samples={value['sample_count']} regressions={value['regression_count']} "
              f"zeros={value['zero_stamp_count']} max_receive_gap_s={maximum}")
    print(f'Clock evidence: {output}')


if __name__ == '__main__':
    main()
