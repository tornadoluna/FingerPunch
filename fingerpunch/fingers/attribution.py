from __future__ import annotations

from collections import Counter, deque
from collections.abc import Iterable
from typing import NamedTuple

from fingerpunch.camera.landmarks import DetectedHand, LandmarkSnapshot
from fingerpunch.fingers.finger_map import (
    FINGERS,
    Digit,
    Finger,
    Hand,
    expected_fingers,
)
from fingerpunch.fingers.keyboard import (
    KeyboardMap,
    KeySample,
    fit_keyboard,
    key_position,
)

MAX_FRAME_GAP = 0.2
MAX_REACH = 1.0
MIN_LEAD = 0.3
MIN_PRESSES_FOR_ADVICE = 3
BUFFER_SECONDS = 1.0
PENDING_LIMIT = 256


class Position(NamedTuple):
    x: float
    y: float


class Keystroke(NamedTuple):
    timestamp: float
    character: str
    expected: Finger | None
    position: int | None = None
    intended: str | None = None

    @property
    def target(self) -> str:
        return self.character if self.intended is None else self.intended

    @property
    def wrong_key(self) -> bool:
        return self.target.lower() != self.character.lower()


class Attribution(NamedTuple):
    keystroke: Keystroke
    finger: Finger | None

    @property
    def judged(self) -> bool:
        return self.finger is not None or self.keystroke.wrong_key

    @property
    def wrong_finger(self) -> bool:
        return None not in (self.finger, self.keystroke.expected) and (
            self.finger != self.keystroke.expected
        )

    @property
    def correct(self) -> bool:
        return self.judged and not self.wrong_finger and not self.keystroke.wrong_key


class FingerCount(NamedTuple):
    finger: Finger
    presses: int
    correct: int

    @property
    def accuracy(self) -> float:
        return self.correct / self.presses * 100 if self.presses else 0.0


class KeySlip(NamedTuple):
    character: str
    expected: Finger
    used: Finger
    count: int


class FingerReport(NamedTuple):
    attributed: int
    correct: int
    unattributed: int
    fingers: tuple[FingerCount, ...]
    slips: tuple[KeySlip, ...] = ()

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


def _fingertips(snapshot: LandmarkSnapshot) -> dict[Finger, Position]:
    best: dict[Hand, DetectedHand] = {}
    for hand in snapshot.hands:
        current = best.get(hand.hand)
        if current is None or hand.confidence > current.confidence:
            best[hand.hand] = hand
    return {
        finger: Position(tip.x, tip.y)
        for hand in best.values()
        for finger, tip in hand.fingertips().items()
    }


class FingertipTrack:
    def __init__(self) -> None:
        self._snapshots: deque[LandmarkSnapshot] = deque()

    def __len__(self) -> int:
        return len(self._snapshots)

    @property
    def latest(self) -> float | None:
        return self._snapshots[-1].timestamp if self._snapshots else None

    def record(self, snapshot: LandmarkSnapshot) -> None:
        self._snapshots.append(snapshot)
        while self._snapshots[0].timestamp < snapshot.timestamp - BUFFER_SECONDS:
            self._snapshots.popleft()

    def clear(self) -> None:
        self._snapshots.clear()

    def at(self, timestamp: float) -> dict[Finger, Position]:
        before = after = None
        for snapshot in self._snapshots:
            if snapshot.timestamp <= timestamp:
                before = snapshot
            else:
                after = snapshot
                break
        if before is None or after is None:
            return {}

        gap = after.timestamp - before.timestamp
        if gap > MAX_FRAME_GAP:
            return {}

        share = (timestamp - before.timestamp) / gap
        starts, ends = _fingertips(before), _fingertips(after)
        return {
            finger: Position(
                start.x + (ends[finger].x - start.x) * share,
                start.y + (ends[finger].y - start.y) * share,
            )
            for finger, start in starts.items()
            if finger in ends
        }


def nearest_finger(
    keyboard: KeyboardMap, tips: dict[Finger, Position], keystroke: Keystroke
) -> Finger | None:
    key = key_position(keystroke.character)
    if key is None or not tips:
        return None

    reach = {finger: keyboard.distance(key, tip.x, tip.y) for finger, tip in tips.items()}
    ranked = sorted(reach, key=lambda finger: (reach[finger], FINGERS.index(finger)))
    nearest = ranked[0]
    if reach[nearest] > MAX_REACH:
        return None

    rivals = ranked[1:] if nearest == keystroke.expected else [keystroke.expected]
    for rival in rivals:
        if rival in reach and reach[rival] - reach[nearest] < MIN_LEAD:
            return None
    return nearest


def summarise(attributions: Iterable[Attribution]) -> FingerReport:
    presses: Counter[Finger] = Counter()
    correct: Counter[Finger] = Counter()
    slips: Counter[tuple[str, Finger, Finger]] = Counter()
    attributed = right = unattributed = 0

    for attribution in attributions:
        if not attribution.judged:
            unattributed += 1
            continue
        attributed += 1
        right += attribution.correct
        finger = attribution.keystroke.expected
        if finger is None:
            continue
        presses[finger] += 1
        correct[finger] += attribution.correct
        if attribution.wrong_finger:
            slips[attribution.keystroke.target.lower(), finger, attribution.finger] += 1

    counts = tuple(
        FingerCount(finger, presses[finger], correct[finger])
        for finger in FINGERS
        if presses[finger]
    )
    return FingerReport(
        attributed,
        right,
        unattributed,
        counts,
        tuple(KeySlip(*slip, count) for slip, count in slips.most_common()),
    )


def finger_advice(character: str, expected: Finger, used: Finger) -> str:
    return f"{character.upper()}: use your {expected}, not your {used}"


def key_name(character: str) -> str:
    return "Space" if character == " " else character.upper()


def feedback_message(attribution: Attribution) -> str:
    keystroke = attribution.keystroke
    if attribution.wrong_finger:
        return finger_advice(keystroke.target, keystroke.expected, attribution.finger)
    if keystroke.wrong_key:
        return f"Pressed {key_name(keystroke.character)} instead of {key_name(keystroke.target)}"
    if attribution.finger is None:
        return f"{keystroke.character.upper()}: could not see which finger you used"
    return f"{keystroke.character.upper()}: correct finger"


class PressAttributor:
    def __init__(self) -> None:
        self.keyboard: KeyboardMap | None = None
        self._track = FingertipTrack()
        self._pending: deque[Keystroke] = deque(maxlen=PENDING_LIMIT)
        self._resolved: list[Attribution] = []

    @property
    def pending(self) -> int:
        return len(self._pending)

    def record_keystroke(
        self,
        timestamp: float,
        character: str,
        position: int | None = None,
        intended: str | None = None,
    ) -> bool:
        if self.keyboard is None:
            return False
        fingers = expected_fingers(character if intended is None else intended)
        expected = next(iter(fingers)) if len(fingers) == 1 else None
        keystroke = Keystroke(timestamp, character, expected, position, intended)
        if not keystroke.wrong_key and key_position(character) is None:
            return False
        self._pending.append(keystroke)
        return True

    def record_snapshot(self, snapshot: LandmarkSnapshot) -> None:
        self._track.record(snapshot)
        while self._pending and self._pending[0].timestamp < snapshot.timestamp:
            self._resolve(self._pending.popleft())

    def flush(self) -> None:
        latest = self._track.latest
        while self._pending:
            keystroke = self._pending.popleft()
            unseen = latest is None or keystroke.timestamp - latest > MAX_FRAME_GAP
            if unseen or keystroke.wrong_key:
                self._resolved.append(Attribution(keystroke, None))

    def take(self) -> list[Attribution]:
        taken = self._resolved
        self._resolved = []
        return taken

    def reset(self) -> None:
        self._track.clear()
        self._pending.clear()
        self._resolved = []

    def _resolve(self, keystroke: Keystroke) -> None:
        finger = None
        if self.keyboard is not None:
            finger = nearest_finger(self.keyboard, self._track.at(keystroke.timestamp), keystroke)
        self._resolved.append(Attribution(keystroke, finger))


def calibration_finger(character: str) -> Finger:
    (expected,) = expected_fingers(character)
    return Finger(expected.hand, Digit.INDEX)


class KeyboardCalibrator:
    def __init__(self, keys: str) -> None:
        self.keys = keys
        self.samples: list[KeySample] = []
        self._track = FingertipTrack()
        self._pending: deque[Keystroke] = deque()
        self._position = 0

    @property
    def position(self) -> int:
        return self._position

    @property
    def target(self) -> str | None:
        return self.keys[self._position] if self._position < len(self.keys) else None

    @property
    def is_finished(self) -> bool:
        return self.target is None and not self._pending

    def record_keystroke(self, timestamp: float, character: str) -> bool:
        target = self.target
        if target is None or character.lower() != target:
            return False
        self._pending.append(Keystroke(timestamp, target, calibration_finger(target)))
        self._position += 1
        return True

    def record_snapshot(self, snapshot: LandmarkSnapshot) -> None:
        self._track.record(snapshot)
        while self._pending and self._pending[0].timestamp < snapshot.timestamp:
            keystroke = self._pending.popleft()
            tip = self._track.at(keystroke.timestamp).get(keystroke.expected)
            if tip is not None:
                self.samples.append(KeySample(keystroke.character, tip.x, tip.y))

    def keyboard(self) -> KeyboardMap | None:
        return fit_keyboard(self.samples)
