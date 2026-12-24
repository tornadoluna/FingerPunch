from __future__ import annotations

from typing import NamedTuple

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from fingerpunch.fingers.attribution import Attribution, feedback_message
from fingerpunch.fingers.finger_map import (
    FINGERS,
    Digit,
    Finger,
    Hand,
    expected_fingers,
    shift_finger,
)
from fingerpunch.fingers.keyboard import KEY_POSITIONS
from fingerpunch.ui import styles
from fingerpunch.ui.palette import FINGER_LETTERS, STANDARD, Palette

KEY_SIZE = 26.0
KEY_GAP = 3.0
KEY_RADIUS = 5.0
HAND_WIDTH = 80.0
HAND_GAP = 12.0
KEYBOARD_LEFT = HAND_WIDTH + HAND_GAP
KEYBOARD_COLUMNS = 12.5
LEFT_MARGIN_COLUMNS = 0.75
VIEW_WIDTH = int(2 * KEYBOARD_LEFT + KEYBOARD_COLUMNS * KEY_SIZE)
VIEW_HEIGHT = 118
KEYBOARD_TOP = 7.0
FINGER_WIDTH = 13.0
OUTLINE_WIDTH = 2.0
DIM_STRENGTH = 0.3
MISTAKE_MS = 3000

MARKER_INSET = 2.0
LEFT_HAND_LINES: dict[Digit, tuple[float, float, float, float]] = {
    Digit.PINKY: (9.0, 72.0, 9.0, 36.0),
    Digit.RING: (25.0, 68.0, 25.0, 19.0),
    Digit.MIDDLE: (41.0, 68.0, 41.0, 11.0),
    Digit.INDEX: (57.0, 70.0, 57.0, 21.0),
    Digit.THUMB: (54.0, 96.0, 72.0, 72.0),
}
LEFT_PALM = QRectF(2.5, 64.0, 61.0, 46.0)

NO_KEY_TITLE = "Nothing left to type"
FIX_TITLE = "Go back and fix the letters in red"
EITHER_THUMB = "Either thumb"


class SpecialKey(NamedTuple):
    column: float
    row: int
    columns: float


SHIFT_KEYS: dict[Hand, SpecialKey] = {
    Hand.LEFT: SpecialKey(-0.75, 2, 1.5),
    Hand.RIGHT: SpecialKey(10.75, 2, 1.0),
}
SPACE_KEY = SpecialKey(2.75, 3, 5.0)


class KeyPrompt(NamedTuple):
    title: str
    finger: str


def _capitalised(text: str) -> str:
    return text[:1].upper() + text[1:]


def key_prompt(character: str) -> KeyPrompt:
    fingers = expected_fingers(character)
    if character == " ":
        return KeyPrompt("Next key: Space", EITHER_THUMB)
    if not fingers:
        return KeyPrompt(f"Next key: {character}", "")
    (finger,) = fingers
    holder = shift_finger(character)
    shift = f"Shift ({holder}) + " if holder is not None else ""
    return KeyPrompt(f"Next key: {shift}{character.upper()}", f"{_capitalised(str(finger))} finger")


def key_rect(character: str) -> QRectF | None:
    if character == " ":
        return _rect(*SPACE_KEY)
    position = KEY_POSITIONS.get(character.lower())
    return None if position is None else _rect(position.column, position.row, 1.0)


def shift_rect(hand: Hand) -> QRectF:
    return _rect(*SHIFT_KEYS[hand])


def _rect(column: float, row: float, columns: float) -> QRectF:
    return QRectF(
        KEYBOARD_LEFT + (column + LEFT_MARGIN_COLUMNS) * KEY_SIZE,
        KEYBOARD_TOP + row * KEY_SIZE,
        columns * KEY_SIZE - KEY_GAP,
        KEY_SIZE - KEY_GAP,
    )


def finger_line(finger: Finger) -> tuple[QPointF, QPointF]:
    x1, y1, x2, y2 = LEFT_HAND_LINES[finger.digit]
    if finger.hand is Hand.RIGHT:
        x1, x2 = VIEW_WIDTH - x1, VIEW_WIDTH - x2
    return QPointF(x1, y1), QPointF(x2, y2)


def _palm(hand: Hand) -> QRectF:
    if hand is Hand.LEFT:
        return LEFT_PALM
    return QRectF(
        VIEW_WIDTH - LEFT_PALM.right(), LEFT_PALM.top(), LEFT_PALM.width(), LEFT_PALM.height()
    )


def finger_color(finger: Finger, active: bool, palette: Palette = STANDARD) -> QColor:
    color = QColor(palette.fingers[finger.digit])
    if active:
        return color
    base = QColor(styles.BG_SURFACE)
    return QColor(
        *(
            round(low + (high - low) * DIM_STRENGTH)
            for low, high in zip(base.getRgb()[:3], color.getRgb()[:3], strict=True)
        )
    )


class GuideView(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(VIEW_WIDTH, VIEW_HEIGHT)
        self.target: str | None = None
        self.mistake: Attribution | None = None
        self.palette = STANDARD

    def set_palette(self, palette: Palette) -> None:
        self.palette = palette
        self.update()

    def show_target(self, character: str | None) -> None:
        if character != self.target:
            self.target = character
            self.update()

    def show_mistake(self, attribution: Attribution | None) -> None:
        if attribution != self.mistake:
            self.mistake = attribution
            self.update()

    def active_fingers(self) -> frozenset[Finger]:
        if self.target is None:
            return frozenset()
        holder = shift_finger(self.target)
        return expected_fingers(self.target) | ({holder} if holder is not None else set())

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        self._draw_keys(painter)
        for hand in Hand:
            self._draw_hand(painter, hand)
        painter.end()

    def _draw_keys(self, painter: QPainter) -> None:
        target = None if self.target is None else self.target.lower()
        pressed = None if self.mistake is None else self.mistake.keystroke.character.lower()
        for character in (*KEY_POSITIONS, " "):
            finger = min(expected_fingers(character), key=FINGERS.index)
            self._draw_key(
                painter,
                key_rect(character),
                "space" if character == " " else character.upper(),
                finger,
                character == target,
                character == pressed,
            )
        holder = None if self.target is None else shift_finger(self.target)
        for hand in Hand:
            finger = Finger(hand, Digit.PINKY)
            label = "shift" if hand is Hand.LEFT else "⇧"
            self._draw_key(painter, shift_rect(hand), label, finger, finger == holder, False)

    def _draw_key(
        self, painter: QPainter, rect: QRectF, label: str, finger: Finger, active: bool, wrong: bool
    ) -> None:
        painter.setPen(QPen(QColor(self.palette.incorrect), OUTLINE_WIDTH) if wrong else Qt.NoPen)
        painter.setBrush(finger_color(finger, active, self.palette))
        painter.drawRoundedRect(rect, KEY_RADIUS, KEY_RADIUS)
        weight = QFont.Weight.Bold if active else QFont.Weight.Normal
        ink = QColor(styles.BG_WINDOW if active else styles.TEXT_PRIMARY)
        painter.setFont(styles.ui_font(9 if len(label) == 1 else 7, weight))
        painter.setPen(ink)
        painter.drawText(rect, Qt.AlignCenter, label)
        if self.palette.markers:
            painter.setFont(styles.ui_font(5, QFont.Weight.Bold))
            painter.drawText(
                rect.adjusted(0, 0, -MARKER_INSET, 0),
                Qt.AlignRight | Qt.AlignBottom,
                FINGER_LETTERS[finger.digit],
            )

    def _draw_hand(self, painter: QPainter, hand: Hand) -> None:
        active = self.active_fingers()
        used = None if self.mistake is None else self.mistake.finger

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(styles.BORDER))
        palm = _palm(hand)
        painter.drawRoundedRect(palm, 14, 14)
        for digit in Digit:
            finger = Finger(hand, digit)
            start, end = finger_line(finger)
            if finger == used:
                self._draw_finger(
                    painter,
                    start,
                    end,
                    QColor(self.palette.incorrect),
                    FINGER_WIDTH + 2 * OUTLINE_WIDTH,
                )
            self._draw_finger(
                painter, start, end, finger_color(finger, finger in active, self.palette), FINGER_WIDTH
            )
            if self.palette.markers:
                self._draw_marker(painter, end, digit, finger in active)
        painter.setFont(styles.ui_font(8, QFont.Weight.DemiBold))
        painter.setPen(QColor(styles.TEXT_SECONDARY))
        painter.drawText(
            palm.adjusted(0, 14, 0, 0), Qt.AlignCenter, _capitalised(hand.value)
        )

    @staticmethod
    def _draw_marker(painter: QPainter, tip: QPointF, digit: Digit, active: bool) -> None:
        painter.setFont(styles.ui_font(6, QFont.Weight.Bold))
        painter.setPen(QColor(styles.BG_WINDOW if active else styles.TEXT_PRIMARY))
        box = QRectF(tip.x() - FINGER_WIDTH / 2, tip.y() - FINGER_WIDTH / 2, FINGER_WIDTH, FINGER_WIDTH)
        painter.drawText(box, Qt.AlignCenter, FINGER_LETTERS[digit])

    @staticmethod
    def _draw_finger(
        painter: QPainter, start: QPointF, end: QPointF, color: QColor, width: float
    ) -> None:
        painter.setPen(QPen(color, width, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(start, end)


class FingerGuide(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._hint = ""
        self._checked = 0
        self._correct = 0
        self._mistake_timer = QTimer(self)
        self._mistake_timer.setSingleShot(True)
        self._mistake_timer.setInterval(MISTAKE_MS)
        self._mistake_timer.timeout.connect(self._end_mistake)
        self.palette = STANDARD

        self.view = GuideView()
        self.title = self._label(11, QFont.Weight.Normal, styles.TEXT_SECONDARY)
        self.finger = self._label(16, QFont.Weight.Bold, styles.TEXT_PRIMARY)
        self.feedback = self._label(11, QFont.Weight.DemiBold, styles.TEXT_MUTED)
        self.feedback.setWordWrap(True)
        self.feedback.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.tally = self._label(10, QFont.Weight.Normal, styles.TEXT_MUTED)

        column = QVBoxLayout()
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        column.addWidget(self.title)
        column.addWidget(self.finger)
        column.addWidget(self.feedback, 1)
        column.addWidget(self.tally)

        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(self.view)
        layout.addLayout(column, 1)
        self.setLayout(layout)
        self.setFixedHeight(VIEW_HEIGHT)

    @staticmethod
    def _label(size: int, weight: QFont.Weight, color: str) -> QLabel:
        label = QLabel()
        label.setFont(styles.ui_font(size, weight))
        label.setStyleSheet(styles.label_style(color))
        return label

    def show_next(self, character: str) -> None:
        prompt = key_prompt(character)
        self.view.show_target(character)
        self.title.setText(prompt.title)
        self.finger.setText(prompt.finger)

    def show_end(self, finished: bool) -> None:
        self.view.show_target(None)
        self.title.setText(NO_KEY_TITLE if finished else FIX_TITLE)
        self.finger.setText("")

    def set_palette(self, palette: Palette) -> None:
        self.palette = palette
        self.view.set_palette(palette)

    def set_hint(self, hint: str) -> None:
        self._hint = hint
        self._end_mistake()

    def show_press(self, attribution: Attribution) -> None:
        if attribution.judged:
            self._checked += 1
            self._correct += attribution.correct
            self.tally.setText(f"Correct finger: {self._correct} of {self._checked}")
            if not attribution.correct:
                self._set_feedback(feedback_message(attribution), self.palette.incorrect)
                self.view.show_mistake(attribution)
                self._mistake_timer.start()
                return
        if self._mistake_timer.isActive():
            return
        color = self.palette.correct if attribution.correct else styles.TEXT_MUTED
        self._set_feedback(feedback_message(attribution), color)

    def reset(self) -> None:
        self._checked = 0
        self._correct = 0
        self.tally.setText("")
        self._end_mistake()

    def _end_mistake(self) -> None:
        self._mistake_timer.stop()
        self.view.show_mistake(None)
        self._set_feedback(self._hint, styles.TEXT_MUTED)

    def _set_feedback(self, message: str, color: str) -> None:
        self.feedback.setText(message)
        self.feedback.setStyleSheet(styles.label_style(color))
