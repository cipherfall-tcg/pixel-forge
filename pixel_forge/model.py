"""Temporary, nondestructive processing tree and pairwise choice state."""

import hashlib
import json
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
    """Champion plus shortlist, not a full ranking. Choices can be undone."""

    def __init__(self, champion, challengers):
        self.champion = champion
        self.queue = [item for item in challengers if item != champion]
        self.shortlist = set()
        self.history = []

    @property
    def challenger(self):
        return self.queue[0] if self.queue else None

    def choose(self, choice):
        if choice not in ("champion", "challenger", "tie", "skip") or not self.queue:
            raise ValueError("Invalid comparison choice")
        self.history.append((self.champion, self.queue.copy(), self.shortlist.copy()))
        challenger = self.queue.pop(0)
        if choice == "challenger":
            self.champion = challenger
        elif choice == "tie":
            self.shortlist.add(challenger)
            self.shortlist.add(self.champion)

    def undo(self):
        if self.history:
            self.champion, self.queue, self.shortlist = self.history.pop()
