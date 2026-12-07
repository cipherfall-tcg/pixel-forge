"""Temporary, nondestructive processing tree and pairwise choice state."""

import hashlib
import json
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__


@dataclass
class Node:
    path: Path
    label: str
    size: tuple[int, int]
    parent: str | None = None
    method: str = "original"
    params: dict = field(default_factory=dict)
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    preview: Path | None = None


class Session:
    def __init__(self):
        self.nodes = {}
        self.rounds = {}
        self.comparisons = {}
        self.comparison_baselines = {}
        self.cache = {}
        self.shortlist = set()
        self.selected = None
        self.input = None

    def add(self, node):
        self.nodes[node.id] = node
        if self.input is None:
            self.input = node.id
        if self.selected is None:
            self.selected = node.id
        return node.id

    def recipe(self, node_id):
        chain = []
        while node_id:
            node = self.nodes[node_id]
            chain.append(
                node.label + (f" {json.dumps(node.params, sort_keys=True)}" if node.params else "")
            )
            node_id = node.parent
        return " → ".join(reversed(chain))

    @staticmethod
    def cache_key(path, method, params):
        content = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        return hashlib.sha256(
            json.dumps(
                [
                    content,
                    method,
                    params,
                    __version__,
                    "vtracer-1.0.0",
                    "scalerack-0.3.1",
                    "depixelize-0.3.5",
                    "qt",
                ],
                sort_keys=True,
            ).encode()
        ).hexdigest()


class Comparison:
    """Pairwise review; exhaustive mode requires the final champion to beat each rival."""

    def __init__(self, champion, challengers, *, exhaustive=False):
        self.champion = champion
        self.queue = [item for item in challengers if item != champion]
        self.shortlist = set()
        self.history = []
        self.pool = list(dict.fromkeys([champion, *challengers]))
        self.exhaustive = exhaustive
        self.wins = set()
        self.deferred = set()

    @property
    def challenger(self):
        return self.queue[0] if self.queue else None

    def choose(self, choice):
        if choice not in ("champion", "challenger", "tie", "skip") or not self.queue:
            raise ValueError("Invalid comparison choice")
        self.history.append(
            (
                self.champion,
                self.queue.copy(),
                self.shortlist.copy(),
                self.wins.copy(),
                self.deferred.copy(),
            )
        )
        challenger = self.queue.pop(0)
        if choice == "challenger":
            previous = self.champion
            self.champion = challenger
            self.wins = {previous}
            if self.exhaustive:
                self.queue = [
                    n
                    for n in self.pool
                    if n != challenger and n not in self.wins and n not in self.deferred
                ]
        elif choice == "champion":
            self.wins.add(challenger)
        elif choice == "tie":
            self.shortlist.add(challenger)
            self.shortlist.add(self.champion)
            self.deferred.add(challenger)
        elif choice == "skip":
            self.deferred.add(challenger)

    def undo(self):
        if self.history:
            (self.champion, self.queue, self.shortlist, self.wins, self.deferred) = (
                self.history.pop()
            )

    def resolve(self, pending, node_id):
        def value(item):
            return node_id if item == pending else item

        self.pool = list(dict.fromkeys(value(n) for n in self.pool))
        self.queue = list(dict.fromkeys(value(n) for n in self.queue))
        self.history = [
            (
                value(c),
                [value(n) for n in q],
                {value(n) for n in s},
                {value(n) for n in w},
                {value(n) for n in d},
            )
            for c, q, s, w, d in self.history
        ]

    def remove(self, pending):
        self.pool = [n for n in self.pool if n != pending]
        self.queue = [n for n in self.queue if n != pending]
        self.history = [
            (c, [n for n in q if n != pending], s, w, d) for c, q, s, w, d in self.history
        ]


@dataclass
class Workspace:
    """One independent temporary document; jobs carry its stable identifier."""

    source: Path | None = None
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    session: Session = field(default_factory=Session)
    temp: tempfile.TemporaryDirectory = field(
        default_factory=lambda: tempfile.TemporaryDirectory(prefix="pixel-forge-")
    )
    comparison: Comparison | None = None
    swapped: bool = False
    comparison_baseline: set = field(default_factory=set)
    round_results: list = field(default_factory=list)
    round_input: str | None = None
    failed: list = field(default_factory=list)
    exported: set = field(default_factory=set)
    chosen: str | None = None
    status: str = "Import queued"
    editor_drafts: dict = field(default_factory=dict)
    layer_documents: dict = field(default_factory=dict)
    view_state: list = field(default_factory=list)
    shortlist_only: bool = False
    review: Comparison | None = None
    review_key: object = None
    pending: dict = field(default_factory=dict)
    pending_jobs: dict = field(default_factory=dict)
    review_paused: bool = False


def unique_path(path):
    """Choose a destination without replacing any existing file or directory."""
    path = Path(path)
    candidate = path
    number = 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}.{number}{path.suffix}")
        number += 1
    return candidate
