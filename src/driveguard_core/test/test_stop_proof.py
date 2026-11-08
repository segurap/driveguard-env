"""STOP proof cannot be manufactured from cached zero speed or frozen clocks."""

from copy import deepcopy
import json
from pathlib import Path

from driveguard_core.monitor import StopProof


FRAME = json.loads((Path(__file__).resolve().parents[1]/'fixtures/truth-frame.json').read_text())


def samples(t, sequence):
    frame = deepcopy(FRAME)
    stamp = 100+t
    sec, nano = int(stamp), round((stamp-int(stamp))*1e9)
    frame.update(sequence=sequence, stamp_sec=sec, stamp_nanosec=nano)
    frame['linear_velocity_body_mps'] = dict.fromkeys('xyz', 0.0)
    frame['angular_velocity_body_radps'] = dict.fromkeys('xyz', 0.0)
    return {'/clock': dict(last_monotonic=t, last_sample=dict(clock=dict(sec=sec, nanosec=nano))),
            '/driveguard/ground_truth': dict(last_monotonic=t, last_sample=dict(data=json.dumps(frame))),
            '/api/operation_mode/state': dict(last_monotonic=t)}


def test_advancing_qualified_truth_requires_two_seconds_in_both_clocks():
    proof = StopProof(0)
    for i in range(1, 18):
        confirmed = proof.update(samples(i/8, i), i/8, True)
        assert confirmed == (i == 17)
    assert proof.evidence()['samples'] == 17
    assert proof.evidence()['reasons'] == []


def test_cached_zero_and_stop_mode_never_accumulate_a_dwell():
    proof = StopProof(0)
    cached = samples(.125, 1)
    for now in (.125, .5, 1, 2, 3):
        assert not proof.update(cached, now, True)
    assert any('fresh' in reason or 'stale' in reason for reason in proof.reasons)


def test_first_missing_callback_can_recover_before_dwell_starts():
    proof = StopProof(0)
    assert not proof.update({}, .01, False)
    for i in range(1, 18):
        confirmed = proof.update(samples(i/8, i), i/8, True)
    assert confirmed


def test_invalid_mode_receipt_or_wrong_session_or_invalid_speed_cannot_confirm():
    for invalid in ('mode', 'session', 'nan', 'moving'):
        proof = StopProof(0, generation=(FRAME['session_id'], FRAME['epoch']))
        for i in range(1, 20):
            values = samples(i/8, i)
            frame = json.loads(values['/driveguard/ground_truth']['last_sample']['data'])
            if invalid == 'mode':
                values['/api/operation_mode/state']['last_monotonic'] = -1
            if invalid == 'session':
                frame['session_id'] = 'other-session'
            if invalid in ('nan', 'moving'):
                frame['linear_velocity_body_mps']['x'] = float('nan') if invalid == 'nan' else 1
            values['/driveguard/ground_truth']['last_sample']['data'] = json.dumps(frame)
            assert not proof.update(values, i/8, True)


def test_fresh_callbacks_with_a_frozen_simulation_clock_do_not_confirm():
    proof = StopProof(0)
    for i in range(1, 20):
        values = samples(i/8, i)
        values['/clock']['last_sample']['clock'] = dict(sec=100, nanosec=0)
        assert not proof.update(values, i/8, True)
    assert 'simulation clock is not advancing' in proof.reasons


def test_pre_request_samples_cannot_be_reused_as_stop_evidence():
    proof = StopProof(10)
    assert not proof.update(samples(9.9, 1), 10.1, True)
    assert proof.monitor.observations == []


def test_latched_mode_can_remain_unchanged_while_independent_truth_advances():
    proof = StopProof(0)
    for i in range(1, 18):
        values = samples(i/8, i)
        values['/api/operation_mode/state']['last_monotonic'] = 0
        confirmed = proof.update(values, i/8, True)
    assert confirmed
