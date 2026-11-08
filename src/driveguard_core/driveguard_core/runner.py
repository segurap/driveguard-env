"""Bounded baseline lifecycle; adapters own stack-specific actions and cleanup."""

from enum import Enum
import math
import time


class State(str, Enum):
    CREATED = "created"
    PREPARING = "preparing"
    STARTING = "starting"
    RUNNING = "running"
    FINALIZING = "finalizing"
    CLEANING = "cleaning"
    DONE = "done"
    ERROR = "error"
    ABORTED = "aborted"


class BaselineRunner:
    """Single-use state machine. Adapter readiness/start calls must be bounded.

    `prepare` verifies inputs; `start` launches a bounded backend which must perform
    actual localization/route/engagement readiness before allowing motion. `poll`
    returns None while running and an exit code on completion. Cleanup always runs,
    including prepare/start/finalization failures and operator interruption.
    """
    def __init__(self, adapter, timeout_s, clock=time.monotonic, sleep=time.sleep):
        if type(timeout_s) not in (int, float) or not math.isfinite(timeout_s) or timeout_s <= 0:
            raise ValueError("timeout must be positive")
        self.adapter, self.timeout_s, self.clock, self.sleep = adapter, timeout_s, clock, sleep
        self.state = State.CREATED
        self.events = []
        self.error = None

    def transition(self, state):
        self.state = state
        self.events.append(dict(state=state.value, monotonic_s=self.clock()))

    def run(self):
        if self.state is not State.CREATED:
            raise ValueError("runner instances are single-use")
        terminal, result = State.DONE, None
        try:
            self.transition(State.PREPARING)
            self.adapter.prepare()
            self.transition(State.STARTING)
            self.adapter.start()
            deadline = self.clock() + self.timeout_s
            self.transition(State.RUNNING)
            while self.adapter.poll() is None:
                if self.clock() >= deadline:
                    raise TimeoutError("baseline backend deadline exceeded")
                self.sleep(0.1)
            self.transition(State.FINALIZING)
            result = self.adapter.finalize()
        except KeyboardInterrupt:
            terminal, self.error = State.ABORTED, "operator interrupted baseline"
        except Exception as error:
            terminal, self.error = State.ERROR, str(error)
        finally:
            self.transition(State.CLEANING)
            try:
                self.adapter.cleanup()
            except Exception as error:
                terminal, self.error = State.ERROR, f"cleanup failed: {error}; {self.error or ''}"
            self.transition(terminal)
        return result
