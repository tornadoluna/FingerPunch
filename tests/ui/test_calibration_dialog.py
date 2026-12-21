import pytest
from PySide6.QtGui import QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog

from fingerpunch.camera.landmarks import LandmarkSnapshot
from fingerpunch.fingers.attribution import calibration_finger
from fingerpunch.fingers.finger_map import Hand
from fingerpunch.ui.calibration_dialog import (
    BOTH_HANDS_MESSAGE,
    CALIBRATION_KEYS,
    FAILED_MESSAGE,
    WAITING_MESSAGE,
    CalibrationDialog,
)
from tests.hands import pressing, snapshot


@pytest.fixture
def dialog(qapp):
    widget = CalibrationDialog()
    widget.receive_landmarks(snapshot(1.0))
    yield widget
    widget.deleteLater()


def press_all(dialog, moving=True):
    for index, key in enumerate(CALIBRATION_KEYS):
        at = 10.0 + index
        dialog.receive_key(key, at)
        for item in pressing(calibration_finger(key) if moving else None, key, at):
            dialog.receive_landmarks(item)


class TestPrompting:
    def test_it_opens_on_the_first_key(self, dialog):
        assert dialog.key.text() == CALIBRATION_KEYS[0].upper()
        assert dialog.finger.text() == "left index finger"
        assert dialog.progress.text() == f"Key 1 of {len(CALIBRATION_KEYS)}"

    def test_the_right_key_moves_on(self, dialog):
        QTest.keyClicks(dialog.keys_input, CALIBRATION_KEYS[0])

        assert dialog.key.text() == CALIBRATION_KEYS[1].upper()
        assert dialog.finger.text() == "right index finger"

    def test_another_key_does_not(self, dialog):
        QTest.keyClicks(dialog.keys_input, "x")

        assert dialog.key.text() == CALIBRATION_KEYS[0].upper()


class TestHandsInView:
    def test_it_waits_for_the_first_picture(self, qapp):
        widget = CalibrationDialog()

        widget.receive_key(CALIBRATION_KEYS[0], 1.0)

        assert widget.hands.text() == WAITING_MESSAGE
        assert widget.key.text() == CALIBRATION_KEYS[0].upper()
        widget.deleteLater()

    def test_both_hands_are_confirmed(self, dialog):
        assert dialog.hands.text() == BOTH_HANDS_MESSAGE

    def test_a_missing_hand_is_named(self, dialog):
        dialog.receive_landmarks(snapshot(2.0, sides=(Hand.LEFT,)))

        assert dialog.hands.text() == "Move your right hand into view"

    def test_both_missing_hands_are_named(self, dialog):
        dialog.receive_landmarks(LandmarkSnapshot(2.0, ()))

        assert dialog.hands.text() == "Move your left and right hand into view"

    def test_a_key_is_not_taken_while_its_hand_is_missing(self, dialog):
        dialog.receive_landmarks(snapshot(2.0, sides=(Hand.RIGHT,)))
        dialog.receive_key(CALIBRATION_KEYS[0], 2.0)
        assert dialog.key.text() == CALIBRATION_KEYS[0].upper()

        dialog.receive_landmarks(snapshot(3.0, sides=(Hand.LEFT,)))
        dialog.receive_key(CALIBRATION_KEYS[0], 3.0)
        assert dialog.key.text() == CALIBRATION_KEYS[1].upper()

    def test_the_camera_picture_is_shown(self, dialog):
        picture = QPixmap(32, 18)

        dialog.show_preview(picture)

        assert dialog.preview.pixmap().size() == picture.size()


class TestFinishing:
    def test_a_good_run_is_accepted_with_a_keyboard(self, dialog):
        press_all(dialog)

        assert dialog.result() == QDialog.Accepted
        assert dialog.keyboard is not None

    def test_a_run_that_does_not_line_up_explains_itself(self, dialog):
        press_all(dialog, moving=False)

        assert dialog.result() != QDialog.Accepted
        assert dialog.keyboard is None
        assert dialog.progress.text() == FAILED_MESSAGE

    def test_frames_after_a_failed_run_change_nothing(self, dialog):
        press_all(dialog, moving=False)

        dialog.receive_landmarks(LandmarkSnapshot(99.0, ()))

        assert dialog.progress.text() == FAILED_MESSAGE

    def test_starting_over_after_a_failure_can_succeed(self, dialog):
        press_all(dialog, moving=False)

        dialog.restart_button.click()
        assert dialog.key.text() == CALIBRATION_KEYS[0].upper()
        press_all(dialog)

        assert dialog.keyboard is not None

    def test_cancelling_leaves_no_keyboard(self, dialog):
        dialog.cancel_button.click()

        assert dialog.result() == QDialog.Rejected
        assert dialog.keyboard is None
