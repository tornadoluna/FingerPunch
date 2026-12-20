from __future__ import annotations

import logging
from collections.abc import Callable

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from fingerpunch.camera.devices import (
    RESOLUTION_CHOICES,
    SettingsStore,
    device_name,
    probe_devices,
    remember_device_index,
    remember_resolution,
    saved_device_index,
    saved_resolution,
)
from fingerpunch.camera.image import frame_to_image
from fingerpunch.camera.keyboard import KeyboardMap
from fingerpunch.camera.landmarks import LandmarkSnapshot
from fingerpunch.camera.model import ModelDownload, ensure_model, is_downloaded
from fingerpunch.camera.overlay import draw_hands
from fingerpunch.camera.positioning import NO_FRAMES, SAMPLE_SECONDS, evaluate
from fingerpunch.camera.source import Frame, OpenCVCamera
from fingerpunch.camera.worker import CameraController
from fingerpunch.ui import styles
from fingerpunch.ui.calibration_dialog import CalibrationDialog

logger = logging.getLogger(__name__)


def _default_detector_factory() -> object:
    from fingerpunch.camera.detector import MediaPipeDetector

    return MediaPipeDetector(ensure_model())


def _default_controller_factory(
    device_index: int, resolution: tuple[int, int]
) -> CameraController:
    return CameraController(
        source_factory=lambda: OpenCVCamera(device_index, resolution),
        detector_factory=_default_detector_factory,
    )


PREVIEW_WIDTH = 288
PREVIEW_HEIGHT = 162
START_LABEL = "Start Finger Tracking"
STOP_LABEL = "Stop Finger Tracking"
OFF_MESSAGE = "Finger tracking is off"
STARTING_MESSAGE = "Starting the camera..."
LIVE_MESSAGE = "Finger tracking is on"
NO_DEVICES_MESSAGE = "No cameras detected"
PREPARING_TRACKING_MESSAGE = "Preparing hand tracking..."
CHECKING_MESSAGE = "Checking positioning, hold your hands over the keyboard..."
CALIBRATE_HINT = "Press Calibrate Keys to get finger feedback."
CALIBRATED_MESSAGE = "Keys calibrated. Start typing."
DOWNLOADING_MESSAGE = "Downloading the hand tracking model ({percent}%)..."
NO_FRAMES_REPORT = NO_FRAMES


class CameraPanel(QGroupBox):
    frame_ready = Signal(object)
    landmarks_ready = Signal(object)
    positioning_checked = Signal(object)
    keyboard_changed = Signal(object)
    preview_changed = Signal(QPixmap)
    tracking_changed = Signal(bool)

    def __init__(
        self,
        settings: SettingsStore | None = None,
        controller_factory: Callable[[int, tuple[int, int]], CameraController] | None = None,
        probe: Callable[[], list[int]] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__("CAMERA", parent)
        self._settings = settings
        self._probe = probe if probe is not None else probe_devices
        if controller_factory is None:
            controller_factory = _default_controller_factory
        self._controller_factory = controller_factory
        self.device_index = saved_device_index(settings)
        self.resolution = saved_resolution(settings)
        self._landmarks: LandmarkSnapshot | None = None
        self._collecting: list[LandmarkSnapshot] | None = None
        self.keyboard: KeyboardMap | None = None
        self._status_held = False
        self._download_thread: QThread | None = None
        self._download: ModelDownload | None = None
        self._calibration_offered = False
        self._calibration_timer = QTimer(self)
        self._calibration_timer.setSingleShot(True)
        self._calibration_timer.timeout.connect(self._offer_calibration)
        self._check_timer = QTimer(self)
        self._check_timer.setSingleShot(True)
        self._check_timer.timeout.connect(self._finish_check)
        self.setFont(styles.ui_font(11, QFont.Weight.DemiBold))
        self.setStyleSheet(styles.panel_style())

        self._controller = self._connect_controller()

        self.preview = QLabel()
        self.preview.setFixedSize(PREVIEW_WIDTH, PREVIEW_HEIGHT)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setStyleSheet(
            f"QLabel {{ border: 1px solid {styles.BORDER}; border-radius: 10px;"
            f" background-color: {styles.BG_WINDOW}; }}"
        )
        self.preview.hide()

        self.feedback = QLabel("")
        self.feedback.setFont(styles.ui_font(12, QFont.Weight.DemiBold))
        self.feedback.setStyleSheet(styles.label_style(styles.TEXT_MUTED))
        self.feedback.setFixedWidth(PREVIEW_WIDTH)
        self.feedback.setWordWrap(True)

        preview_column = QVBoxLayout()
        preview_column.setSpacing(10)
        preview_column.addWidget(self.preview)
        preview_column.addWidget(self.feedback)
        preview_column.addStretch()

        controls = self._build_controls()
        controls.addStretch()

        layout = QHBoxLayout()
        layout.setContentsMargins(16, 20, 16, 16)
        layout.setSpacing(16)
        layout.addLayout(preview_column)
        layout.addLayout(controls, stretch=1)

        self.setLayout(layout)

    def _build_controls(self) -> QVBoxLayout:
        column = QVBoxLayout()
        column.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(12)

        self.toggle = QPushButton(START_LABEL)
        self.toggle.setFocusPolicy(Qt.TabFocus)
        self.toggle.setCheckable(True)
        self.toggle.setFont(styles.ui_font(12, QFont.Weight.DemiBold))
        self.toggle.setStyleSheet(styles.primary_button_style(min_width=170))
        self.toggle.toggled.connect(self._on_toggled)
        top.addWidget(self.toggle)

        self.status = QLabel(OFF_MESSAGE)
        self.status.setFont(styles.ui_font(11))
        self.status.setStyleSheet(styles.label_style(styles.TEXT_MUTED))
        self.status.setWordWrap(True)
        top.addWidget(self.status, stretch=1)
        column.addLayout(top)

        device_row = QHBoxLayout()
        device_row.setSpacing(8)
        device_row.addWidget(self._field_label("Device", width=72))

        self.device_combo = QComboBox()
        self.device_combo.setFont(styles.ui_font(12))
        self.device_combo.setStyleSheet(styles.combo_box_style(min_width=180))
        self.device_combo.addItem(self._device_title(self.device_index), self.device_index)
        self.device_combo.currentIndexChanged.connect(self._on_device_changed)
        device_row.addWidget(self.device_combo, stretch=1)

        self.detect_button = QPushButton("Detect")
        self.detect_button.setFont(styles.ui_font(12, QFont.Weight.DemiBold))
        self.detect_button.setStyleSheet(styles.secondary_button_style(min_width=80))
        self.detect_button.clicked.connect(self.detect_devices)
        device_row.addWidget(self.detect_button)
        column.addLayout(device_row)

        resolution_row = QHBoxLayout()
        resolution_row.setSpacing(8)
        resolution_row.addWidget(self._field_label("Resolution", width=72))

        self.resolution_combo = QComboBox()
        self.resolution_combo.setFont(styles.ui_font(12))
        self.resolution_combo.setStyleSheet(styles.combo_box_style(min_width=140))
        for choice in RESOLUTION_CHOICES:
            self.resolution_combo.addItem(f"{choice[0]}x{choice[1]}", choice)
        if self.resolution in RESOLUTION_CHOICES:
            self.resolution_combo.setCurrentIndex(RESOLUTION_CHOICES.index(self.resolution))
        self.resolution_combo.currentIndexChanged.connect(self._on_resolution_changed)
        resolution_row.addWidget(self.resolution_combo)
        resolution_row.addStretch()
        column.addLayout(resolution_row)

        self.check_button = QPushButton("Check Positioning")
        self.check_button.setFont(styles.ui_font(12, QFont.Weight.DemiBold))
        self.check_button.setStyleSheet(styles.secondary_button_style(min_width=150))
        self.check_button.setFocusPolicy(Qt.TabFocus)
        self.check_button.setEnabled(False)
        self.check_button.clicked.connect(self.check_positioning)

        check_row = QHBoxLayout()
        check_row.setSpacing(8)
        check_row.addWidget(self._field_label("", width=72))
        check_row.addWidget(self.check_button)

        self.calibrate_button = QPushButton("Calibrate Keys")
        self.calibrate_button.setFont(styles.ui_font(12, QFont.Weight.DemiBold))
        self.calibrate_button.setStyleSheet(styles.secondary_button_style(min_width=120))
        self.calibrate_button.setFocusPolicy(Qt.TabFocus)
        self.calibrate_button.setEnabled(False)
        self.calibrate_button.clicked.connect(self.calibrate_keys)
        check_row.addWidget(self.calibrate_button)
        check_row.addStretch()
        column.addLayout(check_row)

        return column

    @staticmethod
    def _device_title(index: int) -> str:
        return device_name(index) or f"Camera {index}"

    @staticmethod
    def _field_label(text: str, width: int = 0) -> QLabel:
        label = QLabel(text)
        label.setFont(styles.ui_font(11))
        label.setStyleSheet(styles.label_style(styles.TEXT_MUTED))
        if width:
            label.setFixedWidth(width)
        return label

    @property
    def is_enabled(self) -> bool:
        return self.toggle.isChecked()

    @property
    def is_tracking(self) -> bool:
        return self.toggle.isChecked() and self._download is None

    def set_feedback(self, message: str, color: str) -> None:
        self.feedback.setText(message)
        self.feedback.setStyleSheet(styles.label_style(color))

    def clear_feedback(self) -> None:
        self.set_feedback("", styles.TEXT_MUTED)

    def detect_devices(self) -> None:
        found = self._probe()
        if not found:
            self._set_status(NO_DEVICES_MESSAGE, styles.DANGER)
            return

        indices = [device.index for device in found]
        self.device_combo.blockSignals(True)
        self.device_combo.clear()
        for device in found:
            self.device_combo.addItem(device.title, device.index)
        if self.device_index in indices:
            self.device_combo.setCurrentIndex(indices.index(self.device_index))
        else:
            self._select_device(indices[0])
        self.device_combo.blockSignals(False)

        self._set_status(f"Found {len(found)} camera(s)", styles.TEXT_SECONDARY)

    def _start_model_download(self) -> None:
        self.toggle.setEnabled(False)
        self._download_thread = QThread()
        self._download = ModelDownload()
        self._download.moveToThread(self._download_thread)
        self._download_thread.started.connect(self._download.run)
        self._download.progress.connect(self._on_download_progress)
        self._download.finished.connect(self._on_download_finished)
        self._download.failed.connect(self._on_download_failed)
        self._download_thread.start()

    def _on_download_progress(self, percent: int) -> None:
        self._set_status(DOWNLOADING_MESSAGE.format(percent=percent), styles.TEXT_SECONDARY)

    def _stop_download(self) -> None:
        if self._download_thread is not None:
            self._download_thread.quit()
            self._download_thread.wait()
            self._download_thread = None
            self._download = None
        self.toggle.setEnabled(True)

    def _on_download_finished(self) -> None:
        self._stop_download()
        self._start_camera()

    def _on_download_failed(self, message: str) -> None:
        logger.warning("Hand tracking unavailable: %s", message)
        self._stop_download()
        self._switch_off(message, styles.DANGER)

    def _on_landmarks(self, snapshot: LandmarkSnapshot) -> None:
        self._landmarks = snapshot
        if self._collecting is not None:
            self._collecting.append(snapshot)
        if self.keyboard is None and self.is_tracking:
            if not self._calibration_offered:
                self._calibration_offered = True
                self._calibration_timer.start(0)
            elif not self.feedback.text():
                self.set_feedback(CALIBRATE_HINT, styles.TEXT_SECONDARY)
        self.landmarks_ready.emit(snapshot)

    def _offer_calibration(self) -> None:
        if self.keyboard is None:
            self.calibrate_keys()

    def calibrate_keys(self) -> None:
        if not self.is_tracking:
            return

        dialog = CalibrationDialog(self)
        self.landmarks_ready.connect(dialog.receive_landmarks)
        self.preview_changed.connect(dialog.show_preview)
        self._controller.failed.connect(dialog.reject)
        accepted = dialog.exec() == QDialog.Accepted
        self.landmarks_ready.disconnect(dialog.receive_landmarks)
        self.preview_changed.disconnect(dialog.show_preview)
        if accepted:
            self._set_keyboard(dialog.keyboard)
            self.set_feedback(CALIBRATED_MESSAGE, styles.SUCCESS)
        dialog.deleteLater()

    def _set_keyboard(self, keyboard: KeyboardMap | None) -> None:
        self.keyboard = keyboard
        self.clear_feedback()
        self.keyboard_changed.emit(keyboard)

    def check_positioning(self) -> None:
        if not self.is_tracking:
            return

        self._collecting = []
        self._status_held = True
        self.check_button.setEnabled(False)
        self._set_status(CHECKING_MESSAGE, styles.TEXT_SECONDARY)
        self._check_timer.start(int(SAMPLE_SECONDS * 1000))

    def _finish_check(self) -> None:
        collected = self._collecting or []
        self._collecting = None
        self.check_button.setEnabled(self.is_tracking)

        report = evaluate(collected)
        self.positioning_checked.emit(report)
        self._set_status(
            " ".join(report.messages),
            styles.SUCCESS if report.ok else styles.WARNING,
        )

    def _on_resolution_changed(self, position: int) -> None:
        self._release_status()
        resolution = self.resolution_combo.itemData(position)
        if resolution is None or tuple(resolution) == self.resolution:
            return

        self.resolution = tuple(resolution)
        remember_resolution(self._settings, self.resolution)
        self._set_keyboard(None)
        self._rebuild_controller()

    def _on_device_changed(self, position: int) -> None:
        index = self.device_combo.itemData(position)
        if index is None or index == self.device_index:
            return
        self._select_device(index)

    def _select_device(self, index: int) -> None:
        self._release_status()
        self.device_index = index
        remember_device_index(self._settings, index)
        self._set_keyboard(None)
        if self.device_combo.findData(index) == -1:
            self.device_combo.blockSignals(True)
            self.device_combo.addItem(self._device_title(index), index)
            self.device_combo.setCurrentIndex(self.device_combo.count() - 1)
            self.device_combo.blockSignals(False)
        self._rebuild_controller()

    def _connect_controller(self) -> CameraController:
        controller = self._controller_factory(self.device_index, self.resolution)
        controller.frame_ready.connect(self._on_frame)
        controller.landmarks_ready.connect(self._on_landmarks)
        controller.failed.connect(self._on_failed)
        return controller

    def _rebuild_controller(self) -> None:
        was_tracking = self.is_tracking
        if was_tracking:
            self.toggle.setChecked(False)
        self._controller = self._connect_controller()
        if was_tracking:
            self.toggle.setChecked(True)

    def _on_toggled(self, enabled: bool) -> None:
        self._release_status()
        if not enabled:
            self._controller.stop()
            self._switch_off(OFF_MESSAGE, styles.TEXT_MUTED)
            return

        self.toggle.setText(STOP_LABEL)
        if is_downloaded():
            self._start_camera()
            return
        self._set_status(PREPARING_TRACKING_MESSAGE, styles.TEXT_SECONDARY)
        self._start_model_download()

    def _start_camera(self) -> None:
        self._landmarks = None
        self._calibration_offered = False
        self.check_button.setEnabled(True)
        self.calibrate_button.setEnabled(True)
        self._set_status(STARTING_MESSAGE, styles.TEXT_SECONDARY)
        self.preview.show()
        self._controller.start()
        self.tracking_changed.emit(True)

    def _switch_off(self, message: str, color: str) -> None:
        self.toggle.blockSignals(True)
        self.toggle.setChecked(False)
        self.toggle.blockSignals(False)
        self.toggle.setText(START_LABEL)
        self._calibration_timer.stop()
        self.check_button.setEnabled(False)
        self.calibrate_button.setEnabled(False)
        self.preview.clear()
        self.preview.hide()
        self.clear_feedback()
        self._set_status(message, color)
        self.tracking_changed.emit(False)

    def _on_frame(self, frame: Frame) -> None:
        if not self.toggle.isChecked():
            return

        if not self._status_held and self.status.text() != LIVE_MESSAGE:
            self._set_status(LIVE_MESSAGE, styles.SUCCESS)

        image = frame_to_image(frame)
        if self._landmarks is not None:
            image = draw_hands(image, self._landmarks)
        pixmap = QPixmap.fromImage(image).scaled(
            self.preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
        self.preview.setPixmap(pixmap)
        self.preview_changed.emit(pixmap)
        self.frame_ready.emit(frame)

    def _on_failed(self, message: str) -> None:
        logger.warning("Camera unavailable: %s", message)
        self._controller.stop()
        self._switch_off(message, styles.DANGER)

    def _release_status(self) -> None:
        self._status_held = False

    def _set_status(self, message: str, color: str) -> None:
        self.status.setText(message)
        self.status.setStyleSheet(styles.label_style(color))

    def shutdown(self) -> None:
        self._check_timer.stop()
        self._calibration_timer.stop()
        self._collecting = None
        self._status_held = False
        self.clear_feedback()
        self._stop_download()
        self._controller.stop()
