"""Live task/stage timing shared by every GUI processing surface."""

import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QLabel

from .progress import EventDecoder


def duration(seconds):
    seconds = max(0, int(seconds))
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes:02}:{seconds:02}"


class ProgressDetails(QLabel):
    def __init__(self, parent=None, clock=time.monotonic):
        super().__init__(parent)
        self.setObjectName("processingDetails")
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setMinimumWidth(0)
        self.clock = clock
        self.task = self.stage = ""
        self.counts = ""
        self.started = self.stage_started = None
        self.elapsed = 0
        self.events_seen = 0
        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.refresh)
        self.hide()

    def begin(self, task):
        self.task, self.stage, self.counts = task, "Starting worker", ""
        self.started = self.stage_started = self.clock()
        self.timer.start()
        self.show()
        self.refresh()

    def update_progress(self, event):
        if not self.timer.isActive():
            return
        self.events_seen += 1
        if event["stage"] != self.stage:
            self.stage_started = self.clock()
            self.stage = event["stage"]
        self.counts = ""
        done, total = event.get("completed"), event.get("total")
        if type(done) is int and type(total) is int and 0 <= done <= total and total > 0:
            self.counts = f" · {done:,}/{total:,} {event.get('unit') or 'items'}"
        self.refresh()

    def refresh(self):
        if self.started is None or not self.timer.isActive():
            return
        now = self.clock()
        self.elapsed = now - self.started
        self.setText(
            f"{self.task}\n{self.stage}{self.counts}\n"
            f"Elapsed {duration(self.elapsed)} · stage {duration(now - self.stage_started)}"
        )

    def finish(self, outcome):
        if self.started is None:
            return
        if self.timer.isActive():
            self.refresh()
        self.timer.stop()
        self.setText(
            f"{self.task}\n{outcome} · elapsed {duration(self.elapsed)}\n{self.stage}{self.counts}"
        )


class WorkerFeedback:
    """Own stdout consumption for one process; late signals cannot update a new task."""

    def __init__(self, process, request, details, task):
        self.process, self.details = process, details
        self.active = True
        self.stderr = ""
        self.decoder = EventDecoder(self.progress)
        request["report_progress"] = True
        details.begin(task)
        process.readyReadStandardOutput.connect(self.read)
        process.readyReadStandardError.connect(self.read_error)
        process.feedback = self

    def progress(self, event):
        if self.active:
            self.details.update_progress(event)

    def read(self):
        if self.process.isOpen():
            self.decoder.feed(bytes(self.process.readAllStandardOutput()))

    def read_error(self):
        if self.process.isOpen():
            self.stderr = (
                self.stderr + bytes(self.process.readAllStandardError()).decode(errors="replace")
            )[-1200:]

    def result(self, code):
        self.read()
        self.read_error()
        self.decoder.feed(b"", final=True)
        result = self.decoder.result
        if result is None or code or not result.get("ok"):
            self.stop("Failed")
            raise ValueError(
                (result or {}).get("error")
                or self.stderr
                or self.decoder.diagnostics
                or (f"Worker exited with code {code}" if result is not None else "")
                or "Worker exited without a result"
            )
        self.stop("Completed")
        return result

    def stop(self, outcome="Canceled"):
        if self.active:
            self.active = False
            self.details.finish(outcome)
