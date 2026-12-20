from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from fingerpunch.camera.attribution import KeyboardCalibrator, calibration_finger
from fingerpunch.camera.keyboard import KeyboardMap
from fingerpunch.camera.landmarks import LandmarkSnapshot
from fingerpunch.finger_map import Hand
from fingerpunch.ui import styles
from fingerpunch.ui.widgets import TypingInput

CALIBRATION_KEYS = "fjqpa;zmtucl"
INSTRUCTION = (
    "Press each key as it appears, using the index finger named below it. Keep both"
    " hands in view of the camera."
)
WAITING_MESSAGE = "Waiting for the camera..."
BOTH_HANDS_MESSAGE = "Both hands are in view"
FAILED_MESSAGE = (
    "The key positions did not line up. Check that the camera can see your fingertips"
    " and knuckles, then start over."
)


class CalibrationDialog(QDialog):
    def __init__(self, parent: QWidget | None = None, keys: str = CALIBRATION_KEYS) -> None:
        super().__init__(parent)
        self._keys = keys
        self._calibrator = KeyboardCalibrator(keys)
        self._visible: frozenset[Hand] = frozenset()
        self.keyboard: KeyboardMap | None = None

        self.setWindowTitle("Calibrate Keys")
        self.setModal(True)
        self.setStyleSheet(styles.WINDOW_STYLE)
        self.setMinimumWidth(460)

        self.instruction = self._label(12, styles.TEXT_SECONDARY)
        self.instruction.setText(INSTRUCTION)
        self.preview = self._label(11, styles.TEXT_MUTED)
        self.hands = self._label(12, styles.TEXT_MUTED, QFont.Weight.DemiBold)
        self.hands.setText(WAITING_MESSAGE)
        self.key = self._label(40, styles.TEXT_PRIMARY, QFont.Weight.Bold)
        self.finger = self._label(16, styles.ACCENT, QFont.Weight.DemiBold)
        self.progress = self._label(11, styles.TEXT_MUTED)

        self.keys_input = TypingInput()
        self.keys_input.setReadOnly(True)
        self.keys_input.setFixedHeight(48)
        self.keys_input.setStyleSheet(styles.text_surface_style(padding=8))
        self.keys_input.setPlaceholderText("Click here if your key presses are not noticed")
        self.keys_input.key_pressed.connect(self.receive_key)

        self.restart_button = self._button("Start Over")
        self.restart_button.clicked.connect(self.restart)
        self.cancel_button = self._button("Cancel")
        self.cancel_button.clicked.connect(self.reject)

        buttons = QHBoxLayout()
        buttons.setSpacing(12)
        buttons.addStretch()
        buttons.addWidget(self.restart_button)
        buttons.addWidget(self.cancel_button)

        layout = QVBoxLayout()
        layout.setSpacing(14)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.addWidget(self.instruction)
        layout.addWidget(self.preview)
        layout.addWidget(self.hands)
        layout.addWidget(self.key)
        layout.addWidget(self.finger)
        layout.addWidget(self.progress)
        layout.addWidget(self.keys_input)
        layout.addLayout(buttons)
        self.setLayout(layout)
        self.restart()

    @staticmethod
    def _label(
        size: int, color: str, weight: QFont.Weight = QFont.Weight.Normal
    ) -> QLabel:
        label = QLabel()
        label.setFont(styles.ui_font(size, weight))
        label.setStyleSheet(styles.label_style(color))
        label.setAlignment(Qt.AlignCenter)
        label.setWordWrap(True)
        return label

    @staticmethod
    def _button(text: str) -> QPushButton:
        button = QPushButton(text)
        button.setFont(styles.ui_font(12, QFont.Weight.DemiBold))
        button.setStyleSheet(styles.secondary_button_style())
        button.setAutoDefault(False)
        return button

    def restart(self) -> None:
        self._calibrator = KeyboardCalibrator(self._keys)
        self.progress.setStyleSheet(styles.label_style(styles.TEXT_MUTED))
        self._show_target()
        self.keys_input.setFocus()

    def _show_target(self) -> None:
        target = self._calibrator.target
        if target is None:
            return
        self.key.setText(target.upper())
        self.finger.setText(f"{calibration_finger(target)} finger")
        self.progress.setText(f"Key {self._calibrator.position + 1} of {len(self._keys)}")

    def receive_key(self, character: str, timestamp: float) -> None:
        target = self._calibrator.target
        if target is None or calibration_finger(target).hand not in self._visible:
            return
        if self._calibrator.record_keystroke(timestamp, character):
            self._show_target()

    def show_preview(self, picture: QPixmap) -> None:
        self.preview.setPixmap(picture)

    def _show_hands(self, visible: frozenset[Hand]) -> None:
        self._visible = visible
        missing = [hand.value for hand in Hand if hand not in visible]
        if missing:
            self.hands.setText(f"Move your {' and '.join(missing)} hand into view")
            self.hands.setStyleSheet(styles.label_style(styles.WARNING))
        else:
            self.hands.setText(BOTH_HANDS_MESSAGE)
            self.hands.setStyleSheet(styles.label_style(styles.SUCCESS))

    def receive_landmarks(self, snapshot: LandmarkSnapshot) -> None:
        self._show_hands(frozenset(hand.hand for hand in snapshot.hands))
        if self._calibrator.is_finished:
            return
        self._calibrator.record_snapshot(snapshot)
        if self._calibrator.is_finished:
            self._finish()

    def _finish(self) -> None:
        self.keyboard = self._calibrator.keyboard()
        if self.keyboard is not None:
            self.accept()
            return
        self.key.setText("")
        self.finger.setText("")
        self.progress.setText(FAILED_MESSAGE)
        self.progress.setStyleSheet(styles.label_style(styles.WARNING))
