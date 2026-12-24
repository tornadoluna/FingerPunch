"""
Test suite for TypingPracticeApp.

These tests drive a real widget on Qt's offscreen platform, so the session
lifecycle, progress rendering and completion handling are exercised through the
same signal wiring the running application uses.
"""

import sqlite3
from unittest.mock import patch

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QLabel

from fingerpunch.fingers.attribution import Attribution, Keystroke
from fingerpunch.ui import finger_guide, main_window
from fingerpunch.ui.palette import COLORBLIND, STANDARD
from fingerpunch.ui.results_dialog import NEW_TEXT_RESULT
from tests import hands
from tests.conftest import SAMPLE


@pytest.fixture
def tracking_window(window, monkeypatch):
    monkeypatch.setattr(
        type(window.camera_panel), "is_tracking", property(lambda panel: True)
    )
    window.camera_panel.keyboard_changed.emit(hands.KEYBOARD)
    return window


def play_press(window, character, finger):
    at = 10.0 + len(window.attributions) * 100.0
    sample = window.sample_text
    window.sample_text = character
    window.receive_keystroke(character, at)
    window.sample_text = sample
    for item in hands.pressing(finger, character, at):
        window.receive_landmarks(item)


def type_text(window, text):
    window.input_edit.setPlainText(text)


def saved_sessions(window):
    with sqlite3.connect(window.data_manager.db_path) as conn:
        return conn.execute("SELECT wpm, accuracy, sample_text FROM sessions").fetchall()


class TestSessionLifecycle:
    def test_a_new_window_is_idle(self, window):
        assert window.start_time is None
        assert window.is_done is False
        assert window.elapsed_time == 0
        assert not window.timer.isActive()

    def test_start_practice_starts_the_clock(self, window):
        window.start_practice()

        assert window.start_time is not None
        assert window.timer.isActive()
        assert window.timer.interval() == 1000

    def test_start_practice_does_not_restart_a_running_session(self, window):
        window.start_practice()
        original_start = window.start_time

        window.start_practice()

        assert window.start_time == original_start

    def test_typing_starts_the_session_without_pressing_start(self, window):
        type_text(window, "t")

        assert window.start_time is not None
        assert window.timer.isActive()
        assert window.timer.interval() == 1000

    def test_typing_does_not_move_the_start_time_of_a_running_session(self, window):
        type_text(window, "t")
        original_start = window.start_time

        type_text(window, "th")

        assert window.start_time == original_start

    def test_reset_returns_the_window_to_idle(self, window):
        window.start_practice()
        type_text(window, "the quick")

        window.reset_practice()

        assert window.start_time is None
        assert window.elapsed_time == 0
        assert window.is_done is False
        assert not window.timer.isActive()
        assert window.input_edit.toPlainText() == ""
        assert window.progress_bar.value() == 0

    def test_reset_emits_zeroed_stats(self, window):
        received = []
        window.stats_updated.connect(lambda *args: received.append(args))

        window.reset_practice()

        assert received == [("0", "0%", "0s")]

    def test_reset_clears_the_stats_worker(self, window):
        type_text(window, "the")

        window.reset_practice()

        assert window.stats_worker.total_keystrokes == 0
        assert window.stats_worker.samples == []


class TestProgressRendering:
    def test_progress_tracks_correctly_typed_characters(self, window):
        type_text(window, "the ")

        assert window.progress_bar.value() == int(4 / len(SAMPLE) * 100)

    def test_incorrect_characters_do_not_count_toward_progress(self, window):
        type_text(window, "thX ")

        assert window.progress_bar.value() == int(3 / len(SAMPLE) * 100)

    def test_progress_reaches_100_on_an_exact_match(self, window):
        type_text(window, SAMPLE)

        assert window.progress_bar.value() == 100

    def test_typing_past_the_end_does_not_exceed_100(self, window):
        type_text(window, SAMPLE + " and then some")

        assert window.progress_bar.value() == 100

    def test_correct_and_incorrect_characters_are_coloured_differently(self, window):
        type_text(window, "thX")
        html = window.text_label.toHtml().lower()

        assert STANDARD.correct.lower() in html
        assert STANDARD.incorrect.lower() in html

    def test_html_special_characters_in_the_sample_are_escaped(self, window):
        window.sample_text = "a <b> & c"

        type_text(window, "a <b>")

        assert window.text_label.toPlainText().startswith("a <b> & c")

    def test_an_empty_sample_does_not_divide_by_zero(self, window):
        window.sample_text = ""

        type_text(window, "anything")

        assert window.progress_bar.value() == 0

    def test_typed_text_is_forwarded_to_listeners(self, window):
        received = []
        window.text_updated.connect(received.append)

        type_text(window, "the")

        assert received[-1] == "the"


class TestCompletion:
    def test_an_exact_match_finishes_the_session(self, window, results_dialog):
        type_text(window, SAMPLE)

        assert window.is_done is True
        assert not window.timer.isActive()
        results_dialog.assert_called_once()

    def test_a_full_length_mismatch_does_not_finish_the_session(self, window, results_dialog):
        wrong = "X" + SAMPLE[1:]

        type_text(window, wrong)

        assert len(wrong) == len(SAMPLE)
        assert window.is_done is False
        results_dialog.assert_not_called()

    def test_results_are_shown_only_once_per_session(self, window, results_dialog):
        type_text(window, SAMPLE)
        type_text(window, SAMPLE)

        results_dialog.assert_called_once()

    def test_finishing_saves_the_session(self, window):
        type_text(window, SAMPLE)

        rows = saved_sessions(window)
        assert len(rows) == 1
        assert rows[0][2] == SAMPLE

    def test_finishing_records_a_final_sample_for_the_graph(self, window):
        window.start_practice()

        type_text(window, SAMPLE)

        assert window.stats_worker.samples != []

    def test_finishing_updates_the_streak(self, window):
        type_text(window, SAMPLE)

        assert window.data_manager.get_streak_info()["current_streak"] == 1


class TestResultsDialogRouting:
    def test_try_again_resets_the_same_sample(self, window, results_dialog):
        results_dialog.return_value.exec.return_value = QDialog.Accepted

        type_text(window, SAMPLE)

        assert window.sample_text == SAMPLE
        assert window.is_done is False
        assert window.input_edit.toPlainText() == ""

    def test_new_text_loads_a_fresh_sample(self, window, results_dialog, monkeypatch):
        results_dialog.return_value.exec.return_value = NEW_TEXT_RESULT
        monkeypatch.setattr(main_window, "generate_mixed_text", lambda length: "a brand new sample")

        type_text(window, SAMPLE)

        assert window.sample_text == "a brand new sample"
        assert window.is_done is False

    def test_closing_leaves_the_finished_session_alone(self, window, results_dialog):
        results_dialog.return_value.exec.return_value = QDialog.Rejected

        type_text(window, SAMPLE)

        assert window.is_done is True
        assert window.input_edit.toPlainText() == SAMPLE


class TestSentenceSpacing:
    def test_the_switch_sits_just_left_of_the_other_controls(self, window):
        header = window.word_count_combo.parentWidget().layout().itemAt(0).layout()
        order = [header.itemAt(i).widget() for i in range(header.count())]
        controls = [window.spacing_switch, window.word_count_combo, window.new_text_button]

        assert [order.index(widget) for widget in controls] == sorted(
            order.index(widget) for widget in controls
        )
        assert header.itemAt(order.index(window.spacing_switch) - 1).spacerItem() is not None

    def test_clicking_the_switch_double_spaces(self, window):
        window.sample_text = "One two. Three four."

        window.spacing_switch.click()

        assert window.sample_text == "One two.  Three four."
        assert window.sentence_gap == 2

    PASSAGE = "One two. Three four."

    def choose(self, window, gap):
        window.spacing_switch.setChecked(gap == 2)

    def test_single_spacing_is_the_default(self, window):
        assert window.sentence_gap == 1
        assert window.spacing_switch.isChecked() is False

    def test_double_spacing_respaces_the_same_passage(self, window, monkeypatch):
        monkeypatch.setattr(main_window, "generate_mixed_text", lambda length: pytest.fail("regenerated"))
        window.sample_text = self.PASSAGE

        self.choose(window, 2)

        assert window.sample_text == "One two.  Three four."
        assert window.text_label.toPlainText() == "One two.  Three four."

    def test_switching_back_restores_single_spaces(self, window):
        window.sample_text = self.PASSAGE
        self.choose(window, 2)

        self.choose(window, 1)

        assert window.sample_text == self.PASSAGE

    def test_changing_the_spacing_resets_typing(self, window):
        window.sample_text = self.PASSAGE
        type_text(window, "One two.")

        self.choose(window, 2)

        assert window.input_edit.toPlainText() == ""
        assert window.start_time is None

    def test_new_text_uses_the_chosen_spacing(self, window, monkeypatch):
        self.choose(window, 2)
        monkeypatch.setattr(main_window, "generate_mixed_text", lambda length: self.PASSAGE)

        window.load_new_sample_text()

        assert window.sample_text == "One two.  Three four."

    def test_the_choice_is_remembered(self, window):
        self.choose(window, 2)

        assert window.data_manager.get_setting(main_window.SENTENCE_GAP_SETTING) == 2

    def test_a_new_window_starts_with_the_saved_spacing(self, window, monkeypatch):
        window.data_manager.save_setting(main_window.SENTENCE_GAP_SETTING, 2)
        monkeypatch.setattr(main_window, "DataManager", lambda: window.data_manager)
        monkeypatch.setattr(main_window, "generate_mixed_text", lambda length: self.PASSAGE)

        fresh = main_window.TypingPracticeApp()

        assert fresh.spacing_switch.isChecked() is True
        assert fresh.sample_text == "One two.  Three four."
        fresh.deleteLater()

    @pytest.mark.parametrize("stored", [3, "2", [2], None])
    def test_an_unusable_saved_value_falls_back_to_single(self, window, stored):
        window.data_manager.save_setting(main_window.SENTENCE_GAP_SETTING, stored)

        assert main_window.saved_sentence_gap(window.data_manager) == 1

    def test_an_unreadable_setting_falls_back_to_single(self, window):
        with patch.object(window.data_manager, "get_setting", side_effect=main_window.StorageError("x")):
            assert main_window.saved_sentence_gap(window.data_manager) == 1

    def test_a_failed_save_still_respaces(self, window):
        window.sample_text = self.PASSAGE
        with patch.object(window.data_manager, "save_setting", side_effect=main_window.StorageError("x")):
            self.choose(window, 2)

        assert window.sample_text == "One two.  Three four."


class TestSampleLength:
    def test_choosing_a_word_count_regenerates_the_sample(self, window, monkeypatch):
        requested = []
        monkeypatch.setattr(
            main_window, "generate_mixed_text", lambda length: requested.append(length) or "regenerated"
        )

        window.word_count_combo.setCurrentIndex(window.word_count_combo.findData(100))

        assert window.text_length == 100
        assert requested == [100]
        assert window.sample_text == "regenerated"

    def test_loading_new_text_resets_progress(self, window):
        type_text(window, "the quick")

        window.load_new_sample_text()

        assert window.input_edit.toPlainText() == ""
        assert window.progress_bar.value() == 0
        assert window.start_time is None


class TestVisualConsistency:
    def test_no_toolbar_button_carries_a_platform_icon(self, window):
        buttons = [
            window.start_button,
            window.reset_button,
            window.new_text_button,
            window.history_button,
        ]

        assert all(button.icon().isNull() for button in buttons)

    def test_button_labels_are_not_clipped(self, qapp, window):
        window.show()
        qapp.processEvents()

        for button in (window.start_button, window.reset_button,
                       window.new_text_button, window.history_button):
            needed = button.fontMetrics().boundingRect(button.text())
            assert button.width() >= needed.width(), button.text()
            assert button.height() >= needed.height(), button.text()

    def test_only_the_primary_action_is_filled(self, window):
        assert "background-color" in window.start_button.styleSheet()
        for button in (window.reset_button, window.new_text_button, window.history_button):
            assert "background-color: transparent" in button.styleSheet(), button.text()


class TestWindowSizing:
    def test_the_window_is_tall_enough_for_its_contents(self, window):
        window.show()

        assert window.layout().minimumSize().height() <= window.height()

    def test_the_minimum_height_follows_the_layout(self, window):
        window.show()

        assert window.minimumHeight() >= window.layout().minimumSize().height()

    def test_showing_the_camera_preview_keeps_the_window_fitting(self, qapp, window):
        window.show()
        qapp.processEvents()

        window.camera_panel.preview.show()
        qapp.processEvents()

        assert window.layout().minimumSize().height() <= window.height()
        assert window.layout().minimumSize().height() <= window.height()

    def test_hiding_the_preview_never_leaves_content_clipped(self, qapp, window):
        window.show()
        window.camera_panel.preview.show()
        qapp.processEvents()

        window.camera_panel.preview.hide()
        qapp.processEvents()

        assert window.layout().minimumSize().height() <= window.height()
        assert window.minimumHeight() == window.layout().minimumSize().height()

    def test_no_explicit_minimum_height_overrides_the_layout(self, qapp, window):
        window.show()
        qapp.processEvents()

        assert window.minimumHeight() == window.layout().minimumSize().height()

    def test_the_window_is_wide_enough(self, window):
        window.show()

        assert window.width() >= window.minimumWidth()


    def test_turning_the_camera_on_does_not_resize_the_window(self, qapp, window):
        window.show()
        qapp.processEvents()
        before = window.height()

        window.camera_panel.preview.show()
        window.camera_panel.set_feedback("Keys calibrated. Start typing.", "#fff")
        qapp.processEvents()

        assert window.height() == before


def live_stats(window):
    return (
        window.speed_value.text(), window.accuracy_value.text(), window.time_value.text()
    )


class TestLiveStatsDisplay:
    def test_nothing_is_shown_before_typing(self, window):
        assert live_stats(window) == (main_window.NO_VALUE,) * 3

    def test_the_figures_are_rounded(self, window):
        window.start_time = 1.0

        window.stats_updated.emit("42.61", "97.50%", "75s")

        assert live_stats(window) == ("43", "98%", "1:15")

    def test_the_first_seconds_show_only_the_clock(self, window):
        window.start_time = 1.0

        window.stats_updated.emit("600.00", "100.00%", "1s")

        assert live_stats(window) == (main_window.NO_VALUE, main_window.NO_VALUE, "0:01")

    def test_resetting_clears_them(self, window):
        window.start_practice()
        window.stats_updated.emit("42.00", "97.00%", "9s")

        window.reset_practice()

        assert live_stats(window) == (main_window.NO_VALUE,) * 3

    def test_the_cursor_starts_in_the_typing_box(self, qapp, window):
        window.show()
        qapp.processEvents()

        assert window.focusWidget() is window.input_edit
        assert window.text_label.focusPolicy() == Qt.NoFocus


class TestLiveStats:
    def test_stats_before_the_session_starts_are_ignored(self, window):
        received = []
        window.stats_updated.connect(lambda *args: received.append(args))

        window.update_stats("42", "99%")

        assert received == []

    def test_stats_are_forwarded_and_remembered(self, window):
        received = []
        window.stats_updated.connect(lambda *args: received.append(args))
        window.start_practice()

        window.update_stats("42", "99%")

        assert window.last_wpm == "42"
        assert window.last_accuracy == "99%"
        assert received[-1][:2] == ("42", "99%")

    def test_the_tick_reuses_the_last_known_stats(self, window):
        window.start_practice()
        window.update_stats("42", "99%")
        received = []
        window.stats_updated.connect(lambda *args: received.append(args))

        window.update_time()

        assert received[-1][:2] == ("42", "99%")

    def test_the_tick_does_nothing_before_the_session_starts(self, window):
        received = []
        window.stats_updated.connect(lambda *args: received.append(args))

        window.update_time()

        assert received == []
        assert window.stats_worker.samples == []


class TestHistory:
    def test_history_reports_when_there_is_nothing_to_show(self, window, history_dialog):
        with patch.object(main_window, "show_message") as message:
            window.show_history_dialog()

        message.assert_called_once()
        history_dialog.assert_not_called()

    def test_history_opens_once_a_session_exists(self, window, history_dialog):
        type_text(window, SAMPLE)

        with patch.object(main_window, "show_message") as message:
            window.show_history_dialog()

        message.assert_not_called()
        history_dialog.assert_called_once_with(window.data_manager, window)
        history_dialog.return_value.exec.assert_called_once()


class TestMessageBox:
    def test_show_message_builds_a_dismissable_dialog(self, window):
        shown = []

        with patch.object(QDialog, "exec", lambda self: shown.append(self)):
            main_window.show_message(window, "A title", "A message")

        assert len(shown) == 1
        dialog = shown[0]
        assert dialog.windowTitle() == "A title"
        assert [label.text() for label in dialog.findChildren(QLabel)] == ["A title", "A message"]


class TestPressAttribution:
    def test_keystrokes_are_ignored_while_tracking_is_off(self, window):
        window.receive_keystroke("f", 1.0)

        assert window.attributor.pending == 0

    def test_keystrokes_are_queued_while_tracking_is_on(self, tracking_window):
        tracking_window.receive_keystroke("f", 1.0)

        assert tracking_window.attributor.pending == 1

    def test_keystrokes_are_ignored_once_the_session_is_finished(self, tracking_window):
        tracking_window.is_done = True

        tracking_window.receive_keystroke("f", 1.0)

        assert tracking_window.attributor.pending == 0

    def test_typing_through_the_input_reaches_the_attributor(self, tracking_window):
        tracking_window.input_edit.key_pressed.emit("f", 1.0)

        assert tracking_window.attributor.pending == 1

    def test_a_press_is_attributed_and_shown(self, tracking_window):
        play_press(tracking_window, "f", hands.LEFT_INDEX)

        assert [item.finger for item in tracking_window.attributions] == [
            hands.LEFT_INDEX
        ]
        assert tracking_window.guide.feedback.text() == "F: correct finger"

    def test_a_correct_press_is_shown_in_the_success_colour(self, tracking_window):
        play_press(tracking_window, "f", hands.LEFT_INDEX)

        assert STANDARD.correct in tracking_window.guide.feedback.styleSheet()

    def test_a_wrong_press_is_shown_in_the_warning_colour(self, tracking_window):
        play_press(tracking_window, "y", hands.LEFT_INDEX)

        assert STANDARD.incorrect in tracking_window.guide.feedback.styleSheet()
        assert tracking_window.attributions[0].correct is False

    def test_an_unseen_press_is_shown_in_the_muted_colour(self, tracking_window):
        play_press(tracking_window, "t", None)

        assert main_window.styles.TEXT_MUTED in tracking_window.guide.feedback.styleSheet()
        assert tracking_window.attributions[0].finger is None

    def test_resetting_clears_the_tally_and_the_feedback(self, tracking_window):
        play_press(tracking_window, "f", hands.LEFT_INDEX)

        tracking_window.reset_practice()

        assert tracking_window.attributions == []
        assert tracking_window.attributor.pending == 0
        assert tracking_window.guide.feedback.text() == ""
        assert tracking_window.guide.tally.text() == ""

    def test_the_report_counts_the_presses_of_the_session(self, tracking_window):
        play_press(tracking_window, "f", hands.LEFT_INDEX)
        play_press(tracking_window, "t", hands.LEFT_MIDDLE)

        report = tracking_window.finger_report()

        assert report.attributed == 2
        assert report.correct == 1

    def test_the_space_bar_is_not_judged(self, tracking_window):
        tracking_window.sample_text = " "

        tracking_window.receive_keystroke(" ", 1.0)

        assert tracking_window.attributor.pending == 0

    def test_nothing_is_judged_once_the_calibration_is_dropped(self, tracking_window):
        tracking_window.camera_panel.keyboard_changed.emit(None)

        tracking_window.receive_keystroke("f", 1.0)

        assert tracking_window.attributor.pending == 0

    def test_calibrating_puts_the_cursor_back_in_the_text(self, tracking_window, monkeypatch):
        focused = []
        monkeypatch.setattr(tracking_window.input_edit, "setFocus", lambda: focused.append(1))

        tracking_window.camera_panel.keyboard_changed.emit(None)
        assert focused == []

        tracking_window.camera_panel.keyboard_changed.emit(hands.KEYBOARD)
        assert focused == [1]

    def test_resetting_keeps_the_calibration(self, tracking_window):
        tracking_window.reset_practice()

        assert tracking_window.attributor.keyboard == hands.KEYBOARD

    def test_the_report_flushes_a_keystroke_the_camera_never_caught_up_with(
        self, tracking_window
    ):
        tracking_window.receive_keystroke(SAMPLE[0], 1.0)

        report = tracking_window.finger_report()

        assert tracking_window.attributor.pending == 0
        assert report.unattributed == 1

    def test_a_window_with_no_camera_reports_nothing(self, window):
        assert window.finger_report().attributed == 0

    def test_finishing_a_session_hands_the_report_to_the_dialog(
        self, tracking_window, results_dialog
    ):
        play_press(tracking_window, "f", hands.LEFT_INDEX)
        type_text(tracking_window, SAMPLE)

        report = results_dialog.call_args[0][2]

        assert report.attributed == 1
        assert report.correct == 1


def state_at(window, position):
    cursor = window.text_label.textCursor()
    cursor.setPosition(position + 1)
    text_format = cursor.charFormat()
    return text_format.foreground().color().name(), text_format.fontUnderline()


WRONG_FINGER = (main_window.styles.WARNING, True)
RIGHT_FINGER = (STANDARD.correct, False)
WRONG_LETTER = (STANDARD.incorrect, False)


def type_with(window, character, finger):
    at = 10.0 + len(window.attributions) * 100.0
    with patch("fingerpunch.ui.widgets.time.monotonic", return_value=at):
        QTest.keyClicks(window.input_edit, character)
    for item in hands.pressing(finger, character, at):
        window.receive_landmarks(item)


class TestFingerGuide:
    def test_it_opens_on_the_first_letter(self, window):
        assert window.guide.view.target == SAMPLE[0]
        assert window.guide.finger.text() == "Left index finger"

    def test_it_follows_the_typing_without_a_camera(self, window):
        type_text(window, SAMPLE[:1])
        assert window.guide.view.target == SAMPLE[1]

        type_text(window, SAMPLE[:3])
        assert window.guide.view.target == " "

        type_text(window, SAMPLE[:2])
        assert window.guide.view.target == SAMPLE[2]

    def test_finishing_leaves_nothing_to_press(self, window):
        window.show_results_dialog = lambda: None

        type_text(window, SAMPLE)

        assert window.guide.view.target is None
        assert window.guide.title.text() == finger_guide.NO_KEY_TITLE

    def test_wrong_letters_at_the_end_are_pointed_out(self, window):
        type_text(window, "x" * len(SAMPLE))

        assert window.guide.title.text() == finger_guide.FIX_TITLE

    def test_new_text_restarts_it(self, window, monkeypatch):
        type_text(window, SAMPLE[:3])
        monkeypatch.setattr(main_window, "generate_mixed_text", lambda length: "Jury")

        window.load_new_sample_text()

        assert window.guide.view.target == "J"

    def test_replacing_the_sample_is_enough_to_restart_it(self, window):
        window.sample_text = "Jury"

        assert window.guide.view.target == "J"

    def test_the_hint_follows_the_tracking_state(self, window, monkeypatch):
        panel = window.camera_panel
        assert window.guide.feedback.text() == main_window.TRACKING_HINT

        monkeypatch.setattr(type(panel), "is_tracking", property(lambda panel: True))
        panel.tracking_changed.emit(True)
        assert window.guide.feedback.text() == main_window.CALIBRATE_HINT

        panel.keyboard_changed.emit(hands.KEYBOARD)
        assert window.guide.feedback.text() == ""

        monkeypatch.setattr(type(panel), "is_tracking", property(lambda panel: False))
        panel.tracking_changed.emit(False)
        assert window.guide.feedback.text() == main_window.TRACKING_HINT


class TestCorrectedMistakes:
    @pytest.mark.parametrize(
        "wrong, finger", [("y", hands.LEFT_INDEX), ("r", hands.LEFT_INDEX), (" ", None)]
    )
    def test_fixing_a_wrong_key_keeps_both_scores_below_perfect(
        self, tracking_window, wrong, finger
    ):
        tracking_window.sample_text = "try"
        type_with(tracking_window, wrong, finger)
        QTest.keyClick(tracking_window.input_edit, Qt.Key_Backspace)

        type_with(tracking_window, "t", hands.LEFT_INDEX)

        report = tracking_window.finger_report()
        assert (report.correct, report.attributed) == (1, 2)
        assert tracking_window.stats_worker.get_final_stats()["accuracy"] == pytest.approx(50.0)
        assert tracking_window.guide.tally.text() == "Correct finger: 1 of 2"

    def test_keys_past_the_end_of_the_sample_are_not_scored(self, tracking_window):
        tracking_window.sample_text = "t"
        type_text(tracking_window, "x")
        tracking_window.input_edit.moveCursor(QTextCursor.End)

        tracking_window.receive_keystroke("f", 1.0)

        assert tracking_window.attributor.pending == 0


class TestWrongFingersInTheText:
    def test_a_letter_typed_with_the_wrong_finger_is_marked(self, tracking_window):
        type_with(tracking_window, "t", hands.LEFT_INDEX)
        type_with(tracking_window, "h", hands.LEFT_INDEX)

        assert state_at(tracking_window, 0) == RIGHT_FINGER
        assert state_at(tracking_window, 1) == WRONG_FINGER

    def test_the_mark_stays_while_typing_goes_on(self, tracking_window):
        type_with(tracking_window, "t", hands.LEFT_MIDDLE)

        type_with(tracking_window, "h", hands.RIGHT_INDEX)

        assert state_at(tracking_window, 0) == WRONG_FINGER

    def test_retyping_it_with_the_right_finger_clears_the_mark(self, tracking_window):
        type_with(tracking_window, "t", hands.LEFT_MIDDLE)

        QTest.keyClick(tracking_window.input_edit, Qt.Key_Backspace)
        assert state_at(tracking_window, 0) == (main_window.styles.TEXT_PRIMARY, False)
        type_with(tracking_window, "t", hands.LEFT_INDEX)

        assert state_at(tracking_window, 0) == RIGHT_FINGER

    def test_a_retyped_letter_is_not_blamed_before_it_is_judged(self, tracking_window):
        type_with(tracking_window, "t", hands.LEFT_MIDDLE)
        QTest.keyClick(tracking_window.input_edit, Qt.Key_Backspace)

        QTest.keyClicks(tracking_window.input_edit, "t")

        assert state_at(tracking_window, 0) == RIGHT_FINGER

    def test_the_latest_of_two_late_results_wins(self, tracking_window):
        type_text(tracking_window, "t")
        keystroke = Keystroke(1.0, "t", hands.LEFT_INDEX, 0)

        tracking_window._mark_finger(Attribution(keystroke, hands.LEFT_MIDDLE))
        assert state_at(tracking_window, 0) == WRONG_FINGER
        tracking_window._mark_finger(Attribution(keystroke, hands.LEFT_INDEX))

        assert state_at(tracking_window, 0) == RIGHT_FINGER

    def test_a_wrong_letter_stays_red_whatever_the_finger(self, tracking_window):
        type_with(tracking_window, "y", hands.LEFT_INDEX)

        assert tracking_window.attributions[0].finger == hands.LEFT_INDEX
        assert state_at(tracking_window, 0) == WRONG_LETTER

    def test_a_late_result_for_a_deleted_letter_marks_nothing(self, tracking_window):
        QTest.keyClicks(tracking_window.input_edit, "t")
        (pending,) = tracking_window.attributor._pending
        QTest.keyClick(tracking_window.input_edit, Qt.Key_Backspace)

        for item in hands.pressing(hands.LEFT_MIDDLE, "t", pending.timestamp):
            tracking_window.receive_landmarks(item)

        assert len(tracking_window.attributions) == 1
        assert state_at(tracking_window, 0) == (main_window.styles.TEXT_PRIMARY, False)

    def test_a_late_result_does_not_mark_the_letter_that_replaced_it(self, tracking_window):
        tracking_window._highlighted = "t"
        keystroke = Keystroke(1.0, "h", hands.RIGHT_INDEX, 0)

        tracking_window._mark_finger(Attribution(keystroke, hands.LEFT_INDEX))

        assert tracking_window._wrong_fingers == set()

    def test_a_press_past_the_end_of_the_sample_is_ignored(self, tracking_window):
        type_text(tracking_window, "x" * len(SAMPLE) + "f")
        keystroke = Keystroke(1.0, "f", hands.LEFT_INDEX, len(SAMPLE))

        tracking_window._mark_finger(Attribution(keystroke, hands.RIGHT_INDEX))

        assert tracking_window._wrong_fingers == set()

    def test_new_text_starts_unmarked(self, tracking_window):
        type_with(tracking_window, "t", hands.LEFT_MIDDLE)

        tracking_window.load_new_sample_text()
        type_text(tracking_window, "t")

        assert state_at(tracking_window, 0) == RIGHT_FINGER


class TestWrongSpaces:
    def test_a_wrong_key_in_place_of_a_space_is_visible(self, window):
        position = SAMPLE.index(" ")
        type_text(window, SAMPLE[:position] + "x")
        cursor = window.text_label.textCursor()
        cursor.setPosition(position + 1)

        background = cursor.charFormat().background().color().name()
        assert background == STANDARD.incorrect_background

        type_text(window, SAMPLE[: position + 1])
        assert cursor.charFormat().background().style() == Qt.NoBrush


class TestReadingAhead:
    def test_the_next_line_stays_in_view_while_typing(self, qapp, window):
        window.sample_text = "the quick brown fox jumps over the lazy dog " * 20
        window.show()
        qapp.processEvents()

        for end in range(100, 600, 25):
            type_text(window, window.sample_text[:end])
            line = window.text_label.cursorRect()

            assert line.top() >= 0
            assert line.bottom() + line.height() <= window.text_label.viewport().height()


class TestPalette:
    def test_the_window_starts_on_the_standard_palette(self, window):
        assert window.palette is STANDARD
        assert window.guide.palette is STANDARD

    def test_switching_recolours_the_text_already_typed(self, window):
        type_text(window, "the qx")

        window.apply_palette(COLORBLIND)

        assert state_at(window, 0) == (COLORBLIND.correct, False)
        assert state_at(window, 5) == (COLORBLIND.incorrect, False)
        assert window.guide.palette is COLORBLIND

    def test_new_typing_uses_the_chosen_palette(self, window):
        window.apply_palette(COLORBLIND)

        type_text(window, "t")

        assert state_at(window, 0) == (COLORBLIND.correct, False)

    def test_the_choice_is_remembered_for_the_next_window(self, window, monkeypatch):
        window.apply_palette(COLORBLIND)
        monkeypatch.setattr(main_window, "DataManager", lambda: window.data_manager)

        fresh = main_window.TypingPracticeApp()

        assert fresh.palette is COLORBLIND
        assert fresh.guide.palette is COLORBLIND
        fresh.deleteLater()

    def test_the_settings_button_opens_the_dialog_on_the_current_palette(self, window):
        with patch.object(main_window, "SettingsDialog") as dialog:
            window.settings_button.click()

        dialog.assert_called_once_with(STANDARD, window)
        dialog.return_value.palette_chosen.connect.assert_called_once_with(window.apply_palette)
        dialog.return_value.exec.assert_called_once()
