from __future__ import annotations

import math
from collections import Counter, deque
from collections.abc import Iterable, Sequence
from typing import NamedTuple

from fingerpunch.camera.landmarks import (
    FINGERTIP_LANDMARKS,
    DetectedHand,
    LandmarkSnapshot,
)
from fingerpunch.finger_map import FINGERS, Finger, Hand, expected_fingers

WRIST = 0
MIDDLE_MCP = 9

LOOKBACK_SECONDS = 0.12
LOOKAHEAD_SECONDS = 0.08
FRAME_TOLERANCE = 0.05
MIN_SAMPLES = 3
MIN_SCALE = 1e-6
MIN_DESCENT = 0.02
MIN_MARGIN = 0.25
MIN_PRESSES_FOR_ADVICE = 3
SNAPSHOT_LIMIT = 240
PENDING_LIMIT = 256


class Keystroke(NamedTuple):
    timestamp: float
    character: str
    expected: frozenset[Finger]


class Attribution(NamedTuple):
    keystroke: Keystroke
    finger: Finger | None
    correct: bool
    confidence: float


class FingerCount(NamedTuple):
    finger: Finger
    presses: int
    correct: int

    @property
    def accuracy(self) -> float:
        return self.correct / self.presses * 100 if self.presses else 0.0


class FingerReport(NamedTuple):
    attributed: int
    correct: int
    unattributed: int
    fingers: tuple[FingerCount, ...]

    @property
    def accuracy(self) -> float:
        return self.correct / self.attributed * 100 if self.attributed else 0.0

    def weakest(self, limit: int = 3) -> tuple[FingerCount, ...]:
        scored = [
            count
            for count in self.fingers
            if count.presses >= MIN_PRESSES_FOR_ADVICE and count.accuracy < 100
        ]
        scored.sort(key=lambda count: (count.accuracy, -count.presses))
        return tuple(scored[:limit])


def hand_scale(hand: DetectedHand) -> float:
    wrist = hand.points[WRIST]
    knuckle = hand.points[MIDDLE_MCP]
    return math.hypot(knuckle.x - wrist.x, knuckle.y - wrist.y)


def _best_per_side(snapshot: LandmarkSnapshot) -> dict[Hand, DetectedHand]:
    best: dict[Hand, DetectedHand] = {}
    for hand in snapshot.hands:
        current = best.get(hand.hand)
        if current is None or hand.confidence > current.confidence:
            best[hand.hand] = hand
    return best


def _series(
    snapshots: Iterable[LandmarkSnapshot], start: float, end: float
) -> dict[Finger, list[tuple[float, float]]]:
    series: dict[Finger, list[tuple[float, float]]] = {}
    for snapshot in snapshots:
        if not start <= snapshot.timestamp <= end:
            continue
        for hand in _best_per_side(snapshot).values():
            scale = hand_scale(hand)
            if scale < MIN_SCALE:
                continue
            origin = hand.points[WRIST].y
            for digit in FINGERTIP_LANDMARKS:
                extension = (hand.fingertip(digit).y - origin) / scale
                series.setdefault(Finger(hand.hand, digit), []).append(
                    (snapshot.timestamp, extension)
                )
    return series


def _descent(points: Sequence[tuple[float, float]], timestamp: float) -> float:
    press_index = -1
    press_value = 0.0
    for index, (moment, extension) in enumerate(points):
        if moment < timestamp - FRAME_TOLERANCE:
            continue
        if press_index < 0 or extension > press_value:
            press_index, press_value = index, extension
    if press_index < 0:
        return 0.0
    baseline = min(extension for _, extension in points[: press_index + 1])
    return press_value - baseline


def _splits_verdict(first: Finger, second: Finger, expected: frozenset[Finger]) -> bool:
    return (first in expected) != (second in expected)


def attribute(snapshots: Iterable[LandmarkSnapshot], keystroke: Keystroke) -> Attribution:
    series = _series(
        snapshots,
        keystroke.timestamp - LOOKBACK_SECONDS,
        keystroke.timestamp + LOOKAHEAD_SECONDS,
    )
    scores = {
        finger: _descent(points, keystroke.timestamp)
        for finger, points in series.items()
        if len(points) >= MIN_SAMPLES
    }
    if not scores:
        return Attribution(keystroke, None, False, 0.0)

    ranked = sorted(scores.items(), key=lambda item: (-item[1], FINGERS.index(item[0])))
    finger, best = ranked[0]
    if best < MIN_DESCENT:
        return Attribution(keystroke, None, False, 0.0)

    runner_up = ranked[1][1] if len(ranked) > 1 else 0.0
    margin = (best - runner_up) / best
    if margin < MIN_MARGIN and _splits_verdict(finger, ranked[1][0], keystroke.expected):
        return Attribution(keystroke, None, False, 0.0)

    return Attribution(keystroke, finger, finger in keystroke.expected, margin)


def target_finger(expected: frozenset[Finger], used: Finger | None) -> Finger:
    if used is not None:
        if used in expected:
            return used
        same_hand = [finger for finger in expected if finger.hand is used.hand]
        if same_hand:
            return min(same_hand, key=FINGERS.index)
    return min(expected, key=FINGERS.index)


def summarise(attributions: Iterable[Attribution]) -> FingerReport:
    presses: Counter[Finger] = Counter()
    correct: Counter[Finger] = Counter()
    unattributed = 0

    for attribution in attributions:
        if attribution.finger is None:
            unattributed += 1
            continue
        finger = target_finger(attribution.keystroke.expected, attribution.finger)
        presses[finger] += 1
        if attribution.correct:
            correct[finger] += 1

    counts = tuple(
        FingerCount(finger, presses[finger], correct[finger])
        for finger in FINGERS
        if presses[finger]
    )
    return FingerReport(sum(presses.values()), sum(correct.values()), unattributed, counts)


def describe_key(character: str) -> str:
    return "space" if character == " " else f"'{character}'"


def feedback_message(attribution: Attribution) -> str:
    key = describe_key(attribution.keystroke.character)
    if attribution.finger is None:
        return f"{key}: no finger seen pressing"
    if attribution.correct:
        return f"{key}: {attribution.finger}"
    expected = " or ".join(
        str(finger) for finger in sorted(attribution.keystroke.expected, key=FINGERS.index)
    )
    return f"{key}: used {attribution.finger}, expected {expected}"


class PressAttributor:
    def __init__(self, lookahead: float = LOOKAHEAD_SECONDS) -> None:
        self._lookahead = lookahead
        self._snapshots: deque[LandmarkSnapshot] = deque(maxlen=SNAPSHOT_LIMIT)
        self._pending: deque[Keystroke] = deque(maxlen=PENDING_LIMIT)
        self._resolved: list[Attribution] = []

    @property
    def pending(self) -> int:
        return len(self._pending)

    @property
    def buffered(self) -> int:
        return len(self._snapshots)

    def record_keystroke(self, timestamp: float, character: str) -> bool:
        expected = expected_fingers(character)
        if not expected:
            return False
        self._pending.append(Keystroke(timestamp, character, expected))
        return True

    def record_snapshot(self, snapshot: LandmarkSnapshot) -> None:
        self._snapshots.append(snapshot)
        self._resolve(snapshot.timestamp - self._lookahead)
        self._trim(snapshot.timestamp)

    def flush(self) -> None:
        while self._pending:
            self._resolved.append(attribute(self._snapshots, self._pending.popleft()))

    def take(self) -> list[Attribution]:
        taken = self._resolved
        self._resolved = []
        return taken

    def reset(self) -> None:
        self._snapshots.clear()
        self._pending.clear()
        self._resolved = []

    def _resolve(self, horizon: float) -> None:
        while self._pending and self._pending[0].timestamp <= horizon:
            self._resolved.append(attribute(self._snapshots, self._pending.popleft()))

    def _trim(self, latest: float) -> None:
        oldest_needed = self._pending[0].timestamp if self._pending else latest
        horizon = oldest_needed - LOOKBACK_SECONDS
        while self._snapshots and self._snapshots[0].timestamp < horizon:
            self._snapshots.popleft()
