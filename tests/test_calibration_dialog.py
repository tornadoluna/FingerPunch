import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog

from fingerpunch.camera.attribution import calibration_finger
from fingerpunch.camera.landmarks import LandmarkSnapshot
from fingerpunch.ui.calibration_dialog import (
    CALIBRATION_KEYS,
    FAILED_MESSAGE,
    CalibrationDialog,
)
from tests.hands import pressing


@pytest.fixture
def dialog(qapp):
    widget = CalibrationDialog()
    yield widget
    widget.deleteLater()


def press_all(dialog, visible=True):
    for index, key in enumerate(CALIBRATION_KEYS):
        at = 10.0 + index
        dialog.receive_key(key, at)
        for item in pressing(calibration_finger(key), key, at):
            dialog.receive_landmarks(item if visible else LandmarkSnapshot(item.timestamp, ()))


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


class TestFinishing:
    def test_a_good_run_is_accepted_with_a_keyboard(self, dialog):
        press_all(dialog)

        assert dialog.result() == QDialog.Accepted
        assert dialog.keyboard is not None

    def test_a_run_the_camera_could_not_see_explains_itself(self, dialog):
        press_all(dialog, visible=False)

        assert dialog.result() != QDialog.Accepted
        assert dialog.keyboard is None
        assert dialog.progress.text() == FAILED_MESSAGE

    def test_frames_after_a_failed_run_change_nothing(self, dialog):
        press_all(dialog, visible=False)

        dialog.receive_landmarks(LandmarkSnapshot(99.0, ()))

        assert dialog.progress.text() == FAILED_MESSAGE

    def test_starting_over_after_a_failure_can_succeed(self, dialog):
        press_all(dialog, visible=False)

        dialog.restart_button.click()
        assert dialog.key.text() == CALIBRATION_KEYS[0].upper()
        press_all(dialog)

        assert dialog.keyboard is not None

    def test_cancelling_leaves_no_keyboard(self, dialog):
        dialog.cancel_button.click()

        assert dialog.result() == QDialog.Rejected
        assert dialog.keyboard is None
