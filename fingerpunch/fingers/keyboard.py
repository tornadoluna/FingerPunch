from __future__ import annotations

import math
from collections.abc import Sequence
from itertools import combinations
from typing import NamedTuple

import numpy as np

KEY_ROWS: tuple[tuple[str, float], ...] = (
    ("qwertyuiop", 0.0),
    ("asdfghjkl;", 0.25),
    ("zxcvbnm,./", 0.75),
)
MIN_SAMPLES = 8
MAX_SAMPLE_ERROR = 0.5
MIN_TRIANGLE = 1e-4


class KeyPosition(NamedTuple):
    column: float
    row: float


class KeySample(NamedTuple):
    character: str
    x: float
    y: float


KEY_POSITIONS: dict[str, KeyPosition] = {
    key: KeyPosition(index + offset, row)
    for row, (keys, offset) in enumerate(KEY_ROWS)
    for index, key in enumerate(keys)
}


def key_position(character: str) -> KeyPosition | None:
    return KEY_POSITIONS.get(character.lower())


class KeyboardMap(NamedTuple):
    column: tuple[float, float, float]
    row: tuple[float, float, float]

    def locate(self, x: float, y: float) -> KeyPosition:
        return KeyPosition(
            self.column[0] * x + self.column[1] * y + self.column[2],
            self.row[0] * x + self.row[1] * y + self.row[2],
        )

    def distance(self, key: KeyPosition, x: float, y: float) -> float:
        at = self.locate(x, y)
        return math.hypot(at.column - key.column, at.row - key.row)


def _solve(points: np.ndarray, targets: np.ndarray) -> KeyboardMap:
    solution = np.linalg.lstsq(points, targets, rcond=None)[0]
    column, row = solution.T.tolist()
    return KeyboardMap(tuple(column), tuple(row))


def fit_keyboard(samples: Sequence[KeySample]) -> KeyboardMap | None:
    if len(samples) < MIN_SAMPLES:
        return None

    points = np.array([(sample.x, sample.y, 1.0) for sample in samples])
    targets = np.array([KEY_POSITIONS[sample.character] for sample in samples])

    best: np.ndarray | None = None
    best_rank = (0, 0.0)
    for trio in combinations(range(len(samples)), 3):
        chosen = list(trio)
        if abs(np.linalg.det(points[chosen])) < MIN_TRIANGLE:
            continue
        if abs(np.linalg.det(np.column_stack((targets[chosen], np.ones(3))))) < MIN_TRIANGLE:
            continue
        solution = np.linalg.solve(points[chosen], targets[chosen])
        errors = np.linalg.norm(points @ solution - targets, axis=1)
        agreeing = errors <= MAX_SAMPLE_ERROR
        rank = (int(agreeing.sum()), -float(errors[agreeing].sum()))
        if best is None or rank > best_rank:
            best, best_rank = agreeing, rank

    if best is None or best_rank[0] < MIN_SAMPLES:
        return None
    return _solve(points[best], targets[best])
