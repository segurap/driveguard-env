"""Small state machine for detecting a previously active stream becoming silent."""


class StreamWatchdog:
    def __init__(self, name, maximum_silence_seconds):
        self.name = name
        self.maximum_silence_seconds = maximum_silence_seconds
        self.last_count = 0
        self.last_change_monotonic = None

    def observe(self, count, now):
        if count > self.last_count:
            self.last_count = count
            self.last_change_monotonic = now
            return None
        if self.last_change_monotonic is None:
            return None
        silence = now - self.last_change_monotonic
        if silence > self.maximum_silence_seconds:
            return {
                'stream': self.name,
                'count': count,
                'silence_seconds': silence,
                'maximum_silence_seconds': self.maximum_silence_seconds,
                'detected_monotonic': now,
            }
        return None
