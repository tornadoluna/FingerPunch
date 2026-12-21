import time

import numpy as np
import pytest
from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtWidgets import QDialog

from fingerpunch.camera.devices import CameraDevice
from fingerpunch.camera.image import frame_to_image
from fingerpunch.camera.landmarks import LandmarkSnapshot
from fingerpunch.camera.source import Frame
from fingerpunch.ui import camera_panel
from fingerpunch.ui.camera_panel import (
    LIVE_MESSAGE,
    NO_DEVICES_MESSAGE,
    OFF_MESSAGE,
    START_LABEL,
    STARTING_MESSAGE,
    STOP_LABEL,
    CameraPanel,
)
from tests.hands import KEYBOARD


class FakeController(QObject):
    frame_ready = Signal(object)
    landmarks_ready = Signal(object)
    failed = Signal(str)

    def __init__(self):
        super().__init__()
        self.started = 0
        self.stopped = 0

    def start(self):
        self.started += 1

    def stop(self):
        self.stopped += 1


def a_frame(width=4, height=3):
    data = np.zeros((height, width, 3), dtype=np.uint8)
    data[0, 0] = (255, 0, 0)
    return Frame(time.monotonic(), width, height, data)


class FakeSettings:
    def __init__(self, stored=None):
        self.stored = dict(stored or {})

    def get_setting(self, key, default=None):
        return self.stored.get(key, default)

    def save_setting(self, key, value):
        self.stored[key] = value


@pytest.fixture
def panel(qapp, monkeypatch):
    monkeypatch.setattr(camera_panel, "is_downloaded", lambda: True)
    controllers = []

    def factory(device_index, resolution):
        controller = FakeController()
        controller.device_index = device_index
        controller.resolution = resolution
        controllers.append(controller)
        return controller

    widget = CameraPanel(controller_factory=factory, probe=lambda: [CameraDevice(i, 640, 480) for i in (0, 1, 2)])
    widget._controllers = controllers
    widget._fake = controllers[0]
    yield widget
    widget.shutdown()
    widget.deleteLater()


class TestStartupNaming:
    def test_the_saved_device_is_named_without_opening_it(self, qapp, monkeypatch):
        monkeypatch.setattr(camera_panel, "device_name", lambda index: "C505 HD Webcam")
        settings = FakeSettings({"camera_device_index": 2})

        widget = CameraPanel(
            settings=settings,
            controller_factory=lambda i, r: FakeController(),
            probe=list,
        )

        assert widget.device_combo.currentText() == "C505 HD Webcam"
        widget.deleteLater()

    def test_an_unnamed_device_falls_back_to_its_index(self, qapp, monkeypatch):
        monkeypatch.setattr(camera_panel, "device_name", lambda index: None)
        settings = FakeSettings({"camera_device_index": 3})

        widget = CameraPanel(
            settings=settings,
            controller_factory=lambda i, r: FakeController(),
            probe=list,
        )

        assert widget.device_combo.currentText() == "Camera 3"
        widget.deleteLater()

    def test_naming_at_startup_opens_no_device(self, qapp, monkeypatch):
        opened = []
        monkeypatch.setattr(camera_panel, "device_name", lambda index: opened.append(index) or "Cam")

        widget = CameraPanel(
            controller_factory=lambda i, r: FakeController(), probe=list
        )

        assert opened == [0]
        widget.deleteLater()


class TestDeviceSelection:
    def test_it_starts_on_the_saved_device(self, qapp):
        settings = FakeSettings({"camera_device_index": 2})
        seen = []

        widget = CameraPanel(
            settings=settings,
            controller_factory=lambda i, r: seen.append(i) or FakeController(),
            probe=list,
        )

        assert widget.device_index == 2
        assert seen == [2]
        widget.deleteLater()

    def test_it_defaults_to_the_first_device(self, panel):
        assert panel.device_index == 0

    def test_detecting_lists_every_camera_found(self, panel):
        panel.detect_devices()

        labels = [panel.device_combo.itemText(i) for i in range(panel.device_combo.count())]
        assert labels == ["Camera 0", "Camera 1", "Camera 2"]

    def test_detecting_nothing_reports_it(self, qapp):
        widget = CameraPanel(controller_factory=lambda i, r: FakeController(), probe=list)

        widget.detect_devices()

        assert widget.status.text() == NO_DEVICES_MESSAGE
        widget.deleteLater()

    def test_choosing_a_device_rebuilds_the_controller_for_it(self, panel):
        panel.detect_devices()

        panel.device_combo.setCurrentIndex(1)

        assert panel.device_index == 1
        assert panel._controllers[-1].device_index == 1

    def test_choosing_a_device_is_remembered(self, qapp):
        settings = FakeSettings()
        widget = CameraPanel(
            settings=settings,
            controller_factory=lambda i, r: FakeController(),
            probe=lambda: [CameraDevice(i, 640, 480) for i in (0, 1)],
        )
        widget.detect_devices()

        widget.device_combo.setCurrentIndex(1)

        assert settings.stored["camera_device_index"] == 1
        widget.deleteLater()

    def test_switching_device_while_live_restarts_on_the_new_one(self, panel):
        panel.detect_devices()
        panel.toggle.setChecked(True)
        assert panel._controllers[0].started == 1

        panel.device_combo.setCurrentIndex(2)

        assert panel._controllers[0].stopped == 1
        assert panel._controllers[-1].device_index == 2
        assert panel._controllers[-1].started == 1

    def test_switching_device_while_off_does_not_start_it(self, panel):
        panel.detect_devices()

        panel.device_combo.setCurrentIndex(1)

        assert panel._controllers[-1].started == 0

    def test_detecting_keeps_the_current_device_when_still_present(self, panel):
        panel.detect_devices()
        panel.device_combo.setCurrentIndex(2)
        before = panel.device_index

        panel.detect_devices()

        assert panel.device_index == before

    def test_a_vanished_device_falls_back_to_the_first_found(self, qapp):
        settings = FakeSettings({"camera_device_index": 7})
        widget = CameraPanel(
            settings=settings,
            controller_factory=lambda i, r: FakeController(),
            probe=lambda: [CameraDevice(i, 640, 480) for i in (0, 1)],
        )

        widget.detect_devices()

        assert widget.device_index == 0
        widget.deleteLater()


class TestResolution:
    def test_it_defaults_to_seven_twenty(self, panel):
        assert panel.resolution == (1280, 720)

    def test_the_controller_is_built_with_the_resolution(self, panel):
        assert panel._controllers[0].resolution == (1280, 720)

    def test_a_saved_resolution_is_used(self, qapp):
        settings = FakeSettings({"camera_resolution": [1920, 1080]})
        seen = []

        widget = CameraPanel(
            settings=settings,
            controller_factory=lambda i, r: seen.append(r) or FakeController(),
            probe=list,
        )

        assert widget.resolution == (1920, 1080)
        assert seen == [(1920, 1080)]
        widget.deleteLater()

    def test_choosing_a_resolution_rebuilds_the_controller(self, panel):
        panel.resolution_combo.setCurrentIndex(0)

        assert panel.resolution == (640, 480)
        assert panel._controllers[-1].resolution == (640, 480)

    def test_choosing_a_resolution_is_remembered(self, qapp):
        settings = FakeSettings()
        widget = CameraPanel(
            settings=settings,
            controller_factory=lambda i, r: FakeController(),
            probe=list,
        )

        widget.resolution_combo.setCurrentIndex(2)

        assert settings.stored["camera_resolution"] == [1920, 1080]
        widget.deleteLater()

    def test_changing_resolution_while_live_restarts_the_camera(self, panel):
        panel.toggle.setChecked(True)
        assert panel._controllers[0].started == 1

        panel.resolution_combo.setCurrentIndex(0)

        assert panel._controllers[0].stopped == 1
        assert panel._controllers[-1].started == 1

    def test_a_nonsense_saved_resolution_falls_back(self, qapp):
        settings = FakeSettings({"camera_resolution": "big"})

        widget = CameraPanel(
            settings=settings,
            controller_factory=lambda i, r: FakeController(),
            probe=list,
        )

        assert widget.resolution == (1280, 720)
        widget.deleteLater()


class TestControllerSubstitution:
    def test_the_default_controller_is_resolved_at_construction_time(self, qapp, monkeypatch):
        created = []
        monkeypatch.setattr(
            camera_panel,
            "_default_controller_factory",
            lambda index, resolution: created.append(index) or FakeController(),
        )

        widget = CameraPanel()

        assert created == [0]
        widget.deleteLater()

    def test_the_suite_cannot_reach_a_real_camera(self):
        from fingerpunch.camera import source

        with pytest.raises(AssertionError, match="real camera"):
            source.load_opencv()


class TestDefaultState:
    def test_the_camera_starts_disabled(self, panel):
        assert panel.is_enabled is False
        assert panel._fake.started == 0

    def test_no_preview_is_shown_until_enabled(self, panel):
        assert panel.preview.isVisibleTo(panel) is False

    def test_the_status_says_the_camera_is_off(self, panel):
        assert panel.status.text() == OFF_MESSAGE


class TestEnabling:
    def test_enabling_starts_the_controller(self, panel):
        panel.toggle.setChecked(True)

        assert panel._fake.started == 1

    def test_enabling_shows_the_preview_and_a_starting_message(self, panel):
        panel.toggle.setChecked(True)

        assert panel.preview.isVisibleTo(panel) is True
        assert panel.status.text() == STARTING_MESSAGE

    def test_the_button_offers_to_stop_while_running(self, panel):
        assert panel.toggle.text() == START_LABEL

        panel.toggle.setChecked(True)
        assert panel.toggle.text() == STOP_LABEL

        panel.toggle.setChecked(False)
        assert panel.toggle.text() == START_LABEL

    def test_the_tracking_buttons_only_work_while_running(self, panel):
        buttons = [panel.check_button, panel.calibrate_button]
        assert [button.isEnabled() for button in buttons] == [False, False]

        panel.toggle.setChecked(True)
        assert [button.isEnabled() for button in buttons] == [True, True]

        panel.toggle.setChecked(False)
        assert [button.isEnabled() for button in buttons] == [False, False]

    def test_clicking_the_buttons_leaves_the_cursor_in_the_text(self, panel):
        buttons = [panel.toggle, panel.check_button, panel.calibrate_button]

        assert all(button.focusPolicy() == Qt.TabFocus for button in buttons)


class TestFrames:
    def test_a_frame_is_shown_in_the_preview(self, panel):
        panel.toggle.setChecked(True)

        panel._fake.frame_ready.emit(a_frame(320, 180))

        assert panel.preview.pixmap() is not None
        assert not panel.preview.pixmap().isNull()

    def test_the_status_switches_to_live_on_the_first_frame(self, panel):
        panel.toggle.setChecked(True)

        panel._fake.frame_ready.emit(a_frame())

        assert panel.status.text() == LIVE_MESSAGE

    def test_frames_are_forwarded_to_listeners(self, panel):
        received = []
        panel.frame_ready.connect(received.append)
        panel.toggle.setChecked(True)
        frame = a_frame()

        panel._fake.frame_ready.emit(frame)

        assert received == [frame]

    def test_a_frame_arriving_after_disabling_is_ignored(self, panel):
        panel.toggle.setChecked(True)
        panel.toggle.setChecked(False)
        received = []
        panel.frame_ready.connect(received.append)

        panel._fake.frame_ready.emit(a_frame())

        assert received == []


class TestDisabling:
    def test_disabling_stops_the_controller(self, panel):
        panel.toggle.setChecked(True)

        panel.toggle.setChecked(False)

        assert panel._fake.stopped == 1

    def test_disabling_clears_and_hides_the_preview(self, panel):
        panel.toggle.setChecked(True)
        panel._fake.frame_ready.emit(a_frame())

        panel.toggle.setChecked(False)

        assert panel.preview.pixmap().isNull()
        assert panel.preview.isVisibleTo(panel) is False

    def test_disabling_restores_the_off_message(self, panel):
        panel.toggle.setChecked(True)

        panel.toggle.setChecked(False)

        assert panel.status.text() == OFF_MESSAGE


class TestFailure:
    def test_a_failure_turns_the_toggle_back_off(self, panel):
        panel.toggle.setChecked(True)

        panel._fake.failed.emit("No camera found at index 0")

        assert panel.is_enabled is False

    def test_a_failure_shows_the_reason(self, panel):
        panel.toggle.setChecked(True)

        panel._fake.failed.emit("No camera found at index 0")

        assert panel.status.text() == "No camera found at index 0"
        assert panel.toggle.text() == START_LABEL
        assert panel.calibrate_button.isEnabled() is False

    def test_a_failure_stops_the_controller_without_recursing(self, panel):
        panel.toggle.setChecked(True)

        panel._fake.failed.emit("gone")

        assert panel._fake.stopped == 1

    def test_the_camera_can_be_retried_after_a_failure(self, panel):
        panel.toggle.setChecked(True)
        panel._fake.failed.emit("gone")

        panel.toggle.setChecked(True)

        assert panel._fake.started == 2
        assert panel.status.text() == STARTING_MESSAGE


@pytest.fixture
def undownloaded_panel(panel, monkeypatch):
    monkeypatch.setattr(camera_panel, "is_downloaded", lambda: False)
    started = []

    def start():
        started.append(1)
        panel.toggle.setEnabled(False)
        panel._download = object()
        panel._download_thread = FakeThread()

    monkeypatch.setattr(panel, "_start_model_download", start)
    panel.downloads = started
    return panel


class FakeThread:
    def quit(self):
        return None

    def wait(self):
        return True


class TestHandTracking:
    def test_a_cached_model_starts_the_camera_without_downloading(self, panel, monkeypatch):
        started = []
        monkeypatch.setattr(panel, "_start_model_download", lambda: started.append(1))

        panel.toggle.setChecked(True)

        assert started == []
        assert panel._fake.started == 1

    def test_a_missing_model_is_downloaded_before_the_camera_starts(self, undownloaded_panel):
        panel = undownloaded_panel

        panel.toggle.setChecked(True)

        assert panel.downloads == [1]
        assert panel._fake.started == 0
        assert panel.is_tracking is False
        assert panel.calibrate_button.isEnabled() is False
        assert panel.status.text() == camera_panel.PREPARING_TRACKING_MESSAGE

    def test_download_progress_is_reported(self, panel):
        panel._on_download_progress(42)

        assert "42%" in panel.status.text()

    def test_a_finished_download_starts_the_camera(self, undownloaded_panel):
        panel = undownloaded_panel
        panel.toggle.setChecked(True)

        panel._on_download_finished()

        assert panel._fake.started == 1
        assert panel.is_tracking is True
        assert panel.toggle.isEnabled() is True
        assert panel.status.text() == STARTING_MESSAGE

    def test_a_failed_download_switches_back_off_and_says_why(self, undownloaded_panel):
        panel = undownloaded_panel
        panel.toggle.setChecked(True)

        panel._on_download_failed("no network")

        assert panel._fake.started == 0
        assert panel.toggle.isChecked() is False
        assert panel.toggle.isEnabled() is True
        assert panel.toggle.text() == START_LABEL
        assert panel.status.text() == "no network"

    @pytest.mark.parametrize("error", [None, "no network"])
    def test_the_download_runs_on_its_own_thread(self, panel, qapp, monkeypatch, error):
        threads = []

        class Download(QObject):
            progress = Signal(int)
            finished = Signal()
            failed = Signal(str)

            def run(self):
                threads.append(QThread.currentThread())
                self.progress.emit(50)
                if error is None:
                    self.finished.emit()
                else:
                    self.failed.emit(error)

        monkeypatch.setattr(camera_panel, "is_downloaded", lambda: False)
        monkeypatch.setattr(camera_panel, "ModelDownload", Download)

        panel.toggle.setChecked(True)
        assert panel.toggle.isEnabled() is False
        deadline = time.monotonic() + 5
        while panel._download is not None and time.monotonic() < deadline:
            qapp.processEvents()

        assert len(threads) == 1
        assert threads[0] is not qapp.thread()
        assert panel._fake.started == (1 if error is None else 0)
        assert panel.is_enabled is (error is None)

    def test_choosing_a_camera_during_the_download_starts_that_one(self, undownloaded_panel):
        panel = undownloaded_panel
        panel.toggle.setChecked(True)

        panel._select_device(2)
        assert panel.downloads == [1]
        panel._on_download_finished()

        assert panel._controllers[0].started == 0
        assert panel._controllers[-1].device_index == 2
        assert panel._controllers[-1].started == 1

    def test_landmarks_are_kept_for_the_next_frame(self, panel):
        snapshot = LandmarkSnapshot(1.0, ())

        panel._fake.landmarks_ready.emit(snapshot)

        assert panel._landmarks is snapshot

    def test_landmarks_from_the_last_run_are_not_drawn_on_the_next(self, panel):
        panel._landmarks = LandmarkSnapshot(1.0, ())

        panel.toggle.setChecked(True)

        assert panel._landmarks is None

    def test_the_overlay_waits_for_the_first_landmarks(self, panel, monkeypatch):
        drawn = []
        monkeypatch.setattr(camera_panel, "draw_hands", lambda img, snap: drawn.append(1) or img)
        panel.toggle.setChecked(True)

        panel._fake.frame_ready.emit(a_frame())
        assert drawn == []

        panel._landmarks = LandmarkSnapshot(1.0, ())
        panel._fake.frame_ready.emit(a_frame())
        assert drawn == [1]


class TestPositioningCheck:
    def _ready(self, panel):
        panel.toggle.setChecked(True)
        return panel._controllers[-1]

    def test_it_does_nothing_while_tracking_is_off(self, panel):
        panel.check_positioning()

        assert panel._collecting is None
        assert panel.status.text() == OFF_MESSAGE

    def test_starting_a_check_collects_landmarks(self, panel):
        controller = self._ready(panel)

        panel.check_positioning()
        controller.landmarks_ready.emit(LandmarkSnapshot(1.0, ()))
        controller.landmarks_ready.emit(LandmarkSnapshot(2.0, ()))

        assert len(panel._collecting) == 2

    def test_the_button_is_disabled_while_checking(self, panel):
        self._ready(panel)

        panel.check_positioning()

        assert panel.check_button.isEnabled() is False

    def test_live_frames_do_not_overwrite_the_checking_message(self, panel):
        controller = self._ready(panel)
        panel.check_positioning()

        controller.frame_ready.emit(a_frame())

        assert panel.status.text() == camera_panel.CHECKING_MESSAGE

    def test_the_report_survives_further_frames(self, panel):
        controller = self._ready(panel)
        panel.check_positioning()
        panel._finish_check()
        reported = panel.status.text()

        controller.frame_ready.emit(a_frame())

        assert panel.status.text() == reported

    def test_finishing_reports_and_re_enables_the_button(self, panel):
        self._ready(panel)
        panel.check_positioning()

        panel._finish_check()

        assert panel._collecting is None
        assert panel.check_button.isEnabled() is True
        assert panel.status.text() == camera_panel.NO_FRAMES_REPORT

    def test_a_check_that_outlives_tracking_leaves_the_button_off(self, panel):
        self._ready(panel)
        panel.check_positioning()
        panel.toggle.setChecked(False)

        panel._finish_check()

        assert panel.check_button.isEnabled() is False

    def test_the_report_is_emitted(self, panel):
        self._ready(panel)
        reports = []
        panel.positioning_checked.connect(reports.append)
        panel.check_positioning()

        panel._finish_check()

        assert len(reports) == 1
        assert reports[0].ok is False

    def test_changing_a_setting_releases_the_held_status(self, panel):
        controller = self._ready(panel)
        panel.check_positioning()
        panel._finish_check()

        panel.toggle.setChecked(False)
        panel.toggle.setChecked(True)
        panel._controllers[-1].frame_ready.emit(a_frame())

        assert panel.status.text() == LIVE_MESSAGE
        assert controller is not None

    def test_shutdown_abandons_a_running_check(self, panel):
        self._ready(panel)
        panel.check_positioning()

        panel.shutdown()

        assert panel._collecting is None


class TestShutdown:
    def test_shutdown_stops_the_controller(self, panel):
        panel.toggle.setChecked(True)

        panel.shutdown()

        assert panel._fake.stopped == 1

    def test_shutdown_is_safe_when_never_enabled(self, panel):
        panel.shutdown()

        assert panel._fake.stopped == 1

    def test_closing_the_window_shuts_the_camera_down(self, window):
        controller = FakeController()
        window.camera_panel._controller = controller

        window.close()

        assert controller.stopped == 1


class TestImageConversion:
    def test_the_image_matches_the_frame_size(self, qapp):
        image = frame_to_image(a_frame(8, 6))

        assert (image.width(), image.height()) == (8, 6)

    def test_the_image_does_not_alias_the_capture_buffer(self, qapp):
        frame = a_frame()
        image = frame_to_image(frame)
        before = image.pixel(0, 0)

        frame.data[0, 0] = (0, 0, 255)

        assert image.pixel(0, 0) == before

    def test_channels_are_read_as_bgr(self, qapp):
        frame = a_frame()

        image = frame_to_image(frame)

        assert image.pixel(0, 0) == 0xFF0000FF


class TestLandmarksReachTheWindow:
    def test_a_snapshot_is_passed_on(self, panel):
        seen = []
        panel.landmarks_ready.connect(seen.append)
        snapshot = LandmarkSnapshot(1.0, ())

        panel._fake.landmarks_ready.emit(snapshot)

        assert seen == [snapshot]

    def test_a_snapshot_is_still_passed_on_while_positioning_is_checked(self, panel):
        seen = []
        panel.landmarks_ready.connect(seen.append)
        panel._collecting = []

        panel._fake.landmarks_ready.emit(LandmarkSnapshot(1.0, ()))

        assert len(seen) == 1
        assert len(panel._collecting) == 1


class TestTrackingState:
    def test_tracking_is_off_before_anything_is_enabled(self, panel):
        assert panel.is_tracking is False

    def test_tracking_is_live_once_started(self, panel):
        panel.toggle.setChecked(True)

        assert panel.is_tracking is True


class TestTrackingChanged:
    def test_starting_stopping_and_failing_are_announced(self, panel):
        seen = []
        panel.tracking_changed.connect(lambda on: seen.append((on, panel.is_tracking)))

        panel.toggle.setChecked(True)
        panel.toggle.setChecked(False)
        panel.toggle.setChecked(True)
        panel._fake.failed.emit("gone")

        assert seen == [(True, True), (False, False)] * 2


class TestFeedbackLine:
    def test_it_starts_empty(self, panel):
        assert panel.feedback.text() == ""

    def test_a_message_is_shown(self, panel):
        panel.set_feedback("'f': left index", camera_panel.styles.SUCCESS)

        assert panel.feedback.text() == "'f': left index"
        assert camera_panel.styles.SUCCESS in panel.feedback.styleSheet()

    def test_it_clears_when_the_camera_is_switched_off(self, panel):
        panel.toggle.setChecked(True)
        panel.set_feedback("'f': left index", camera_panel.styles.SUCCESS)

        panel.toggle.setChecked(False)

        assert panel.feedback.text() == ""

    def test_it_clears_when_the_camera_fails(self, panel):
        panel.toggle.setChecked(True)
        panel.set_feedback("'f': left index", camera_panel.styles.SUCCESS)

        panel._fake.failed.emit("gone")

        assert panel.feedback.text() == ""

    def test_it_clears_on_shutdown(self, panel):
        panel.set_feedback("'f': left index", camera_panel.styles.SUCCESS)

        panel.shutdown()

        assert panel.feedback.text() == ""


class TestRedundantChangesDoNothing:
    def test_re_selecting_the_current_resolution_does_not_rebuild(self, panel):
        before = len(panel._controllers)

        panel._on_resolution_changed(panel.resolution_combo.currentIndex())

        assert len(panel._controllers) == before

    def test_re_selecting_the_current_device_does_not_rebuild(self, panel):
        before = len(panel._controllers)

        panel._on_device_changed(panel.device_combo.currentIndex())

        assert len(panel._controllers) == before

    def test_a_resolution_slot_without_data_is_ignored(self, panel):
        panel.resolution_combo.addItem("nonsense")
        before = panel.resolution

        panel._on_resolution_changed(panel.resolution_combo.count() - 1)

        assert panel.resolution == before

    def test_a_device_slot_without_data_is_ignored(self, panel):
        panel.device_combo.addItem("nonsense")
        before = panel.device_index

        panel._on_device_changed(panel.device_combo.count() - 1)

        assert panel.device_index == before


class TestSelectingAnUnlistedDevice:
    def test_the_device_is_added_to_the_dropdown(self, panel):
        panel._select_device(7)

        assert panel.device_combo.findData(7) != -1
        assert panel.device_combo.currentData() == 7
        assert panel.device_index == 7

    def test_a_listed_device_is_not_added_twice(self, panel):
        panel.detect_devices()
        before = panel.device_combo.count()

        panel._select_device(2)

        assert panel.device_combo.count() == before


class FakeCalibration(QDialog):
    outcome = QDialog.Accepted
    opened = 0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.keyboard = KEYBOARD
        self.snapshots = []
        self.pictures = []

    def receive_landmarks(self, snapshot):
        self.snapshots.append(snapshot)

    def show_preview(self, picture):
        self.pictures.append(picture)

    def exec(self):
        type(self).opened += 1
        panel = self.parent()
        panel._controller.landmarks_ready.emit(LandmarkSnapshot(1.0, ()))
        panel._controller.frame_ready.emit(a_frame(320, 180))
        assert len(self.snapshots) == 1
        assert len(self.pictures) == 1
        return self.outcome


@pytest.fixture
def tracking_panel(panel, monkeypatch):
    monkeypatch.setattr(FakeCalibration, "opened", 0)
    monkeypatch.setattr(camera_panel, "CalibrationDialog", FakeCalibration)
    panel.toggle.setChecked(True)
    return panel


def see_hands(panel, qapp):
    panel._controller.landmarks_ready.emit(LandmarkSnapshot(1.0, ()))
    qapp.processEvents()


class TestCalibrationOpensByItself:
    def test_one_click_leads_to_a_calibrated_keyboard(self, tracking_panel, qapp):
        assert FakeCalibration.opened == 0

        see_hands(tracking_panel, qapp)

        assert FakeCalibration.opened == 1
        assert tracking_panel.keyboard == KEYBOARD

    def test_cancelling_keeps_tracking_and_does_not_ask_again(
        self, tracking_panel, qapp, monkeypatch
    ):
        monkeypatch.setattr(FakeCalibration, "outcome", QDialog.Rejected)

        see_hands(tracking_panel, qapp)
        see_hands(tracking_panel, qapp)

        assert FakeCalibration.opened == 1
        assert tracking_panel.is_tracking is True
        assert tracking_panel.feedback.text() == camera_panel.CALIBRATE_HINT

    def test_the_next_start_asks_again_after_a_cancel(self, tracking_panel, qapp, monkeypatch):
        monkeypatch.setattr(FakeCalibration, "outcome", QDialog.Rejected)
        see_hands(tracking_panel, qapp)

        tracking_panel.toggle.setChecked(False)
        tracking_panel.toggle.setChecked(True)
        see_hands(tracking_panel, qapp)

        assert FakeCalibration.opened == 2

    def test_a_calibrated_keyboard_is_not_asked_for_again(self, tracking_panel, qapp):
        see_hands(tracking_panel, qapp)

        tracking_panel.toggle.setChecked(False)
        tracking_panel.toggle.setChecked(True)
        see_hands(tracking_panel, qapp)

        assert FakeCalibration.opened == 1

    def test_changing_the_camera_asks_again(self, tracking_panel, qapp):
        see_hands(tracking_panel, qapp)

        tracking_panel._select_device(2)
        see_hands(tracking_panel, qapp)

        assert FakeCalibration.opened == 2

    def test_stopping_before_it_opens_cancels_it(self, tracking_panel, qapp):
        tracking_panel._controller.landmarks_ready.emit(LandmarkSnapshot(1.0, ()))

        tracking_panel.toggle.setChecked(False)
        qapp.processEvents()

        assert FakeCalibration.opened == 0

    def test_switching_camera_before_it_opens_waits_for_the_new_one(self, tracking_panel, qapp):
        tracking_panel._controller.landmarks_ready.emit(LandmarkSnapshot(1.0, ()))

        tracking_panel._select_device(2)
        qapp.processEvents()
        assert FakeCalibration.opened == 0

        see_hands(tracking_panel, qapp)
        assert FakeCalibration.opened == 1

    def test_calibrating_by_hand_first_means_it_does_not_open_twice(self, tracking_panel, qapp):
        tracking_panel._controller.landmarks_ready.emit(LandmarkSnapshot(1.0, ()))
        tracking_panel.calibrate_button.click()

        qapp.processEvents()

        assert FakeCalibration.opened == 1

    def test_shutting_down_before_it_opens_cancels_it(self, tracking_panel, qapp):
        tracking_panel._controller.landmarks_ready.emit(LandmarkSnapshot(1.0, ()))

        tracking_panel.shutdown()
        qapp.processEvents()

        assert FakeCalibration.opened == 0


class TestCalibratingKeys:
    def test_it_does_nothing_while_tracking_is_off(self, panel, monkeypatch):
        monkeypatch.setattr(FakeCalibration, "opened", 0)
        monkeypatch.setattr(camera_panel, "CalibrationDialog", FakeCalibration)

        panel.calibrate_keys()

        assert FakeCalibration.opened == 0
        assert panel.keyboard is None

    def test_a_finished_calibration_is_announced(self, tracking_panel):
        seen = []
        tracking_panel.keyboard_changed.connect(seen.append)

        tracking_panel.calibrate_button.click()

        assert tracking_panel.keyboard == KEYBOARD
        assert seen == [KEYBOARD]
        assert tracking_panel.feedback.text() == camera_panel.CALIBRATED_MESSAGE

    def test_a_cancelled_calibration_keeps_the_previous_one(self, tracking_panel, monkeypatch):
        tracking_panel.calibrate_button.click()
        monkeypatch.setattr(FakeCalibration, "outcome", QDialog.Rejected)
        seen = []
        tracking_panel.keyboard_changed.connect(seen.append)

        tracking_panel.calibrate_button.click()

        assert tracking_panel.keyboard == KEYBOARD
        assert seen == []

    def test_changing_the_resolution_drops_the_calibration(self, tracking_panel):
        tracking_panel.calibrate_button.click()

        tracking_panel.resolution_combo.setCurrentIndex(0)

        assert tracking_panel.keyboard is None

    def test_changing_the_camera_drops_the_calibration(self, tracking_panel):
        tracking_panel.calibrate_button.click()

        tracking_panel._select_device(2)

        assert tracking_panel.keyboard is None

    def test_restarting_the_camera_keeps_the_calibration(self, tracking_panel):
        tracking_panel.calibrate_button.click()

        tracking_panel.toggle.setChecked(False)
        tracking_panel.toggle.setChecked(True)

        assert tracking_panel.keyboard == KEYBOARD
