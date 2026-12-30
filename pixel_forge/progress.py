"""Optional processing telemetry and the private worker's JSON-lines decoder."""

import json
import time
from contextlib import contextmanager
from contextvars import ContextVar

_reporter = ContextVar("processing_reporter", default=None)


class Reporter:
    def __init__(self, send, clock=time.monotonic):
        self.send = send
        self.clock = clock
        self.stage = None
        self.last = float("-inf")

    def report(self, stage, completed=None, total=None, unit=None):
        now = self.clock()
        changed = stage != self.stage
        endpoint = total is not None and completed == total
        if not changed and not endpoint and now - self.last < 0.1:
            return
        self.stage, self.last = stage, now
        event = dict(event="progress", stage=stage)
        if total is not None:
            event.update(completed=completed, total=total, unit=unit)
        self.send(event)


@contextmanager
def reporting(send):
    token = _reporter.set(Reporter(send) if send else None)
    try:
        yield
    finally:
        _reporter.reset(token)


def report(stage, completed=None, total=None, unit=None):
    reporter = _reporter.get()
    if reporter is not None:
        reporter.report(stage, completed, total, unit)


class EventDecoder:
    """Decode complete byte lines; keep only the terminal result and diagnostics."""

    def __init__(self, on_progress=lambda event: None):
        self.on_progress = on_progress
        self.pending = b""
        self.result = None
        self.diagnostics = ""

    def feed(self, data, final=False):
        self.pending += data
        lines = self.pending.split(b"\n")
        self.pending = b"" if final else lines.pop()
        for line in lines:
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except (ValueError, UnicodeError):
                self.diagnostics = (self.diagnostics + line.decode(errors="replace") + "\n")[-1200:]
                continue
            if not isinstance(record, dict):
                continue
            if record.get("event") == "progress":
                if self.result is None and isinstance(record.get("stage"), str):
                    self.on_progress(record)
            elif type(record.get("ok")) is bool:
                self.result = record
