"""Bounded read-only Linux process-exit evidence, separate from child phase markers."""

from pathlib import Path
import threading
import time


def parse_stat(text):
    # comm can contain spaces and parentheses. Fields after its final ')' start at state.
    fields = text.rsplit(')', 1)[1].split()
    return {'state': fields[0], 'user_ticks': int(fields[11]),
            'system_ticks': int(fields[12]), 'start_ticks': fields[19]}


class ProcessExitObserver:
    def __init__(self, pid, proc_root=Path('/proc'), interval=0.05, expected_start_ticks=None):
        self.directory = proc_root / str(pid)
        self.available = proc_root.is_dir()
        self.interval = interval
        self.stop_event = threading.Event()
        self.thread = None
        self.lock = threading.Lock()
        self.rows = []
        self.identity = expected_start_ticks
        self.identity_anchored = expected_start_ticks is not None
        self.max_sample_gap = 0
        self.first_terminal = None

    def sample(self):
        now = time.monotonic()
        row = {'monotonic': now}
        try:
            row.update(parse_stat((self.directory / 'stat').read_text()))
            if self.identity is None:
                self.identity = row['start_ticks']
            if row['start_ticks'] != self.identity:
                row['state'] = 'pid_reused'
            try:
                row['wait_channel'] = (self.directory / 'wchan').read_text().strip()
            except OSError as error:
                row['wait_channel_error'] = str(error)
        except FileNotFoundError:
            row['state'] = 'gone'
        except (OSError, ValueError, IndexError) as error:
            row.update(state='unavailable', error=str(error))
        finished = time.monotonic()
        row['sample_finished_monotonic'] = finished
        with self.lock:
            if self.rows:
                self.max_sample_gap = max(self.max_sample_gap, now - self.rows[-1]['monotonic'])
            self.rows.append(row)
            del self.rows[:-200]
            if row['state'] in ('gone', 'Z', 'pid_reused') and self.first_terminal is None:
                self.first_terminal = finished
        return row['state'] in ('gone', 'Z', 'pid_reused')

    def start(self):
        if not self.available:
            return

        def watch():
            while not self.stop_event.is_set():
                if self.sample():
                    break
                self.stop_event.wait(self.interval)

        self.thread = threading.Thread(target=watch, daemon=True, name='driveguard_exit_observer')
        self.thread.start()

    def close(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=0.5)
        if self.available and not (self.thread and self.thread.is_alive()):
            # The parent may reap a fast child between periodic samples.
            self.sample()
        return self.snapshot()

    def snapshot(self):
        with self.lock:
            return {'available': self.available, 'thread_alive': bool(self.thread and self.thread.is_alive()),
                    'identity_anchored_at_process_start': self.identity_anchored,
                    'max_sample_gap_seconds': self.max_sample_gap,
                    'first_terminal_monotonic': self.first_terminal, 'samples': list(self.rows),
                    'scope': 'Sampled proc state/wait channel and raw CPU ticks; terminal time is an upper bound, '
                             'not exact OS exit time. Sampling can itself be delayed; wchan=0 does not name a wait. '
                             'No signals or debugger attachment.'}
