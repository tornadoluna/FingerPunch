from __future__ import annotations

import logging
import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import (
    QCloseEvent,
    QColor,
    QFont,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from fingerpunch.camera.landmarks import LandmarkSnapshot
from fingerpunch.fingers.attribution import (
    Attribution,
    FingerReport,
    PressAttributor,
    summarise,
)
from fingerpunch.fingers.keyboard import KeyboardMap
from fingerpunch.practice.stats import StatsWorker
from fingerpunch.practice.text_diff import dirty_range
from fingerpunch.practice.text_generator import generate_mixed_text, respace
from fingerpunch.storage.data_manager import DataManager, StorageError
from fingerpunch.ui import styles
from fingerpunch.ui.camera_panel import CALIBRATE_HINT, CameraPanel
from fingerpunch.ui.finger_guide import FingerGuide
from fingerpunch.ui.history_dialog import HistoryDialog
from fingerpunch.ui.palette import Palette, remember_palette, saved_palette
from fingerpunch.ui.results_dialog import NEW_TEXT_RESULT, ResultsDialog
from fingerpunch.ui.settings_dialog import SettingsDialog
from fingerpunch.ui.widgets import (
    Card,
    ComboBox,
    ToggleSwitch,
    TypingInput,
    make_button,
    make_label,
    show_message,
)

logger = logging.getLogger(__name__)


TRACKING_HINT = "Start finger tracking below to have your fingers checked."
WORD_COUNTS: tuple[int, ...] = (10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 150, 200, 300, 500)
SENTENCE_GAP_SETTING = "sentence_gap"
SENTENCE_GAPS: tuple[int, ...] = (1, 2)
NO_VALUE = "\u2013"
MIN_SPEED_SECONDS = 2


def _character_format(
    color: str | None, underlined: bool = False, background: str | None = None
) -> QTextCharFormat:
    text_format = QTextCharFormat()
    text_format.setForeground(QColor(color) if color else QColor(styles.TEXT_PRIMARY))
    text_format.setFontUnderline(underlined)
    if background is not None:
        text_format.setBackground(QColor(background))
    return text_format


def character_formats(palette: Palette) -> dict[str, QTextCharFormat]:
    return {
        "untyped": _character_format(None),
        "correct": _character_format(palette.correct),
        "incorrect": _character_format(palette.incorrect, background=palette.incorrect_background),
        "wrong_finger": _character_format(styles.WARNING, underlined=True),
    }


def saved_sentence_gap(settings: DataManager) -> int:
    try:
        value = settings.get_setting(SENTENCE_GAP_SETTING, 1)
    except StorageError:
        logger.exception("Could not read the sentence spacing")
        return 1
    return value if isinstance(value, int) and value in SENTENCE_GAPS else 1


class TypingPracticeApp(QWidget):
    stats_updated = Signal(str, str, str)
    text_updated = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.text_length: int = 50
        self.data_manager = DataManager()
        self.sentence_gap: int = saved_sentence_gap(self.data_manager)
        self.palette: Palette = saved_palette(self.data_manager)
        self._formats = character_formats(self.palette)
        self._sample_text: str = self._new_text()
        self._highlighted: str = ""
        self._wrong_fingers: set[int] = set()
        self.start_time: float | None = None
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_time)
        self.elapsed_time: float = 0
        self.is_done: bool = False
        self.last_wpm: str = "0"
        self.last_accuracy: str = "0%"
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(6)
        self.progress_bar.setStyleSheet(styles.PROGRESS_BAR_STYLE)
        self.attributor = PressAttributor()
        self.attributions: list[Attribution] = []
        self._init_ui()

        self.stats_worker = StatsWorker(self)
        self.stats_worker.stats_updated.connect(self.update_stats)

    def _init_ui(self) -> None:
        self.setWindowTitle("FingerPunch")
        self.setMinimumWidth(800)
        self.setStyleSheet(styles.WINDOW_STYLE)

        main_layout = QVBoxLayout()
        main_layout.setSpacing(16)
        main_layout.setContentsMargins(24, 24, 24, 24)
        main_layout.addLayout(self._build_header())
        main_layout.addWidget(self._build_sample_card())
        main_layout.addWidget(self._build_input_card())
        self.camera_panel = CameraPanel(settings=self.data_manager)
        self.camera_panel.landmarks_ready.connect(self.receive_landmarks)
        self.camera_panel.keyboard_changed.connect(self.receive_keyboard)
        self.camera_panel.tracking_changed.connect(self._refresh_hint)
        main_layout.addWidget(self.camera_panel)
        main_layout.addStretch()
        self.setLayout(main_layout)
        self.resize(900, 760)
        self._refresh_hint()
        self._update_guide()
        self.stats_updated.connect(self._show_live_stats)
        self.input_edit.setFocus()

    @property
    def sample_text(self) -> str:
        return self._sample_text

    @sample_text.setter
    def sample_text(self, text: str) -> None:
        self._sample_text = text
        self._highlighted = ""
        self._wrong_fingers.clear()
        self.text_label.setPlainText(text)
        self._update_guide()

    def _build_header(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(10)

        self.speed_value = self._add_live_stat(row, "WPM")
        self.accuracy_value = self._add_live_stat(row, "Accuracy")
        self.time_value = self._add_live_stat(row, "Time")
        row.addStretch()

        self.start_button = make_button("Start", styles.primary_button_style())
        self.start_button.clicked.connect(self.start_practice)
        self.reset_button = make_button("Reset", styles.secondary_button_style())
        self.reset_button.clicked.connect(self.reset_practice)
        self.history_button = make_button("View History", styles.secondary_button_style())
        self.history_button.clicked.connect(self.show_history_dialog)
        self.settings_button = make_button("Settings", styles.secondary_button_style())
        self.settings_button.clicked.connect(self.show_settings_dialog)
        for button in (self.start_button, self.reset_button, self.history_button, self.settings_button):
            row.addWidget(button)
        return row

    @staticmethod
    def _add_live_stat(row: QHBoxLayout, name: str) -> QLabel:
        value = make_label(NO_VALUE, 20, styles.TEXT_PRIMARY, QFont.Weight.Bold)
        value.setMinimumWidth(64)
        column = QVBoxLayout()
        column.setSpacing(0)
        column.addWidget(value)
        column.addWidget(make_label(name, 10))
        row.addLayout(column)
        row.addSpacing(14)
        return value

    def _build_sample_card(self) -> Card:
        card = Card("Sample Text")

        self.spacing_switch = ToggleSwitch("Double space")
        self.spacing_switch.setChecked(self.sentence_gap == 2)
        self.spacing_switch.setToolTip("Two spaces after each period instead of one")
        self.spacing_switch.toggled.connect(self.on_spacing_toggled)
        card.header.addWidget(self.spacing_switch)
        card.header.addSpacing(8)

        self.word_count_combo = ComboBox(min_width=76)
        for count in WORD_COUNTS:
            self.word_count_combo.addItem(f"{count} words", count)
        self.word_count_combo.setCurrentIndex(WORD_COUNTS.index(self.text_length))
        self.word_count_combo.setToolTip("Number of words in the sample text")
        self.word_count_combo.currentIndexChanged.connect(self.on_word_count_changed)
        card.header.addWidget(self.word_count_combo)

        self.new_text_button = make_button("New Text", styles.secondary_button_style())
        self.new_text_button.clicked.connect(self.load_new_sample_text)
        card.header.addWidget(self.new_text_button)

        self.text_label = QTextBrowser()
        self.text_label.setPlainText(self._sample_text)
        self.text_label.setFont(styles.ui_font(16))
        self.text_label.setStyleSheet(styles.text_surface_style(padding=12))
        self.text_label.setFocusPolicy(Qt.NoFocus)
        self.text_label.setMinimumHeight(128)
        self.text_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        card.body.addWidget(self.text_label, 1)
        card.body.addWidget(self.progress_bar)
        self.guide = FingerGuide()
        self.guide.set_palette(self.palette)
        card.body.addWidget(self.guide)
        return card

    def _build_input_card(self) -> Card:
        card = Card("Your Typing")
        self.input_edit = TypingInput()
        self.input_edit.setFont(styles.ui_font(16))
        self.input_edit.setStyleSheet(styles.text_surface_style(padding=12))
        self.input_edit.setPlaceholderText("Start typing here. The clock starts with your first key.")
        self.input_edit.setMinimumHeight(76)
        self.input_edit.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.input_edit.textChanged.connect(self.check_progress)
        self.input_edit.key_pressed.connect(self.receive_keystroke)
        card.body.addWidget(self.input_edit)
        return card

    def _show_live_stats(self, wpm: str, accuracy: str, elapsed: str) -> None:
        if self.start_time is None:
            for label in (self.speed_value, self.accuracy_value, self.time_value):
                label.setText(NO_VALUE)
            return
        seconds = int(elapsed.rstrip("s"))
        steady = seconds >= MIN_SPEED_SECONDS
        self.speed_value.setText(f"{float(wpm):.0f}" if steady else NO_VALUE)
        self.accuracy_value.setText(f"{float(accuracy.rstrip('%')):.0f}%" if steady else NO_VALUE)
        self.time_value.setText(f"{seconds // 60}:{seconds % 60:02d}")

    def start_practice(self) -> None:
        if not self.start_time:
            self.start_time = time.time()
            self.timer.start(1000)
            self.input_edit.setFocus()

    def receive_keystroke(self, character: str, timestamp: float) -> None:
        if self.is_done or not self.camera_panel.is_tracking:
            return
        position = self.input_edit.textCursor().selectionStart()
        if position < len(self.sample_text):
            self.attributor.record_keystroke(
                timestamp, character, position, self.sample_text[position]
            )

    def receive_keyboard(self, keyboard: KeyboardMap | None) -> None:
        self.attributor.keyboard = keyboard
        self._refresh_hint()
        if keyboard is not None:
            self.input_edit.setFocus()

    def receive_landmarks(self, snapshot: LandmarkSnapshot) -> None:
        self.attributor.record_snapshot(snapshot)
        self._collect_attributions()

    def _collect_attributions(self) -> None:
        for attribution in self.attributor.take():
            self.attributions.append(attribution)
            self.camera_panel.clear_feedback()
            self.guide.show_press(attribution)
            self._mark_finger(attribution)

    def _mark_finger(self, attribution: Attribution) -> None:
        position, typed_text = attribution.keystroke.position, self._highlighted
        if position is None or position >= min(len(typed_text), len(self.sample_text)):
            return
        if typed_text[position] != attribution.keystroke.character:
            return
        if attribution.finger is None or attribution.correct:
            self._wrong_fingers.discard(position)
        else:
            self._wrong_fingers.add(position)
        self._paint_range(position, position + 1, typed_text)

    def _refresh_hint(self) -> None:
        if not self.camera_panel.is_tracking:
            self.guide.set_hint(TRACKING_HINT)
        elif self.attributor.keyboard is None:
            self.guide.set_hint(CALIBRATE_HINT)
        else:
            self.guide.set_hint("")

    def _update_guide(self) -> None:
        typed_text = self.input_edit.toPlainText()
        if len(typed_text) < len(self.sample_text):
            self.guide.show_next(self.sample_text[len(typed_text)])
        else:
            self.guide.show_end(finished=typed_text == self.sample_text)

    def finger_report(self) -> FingerReport:
        self.attributor.flush()
        self._collect_attributions()
        return summarise(self.attributions)

    def reset_practice(self) -> None:
        self.start_time = None
        self.elapsed_time = 0
        self.is_done = False
        self.attributor.reset()
        self.attributions.clear()
        self.camera_panel.clear_feedback()
        self.guide.reset()
        self.stats_worker.reset_stats()
        self.timer.stop()
        self.input_edit.clear()
        self.progress_bar.setValue(0)
        self.stats_updated.emit("0", "0%", "0s")

    def _new_text(self) -> str:
        return respace(generate_mixed_text(length=self.text_length), self.sentence_gap)

    def load_new_sample_text(self) -> None:
        self.sample_text = self._new_text()
        self.reset_practice()

    def on_spacing_toggled(self, double: bool) -> None:
        self.sentence_gap = 2 if double else 1
        try:
            self.data_manager.save_setting(SENTENCE_GAP_SETTING, self.sentence_gap)
        except StorageError:
            logger.exception("Could not save the sentence spacing")
        self.sample_text = respace(self.sample_text, self.sentence_gap)
        self.reset_practice()

    def on_word_count_changed(self, position: int) -> None:
        self.text_length = self.word_count_combo.itemData(position)
        self.load_new_sample_text()

    def update_time(self) -> None:
        if self.start_time:
            self.elapsed_time = time.time() - self.start_time
            self.stats_worker.record_sample()
            self.stats_updated.emit(self.last_wpm, self.last_accuracy, f"{int(self.elapsed_time)}s")

    def check_progress(self) -> None:
        typed_text = self.input_edit.toPlainText()
        self.text_updated.emit(typed_text)

        self._repaint_sample(typed_text)
        self._highlighted = typed_text
        self._update_guide()
        correct_count = self.stats_worker.correct_chars

        cursor = self.text_label.textCursor()
        cursor.setPosition(min(len(typed_text), len(self.sample_text)))
        self.text_label.setTextCursor(cursor)
        self._centre_current_line()

        progress = min(correct_count / len(self.sample_text) * 100, 100) if self.sample_text else 0
        self.progress_bar.setValue(int(progress))

        if not self.start_time and typed_text:
            self.start_time = time.time()
            self.timer.start(1000)

        if len(typed_text) == len(self.sample_text) and typed_text == self.sample_text and not self.is_done:
            self.is_done = True
            self.timer.stop()
            self.stats_worker.record_sample()
            self.show_results_dialog()

    def _centre_current_line(self) -> None:
        scroll = self.text_label.verticalScrollBar()
        line = self.text_label.cursorRect().center().y()
        scroll.setValue(scroll.value() + line - self.text_label.viewport().height() // 2)

    def _character_state(self, index: int, typed_text: str) -> str:
        if index >= len(typed_text):
            return "untyped"
        if typed_text[index] != self.sample_text[index]:
            return "incorrect"
        return "wrong_finger" if index in self._wrong_fingers else "correct"

    def _repaint_sample(self, typed_text: str) -> None:
        start, end = dirty_range(self._highlighted, typed_text, len(self.sample_text))
        self._wrong_fingers = {index for index in self._wrong_fingers if index < start}
        self._paint_range(start, end, typed_text)

    def _paint_range(self, start: int, end: int, typed_text: str) -> None:
        cursor = QTextCursor(self.text_label.document())
        run_start = start
        while run_start < end:
            state = self._character_state(run_start, typed_text)
            run_end = run_start + 1
            while run_end < end and self._character_state(run_end, typed_text) == state:
                run_end += 1
            cursor.setPosition(run_start)
            cursor.setPosition(run_end, QTextCursor.KeepAnchor)
            cursor.setCharFormat(self._formats[state])
            run_start = run_end

    def update_stats(self, wpm: str, accuracy: str) -> None:
        if self.start_time is None:
            return
        elapsed_time = time.time() - self.start_time
        self.last_wpm = wpm
        self.last_accuracy = accuracy
        self.stats_updated.emit(f"{wpm}", f"{accuracy}", f"{int(elapsed_time)}s")

    def show_results_dialog(self) -> None:
        stats = self.stats_worker.get_final_stats()
        report = self.finger_report()
        try:
            self.data_manager.save_session(stats, self.sample_text)
        except StorageError:
            logger.exception("Could not save the finished session")
            show_message(
                self,
                "Session not saved",
                "Your results are shown below, but they could not be written to the"
                " database. Check the log for details.",
            )
        else:
            logger.info(
                "Session finished: %.1f wpm, %.1f%% accuracy", stats["wpm"], stats["accuracy"]
            )

        dialog = ResultsDialog(stats, self, report)
        result = dialog.exec()

        if result == QDialog.Accepted:
            self.reset_practice()
        elif result == NEW_TEXT_RESULT:
            self.load_new_sample_text()

    def show_settings_dialog(self) -> None:
        dialog = SettingsDialog(self.palette, self)
        dialog.palette_chosen.connect(self.apply_palette)
        dialog.exec()

    def apply_palette(self, palette: Palette) -> None:
        self.palette = palette
        self._formats = character_formats(palette)
        self.guide.set_palette(palette)
        remember_palette(self.data_manager, palette)
        self._paint_range(0, len(self.sample_text), self._highlighted)

    def show_history_dialog(self) -> None:
        try:
            sessions = self.data_manager.get_all_sessions()
        except StorageError:
            logger.exception("Could not read the session history")
            show_message(
                self,
                "History unavailable",
                "Your typing history could not be read. Check the log for details.",
            )
            return

        if not sessions:
            show_message(self, "No history found", "You have no typing history recorded.")
            return

        try:
            HistoryDialog(self.data_manager, self).exec()
        except StorageError:
            logger.exception("Could not build the history dialog")
            show_message(
                self,
                "History unavailable",
                "Your typing history could not be read. Check the log for details.",
            )

    def closeEvent(self, event: QCloseEvent) -> None:
        self.timer.stop()
        self.camera_panel.shutdown()
        logger.info("Shutting down")
        super().closeEvent(event)
