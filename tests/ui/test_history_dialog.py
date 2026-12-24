"""Tests for the history dialog's table rendering and analytics charts."""

import sqlite3
from datetime import datetime, timedelta

import pytest
from matplotlib.colors import to_hex
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QLabel

from fingerpunch.storage.data_manager import DataManager, Session
from fingerpunch.ui import history_dialog, styles
from fingerpunch.ui.activity_strip import ActivityStrip
from fingerpunch.ui.history_dialog import (
    ALL_TIME_CHART,
    CHART_TYPES,
    LENGTH_CHART,
    NO_BESTS_MESSAGE,
    NO_RECENT_MESSAGE,
    NO_SESSIONS_MESSAGE,
    RECENT_CHART,
    SESSION_COLUMNS,
    HistoryDialog,
    count_days,
    format_day,
)
from fingerpunch.ui.widgets import Card, StatTile


@pytest.fixture
def db(tmp_path):
    return DataManager(db_path=str(tmp_path / "history.db"))


def insert_session_at(db, date, wpm=50.0, accuracy=95.0, text_length=100,
                      total_chars=200, keystrokes=210, efficiency=95.0):
    with sqlite3.connect(db.db_path) as conn:
        conn.execute(
            'INSERT INTO sessions (date, wpm, accuracy, time_taken, total_chars,'
            ' keystrokes, efficiency, text_length, sample_text)'
            ' VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (date, wpm, accuracy, 30.0, total_chars, keystrokes, efficiency, text_length, 'sample'),
        )
        conn.commit()


def summary(widget):
    return {name: tile.value.text() for name, tile in widget.summary_tiles.items()}


def card_tiles(widget, heading):
    (card,) = [card for card in widget.findChildren(Card) if card.heading.text() == heading]
    return {tile.label.text(): tile for tile in card.findChildren(StatTile)}


def chart_messages(widget):
    return [text.get_text() for text in widget.analytics_canvas.figure.texts]


def session_row(date="2026-03-01T14:30:00", wpm=50.0, accuracy=95.0, time_taken=30.0,
                total_chars=200, keystrokes=210, efficiency=90.0, text_length=100):
    return Session(1, date, wpm, accuracy, time_taken, total_chars, keystrokes, efficiency,
                   text_length, "sample text")


@pytest.fixture
def dialog(qapp):
    created = []

    def build(data_manager):
        widget = HistoryDialog(data_manager)
        created.append(widget)
        return widget

    yield build
    for widget in created:
        widget.deleteLater()


class TestSessionTable:
    def test_an_empty_history_shows_headers_and_no_rows(self, dialog, db):
        widget = dialog(db)

        assert widget.sessions_table.rowCount() == 0
        headers = [
            widget.sessions_table.horizontalHeaderItem(i).text()
            for i in range(widget.sessions_table.columnCount())
        ]
        assert headers == SESSION_COLUMNS

    def test_each_session_becomes_one_row(self, dialog, db):
        for _ in range(3):
            insert_session_at(db, datetime.now().isoformat())
        widget = dialog(db)

        assert widget.sessions_table.rowCount() == 3

    def test_each_value_lands_in_its_own_column(self):
        cells = HistoryDialog._session_cells(
            session_row(wpm=61.25, accuracy=93.46, total_chars=237, keystrokes=259, efficiency=88.4)
        )

        assert cells == ["Mar 1, 2026", "14:30", "61.2", "93.5%", "237", "259", "88.4%"]

    def test_the_timestamp_is_split_into_date_and_time(self):
        cells = HistoryDialog._session_cells(session_row(date="2026-12-25T09:05:59"))

        assert cells[:2] == ["Dec 25, 2026", "09:05"]

    def test_time_taken_is_not_mistaken_for_a_displayed_column(self):
        cells = HistoryDialog._session_cells(session_row(time_taken=1234.5, total_chars=237))

        assert "1234.5" not in cells
        assert "237" in cells

    def test_the_row_carries_the_session_id(self, dialog, db):
        insert_session_at(db, datetime.now().isoformat())
        widget = dialog(db)

        stored = widget.sessions_table.item(0, 0).data(Qt.UserRole)
        assert stored == db.get_all_sessions()[0][0]

    def test_cells_cannot_be_edited(self, dialog, db):
        insert_session_at(db, datetime.now().isoformat())
        widget = dialog(db)

        assert widget.sessions_table.editTriggers() == QAbstractItemView.NoEditTriggers


class TestDeleteSession:
    def test_the_delete_button_starts_disabled(self, dialog, db):
        insert_session_at(db, datetime.now().isoformat())
        widget = dialog(db)

        assert widget.delete_button.isEnabled() is False

    def test_selecting_a_row_enables_the_delete_button(self, dialog, db):
        insert_session_at(db, datetime.now().isoformat())
        widget = dialog(db)

        widget.sessions_table.selectRow(0)

        assert widget.delete_button.isEnabled() is True

    def test_confirming_removes_the_session(self, dialog, db, monkeypatch):
        insert_session_at(db, datetime.now().isoformat(), wpm=40.0)
        insert_session_at(db, datetime.now().isoformat(), wpm=90.0)
        widget = dialog(db)
        monkeypatch.setattr(history_dialog, "confirm", lambda *args, **kwargs: True)

        widget.sessions_table.selectRow(0)
        widget._delete_selected_session()

        assert len(db.get_all_sessions()) == 1
        assert widget.sessions_table.rowCount() == 1

    def test_cancelling_keeps_the_session(self, dialog, db, monkeypatch):
        insert_session_at(db, datetime.now().isoformat())
        widget = dialog(db)
        monkeypatch.setattr(history_dialog, "confirm", lambda *args, **kwargs: False)

        widget.sessions_table.selectRow(0)
        widget._delete_selected_session()

        assert len(db.get_all_sessions()) == 1
        assert widget.sessions_table.rowCount() == 1

    def test_deleting_with_nothing_selected_does_nothing(self, dialog, db, monkeypatch):
        insert_session_at(db, datetime.now().isoformat())
        widget = dialog(db)
        asked = []
        monkeypatch.setattr(history_dialog, "confirm", lambda *a, **k: asked.append(True) or True)

        widget._delete_selected_session()

        assert asked == []
        assert len(db.get_all_sessions()) == 1

    def test_the_row_removed_is_the_row_selected(self, dialog, db, monkeypatch):
        insert_session_at(db, "2026-03-01T10:00:00", wpm=40.0)
        insert_session_at(db, "2026-03-02T10:00:00", wpm=90.0)
        widget = dialog(db)
        monkeypatch.setattr(history_dialog, "confirm", lambda *args, **kwargs: True)

        doomed = widget.sessions_table.item(0, 0).data(Qt.UserRole)
        widget.sessions_table.selectRow(0)
        widget._delete_selected_session()

        remaining = [session[0] for session in db.get_all_sessions()]
        assert doomed not in remaining

    def test_deleting_updates_the_summary_line(self, dialog, db, monkeypatch):
        insert_session_at(db, datetime.now().isoformat(), wpm=40.0)
        insert_session_at(db, datetime.now().isoformat(), wpm=900.0)
        widget = dialog(db)
        monkeypatch.setattr(history_dialog, "confirm", lambda *args, **kwargs: True)
        assert summary(widget)["Best Speed"] == "900.0 WPM"

        row = next(
            i for i in range(widget.sessions_table.rowCount())
            if widget.sessions_table.item(i, 2).text() == "900.0"
        )
        widget.sessions_table.selectRow(row)
        widget._delete_selected_session()

        assert summary(widget)["Best Speed"] == "40.0 WPM"

    def test_deleting_the_last_session_hides_the_summary(self, dialog, db, monkeypatch):
        insert_session_at(db, datetime.now().isoformat())
        widget = dialog(db)
        monkeypatch.setattr(history_dialog, "confirm", lambda *args, **kwargs: True)

        widget.sessions_table.selectRow(0)
        widget._delete_selected_session()

        assert widget.summary.isVisibleTo(widget) is False
        assert widget.sessions_table.rowCount() == 0

    def test_deleting_recalculates_the_streak(self, dialog, db, monkeypatch):
        insert_session_at(db, (datetime.now() - timedelta(days=1)).isoformat())
        insert_session_at(db, datetime.now().isoformat())
        widget = dialog(db)
        monkeypatch.setattr(history_dialog, "confirm", lambda *args, **kwargs: True)
        assert db.get_streak_info()["current_streak"] == 2

        yesterday = format_day(datetime.now() - timedelta(days=1))
        row = next(
            i for i in range(widget.sessions_table.rowCount())
            if widget.sessions_table.item(i, 0).text() == yesterday
        )
        widget.sessions_table.selectRow(row)
        widget._delete_selected_session()

        assert db.get_streak_info()["current_streak"] == 1

    def test_the_delete_button_disables_again_after_the_last_row_goes(self, dialog, db, monkeypatch):
        insert_session_at(db, datetime.now().isoformat())
        widget = dialog(db)
        monkeypatch.setattr(history_dialog, "confirm", lambda *args, **kwargs: True)

        widget.sessions_table.selectRow(0)
        widget._delete_selected_session()

        assert widget.delete_button.isEnabled() is False


class TestAnalyticsCharts:
    def test_every_chart_type_renders_on_an_empty_database(self, dialog, db):
        widget = dialog(db)

        for chart_type in CHART_TYPES:
            widget._update_analytics_chart(chart_type)

    def test_every_chart_type_renders_with_sessions(self, dialog, db):
        for offset in range(3):
            insert_session_at(db, (datetime.now() - timedelta(days=offset)).isoformat())
        widget = dialog(db)

        for chart_type in CHART_TYPES:
            widget._update_analytics_chart(chart_type)

    def test_performance_by_length_renders_across_several_lengths(self, dialog, db):
        for length in (10, 50, 200):
            insert_session_at(db, datetime.now().isoformat(), text_length=length)
        widget = dialog(db)

        widget._update_analytics_chart(LENGTH_CHART)

        assert widget.analytics_canvas.figure.axes != []

    def test_selecting_a_chart_from_the_combo_box_redraws(self, dialog, db):
        insert_session_at(db, datetime.now().isoformat())
        widget = dialog(db)

        for chart_type in CHART_TYPES:
            widget.chart_combo.setCurrentText(chart_type)
            assert widget.chart_combo.currentText() == chart_type

    def test_the_combo_box_offers_exactly_the_supported_charts(self, dialog, db):
        widget = dialog(db)

        offered = [widget.chart_combo.itemText(i) for i in range(widget.chart_combo.count())]
        assert offered == CHART_TYPES

    def test_an_empty_database_says_so_on_a_dark_background(self, dialog, db):
        widget = dialog(db)

        for chart_type in CHART_TYPES:
            widget._update_analytics_chart(chart_type)
            assert widget.analytics_canvas.figure.axes == []
            assert chart_messages(widget) == [NO_SESSIONS_MESSAGE]

        assert to_hex(widget.analytics_canvas.figure.get_facecolor()) == styles.BG_SURFACE

    def test_changing_the_chart_replaces_the_hover_readout(self, dialog, db):
        insert_session_at(db, datetime.now().isoformat())
        widget = dialog(db)
        first = widget._hover
        assert first is not None

        widget.chart_combo.setCurrentText(LENGTH_CHART)
        assert widget._hover is None

        widget.chart_combo.setCurrentText(ALL_TIME_CHART)
        assert widget._hover is not first

    def test_recent_activity_ignores_sessions_older_than_thirty_days(self, dialog, db):
        insert_session_at(db, (datetime.now() - timedelta(days=90)).isoformat())
        widget = dialog(db)

        widget._update_analytics_chart(RECENT_CHART)

        assert widget.analytics_canvas.figure.axes == []
        assert chart_messages(widget) == [NO_RECENT_MESSAGE]

    def test_recent_activity_plots_sessions_inside_the_window(self, dialog, db):
        insert_session_at(db, (datetime.now() - timedelta(days=90)).isoformat())
        insert_session_at(db, (datetime.now() - timedelta(days=2)).isoformat())
        widget = dialog(db)

        widget._update_analytics_chart(RECENT_CHART)

        assert len(widget.analytics_canvas.figure.axes[0].lines[0].get_xdata()) == 1


class TestSummary:
    def test_an_empty_database_shows_no_summary(self, dialog, db):
        assert dialog(db).summary.isVisibleTo(dialog(db)) is False

    def test_the_summary_reports_every_figure(self, dialog, db):
        insert_session_at(db, datetime.now().isoformat(), wpm=80.0, accuracy=99.0)
        insert_session_at(db, datetime.now().isoformat(), wpm=40.0, accuracy=91.0)
        widget = dialog(db)

        assert widget.summary.isVisibleTo(widget) is True
        assert summary(widget) == {
            "Sessions": "2",
            "Best Speed": "80.0 WPM",
            "Best Accuracy": "99.0%",
            "Average Speed": "60.0 WPM",
            "Average Accuracy": "95.0%",
        }


class TestDeleteButtonPlacement:
    def test_it_only_shows_beside_the_sessions(self, dialog, db):
        insert_session_at(db, datetime.now().isoformat())
        widget = dialog(db)
        seen = []

        for index in range(widget.tabs.count()):
            widget.tabs.setCurrentIndex(index)
            seen.append(widget.delete_button.isVisibleTo(widget))

        assert seen == [True, False, False]

    def test_an_empty_history_explains_itself_instead(self, dialog, db):
        widget = dialog(db)

        assert widget.delete_button.isVisibleTo(widget) is False
        assert widget.sessions_table.isVisibleTo(widget) is False
        assert widget.empty_label.isVisibleTo(widget) is True
        assert widget.empty_label.text() == NO_SESSIONS_MESSAGE

    def test_numbers_line_up_on_the_right(self, dialog, db):
        insert_session_at(db, datetime.now().isoformat())
        table = dialog(db).sessions_table

        right = [
            bool(table.item(0, column).textAlignment() & Qt.AlignRight)
            for column in range(len(SESSION_COLUMNS))
        ]
        assert right == [False, False] + [True] * 5

    def test_dates_fit_on_one_line(self, qapp, dialog, db):
        insert_session_at(db, "2026-12-28T10:00:00")
        widget = dialog(db)
        widget.show()
        qapp.processEvents()
        table = widget.sessions_table

        needed = table.fontMetrics().horizontalAdvance(table.item(0, 0).text())
        assert table.wordWrap() is False
        assert table.columnWidth(0) >= needed + 18


class TestProgressStyling:
    def test_progress_labels_do_not_paint_their_own_background(self, dialog, db):
        insert_session_at(db, datetime.now().isoformat(), wpm=77.0)
        widget = dialog(db)

        styled = [
            label for label in widget.findChildren(QLabel)
            if "color:" in label.styleSheet()
        ]
        assert styled
        for label in styled:
            assert "background: transparent" in label.styleSheet(), label.text()


class TestProgressTab:
    def test_an_empty_database_explains_there_are_no_bests_yet(self, dialog, db):
        texts = [label.text() for label in dialog(db).findChildren(QLabel)]

        assert NO_BESTS_MESSAGE in texts

    def test_personal_bests_carry_the_day_they_were_set(self, dialog, db):
        insert_session_at(
            db, "2026-03-01T10:00:00", wpm=77.0, accuracy=96.0, efficiency=91.0, total_chars=240
        )

        shown = card_tiles(dialog(db), "Personal Bests")

        assert {name: tile.value.text() for name, tile in shown.items()} == {
            "Speed": "77.0 WPM", "Accuracy": "96.0%", "Efficiency": "91.0%", "Characters": "240",
        }
        assert {tile.note.text() for tile in shown.values()} == {"Mar 1, 2026"}

    def test_a_session_scoring_zero_still_counts_as_having_bests(self, dialog, db):
        insert_session_at(db, datetime.now().isoformat(), wpm=0.0, accuracy=0.0, efficiency=0.0)

        shown = card_tiles(dialog(db), "Personal Bests")

        assert shown["Speed"].value.text() == "0.0 WPM"

    def test_gains_are_green_and_losses_are_red(self, dialog, db):
        insert_session_at(db, "2026-03-01T10:00:00", wpm=40.0, accuracy=97.0)
        insert_session_at(db, "2026-03-02T10:00:00", wpm=50.0, accuracy=95.0)

        shown = card_tiles(dialog(db), "First Sessions Compared With Latest")

        assert shown["Speed"].value.text() == "+10.0 WPM"
        assert styles.SUCCESS in shown["Speed"].value.styleSheet()
        assert shown["Accuracy"].value.text() == "-2.0%"
        assert styles.DANGER in shown["Accuracy"].value.styleSheet()

    def test_no_change_is_neither_green_nor_red(self, dialog, db):
        for day in (1, 2):
            insert_session_at(db, f"2026-03-0{day}T10:00:00")

        shown = card_tiles(dialog(db), "First Sessions Compared With Latest")

        assert styles.TEXT_PRIMARY in shown["Speed"].value.styleSheet()

    def test_one_session_is_not_compared_with_itself(self, dialog, db):
        insert_session_at(db, datetime.now().isoformat())

        headings = [card.heading.text() for card in dialog(db).findChildren(Card)]

        assert "First Sessions Compared With Latest" not in headings

    def test_the_streak_and_recent_days_are_shown(self, dialog, db):
        for offset in (0, 1, 5, 40):
            insert_session_at(db, (datetime.now() - timedelta(days=offset)).isoformat())
        widget = dialog(db)

        shown = card_tiles(widget, "Daily Practice")

        assert shown["Current Streak"].value.text() == "2 days"
        assert shown["Longest Streak"].value.text() == "2 days"
        assert shown["Last 14 Days"].value.text() == "3 practiced"
        (strip,) = widget.findChildren(ActivityStrip)
        assert strip.days[-1].sessions == 1

    def test_a_gap_since_the_last_session_shows_a_broken_streak(self, dialog, db):
        for offset in (5, 4, 3):
            insert_session_at(db, (datetime.now() - timedelta(days=offset)).isoformat())

        shown = card_tiles(dialog(db), "Daily Practice")

        assert shown["Current Streak"].value.text() == "0 days"
        assert shown["Longest Streak"].value.text() == "3 days"

    def test_a_single_day_is_not_plural(self):
        assert [count_days(days) for days in (0, 1, 2)] == ["0 days", "1 day", "2 days"]
