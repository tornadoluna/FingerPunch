from __future__ import annotations

import logging
from datetime import datetime, timedelta

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from fingerpunch.storage.data_manager import (
    DataManager,
    ImprovementMetrics,
    PersonalBest,
    Session,
    StorageError,
)
from fingerpunch.ui import charts, styles
from fingerpunch.ui.activity_strip import ActivityStrip, recent_activity
from fingerpunch.ui.widgets import (
    Card,
    ComboBox,
    StatTile,
    confirm,
    make_button,
    make_label,
    show_message,
    tile_row,
)

logger = logging.getLogger(__name__)

SESSION_COLUMNS = ["Date", "Time", "WPM", "Accuracy", "Characters", "Keystrokes", "Efficiency"]
FIRST_NUMBER_COLUMN = 2
ROW_HEIGHT = 36
DATE_COLUMN_WIDTH = 130
RECENT_DAYS = 30
ALL_TIME_CHART = "All Time"
RECENT_CHART = f"Last {RECENT_DAYS} Days"
LENGTH_CHART = "By Text Length"
CHART_TYPES = [ALL_TIME_CHART, RECENT_CHART, LENGTH_CHART]
NO_SESSIONS_MESSAGE = "No sessions yet. Finish a practice text and it will show up here."
NO_RECENT_MESSAGE = f"No sessions in the last {RECENT_DAYS} days."
NO_BESTS_MESSAGE = "No personal bests yet. Finish a practice text to set your first."


def format_day(moment: datetime) -> str:
    return f"{moment:%b} {moment.day}, {moment.year}"


def count_days(days: int) -> str:
    return f"{days} day{'' if days == 1 else 's'}"


class HistoryDialog(QDialog):
    """Tabbed view of session history, performance analytics, and progress."""

    def __init__(self, data_manager: DataManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.data_manager = data_manager
        self._hover: charts.TrendHover | None = None
        self.setWindowTitle("Typing History")
        self.setModal(True)
        self.setStyleSheet(styles.WINDOW_STYLE)
        self.resize(860, 700)
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout()
        layout.setSpacing(14)
        layout.setContentsMargins(24, 24, 24, 20)
        layout.addWidget(
            make_label("Typing History", 20, styles.TEXT_PRIMARY, QFont.Weight.Bold)
        )

        self.summary = QWidget()
        self.summary_tiles = {
            name: StatTile(name, "")
            for name in (
                "Sessions", "Best Speed", "Best Accuracy", "Average Speed", "Average Accuracy"
            )
        }
        summary_row = tile_row(list(self.summary_tiles.values()))
        summary_row.setContentsMargins(0, 0, 0, 0)
        self.summary.setLayout(summary_row)
        layout.addWidget(self.summary)
        self._update_summary()

        self.tabs = QTabWidget()
        self.tabs.setStyleSheet(styles.TAB_STYLE)
        layout.addWidget(self.tabs, 1)
        self._rebuild_tabs()

        self.close_button = make_button("Close", styles.secondary_button_style())
        self.close_button.clicked.connect(self.reject)
        self.delete_button = make_button("Delete Session", styles.danger_button_style())
        self.delete_button.clicked.connect(self._delete_selected_session)
        footer = QHBoxLayout()
        footer.setSpacing(10)
        footer.addWidget(self.delete_button)
        footer.addStretch()
        footer.addWidget(self.close_button)
        layout.addLayout(footer)

        self.setLayout(layout)
        self.tabs.currentChanged.connect(self._update_delete_button)
        self._update_delete_button()

    def _update_summary(self) -> None:
        stats = self.data_manager.get_session_stats()
        self.summary.setVisible(stats["total_sessions"] > 0)
        for name, text in (
            ("Sessions", f"{stats['total_sessions']}"),
            ("Best Speed", f"{stats['best_wpm']} WPM"),
            ("Best Accuracy", f"{stats['best_accuracy']}%"),
            ("Average Speed", f"{stats['avg_wpm']} WPM"),
            ("Average Accuracy", f"{stats['avg_accuracy']}%"),
        ):
            self.summary_tiles[name].value.setText(text)

    def _rebuild_tabs(self) -> None:
        current = max(self.tabs.currentIndex(), 0)
        while self.tabs.count():
            widget = self.tabs.widget(0)
            self.tabs.removeTab(0)
            widget.deleteLater()

        self.tabs.addTab(self._build_sessions_tab(), "Sessions")
        self.tabs.addTab(self._build_analytics_tab(), "Analytics")
        self.tabs.addTab(self._build_progress_tab(), "Progress")
        self.tabs.setCurrentIndex(min(current, self.tabs.count() - 1))

    def _build_sessions_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 8, 0, 0)

        self.sessions_table = QTableWidget()
        self.sessions_table.setColumnCount(len(SESSION_COLUMNS))
        self.sessions_table.setHorizontalHeaderLabels(SESSION_COLUMNS)
        self.sessions_table.setFont(styles.ui_font(11))
        self.sessions_table.setStyleSheet(styles.TABLE_STYLE)
        self.sessions_table.setShowGrid(False)
        self.sessions_table.setWordWrap(False)
        self.sessions_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.sessions_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.sessions_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.sessions_table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.sessions_table.verticalHeader().setVisible(False)
        self.sessions_table.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        header = self.sessions_table.horizontalHeader()
        header.setFont(styles.ui_font(10, QFont.Weight.DemiBold))
        header.setHighlightSections(False)
        header.setSectionResizeMode(QHeaderView.Stretch)
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        header.resizeSection(0, DATE_COLUMN_WIDTH)
        for column in range(len(SESSION_COLUMNS)):
            self.sessions_table.horizontalHeaderItem(column).setTextAlignment(
                self._cell_alignment(column)
            )
        layout.addWidget(self.sessions_table)

        self.empty_label = make_label(NO_SESSIONS_MESSAGE, 12)
        self.empty_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.empty_label)

        self._populate_sessions_table()
        self.sessions_table.itemSelectionChanged.connect(self._update_delete_button)
        widget.setLayout(layout)
        return widget

    @staticmethod
    def _cell_alignment(column: int) -> Qt.AlignmentFlag:
        side = Qt.AlignRight if column >= FIRST_NUMBER_COLUMN else Qt.AlignLeft
        return side | Qt.AlignVCenter

    @staticmethod
    def _session_cells(session: Session) -> list[str]:
        moment = datetime.fromisoformat(session.date)
        return [
            format_day(moment),
            f"{moment:%H:%M}",
            f"{session.wpm:.1f}",
            f"{session.accuracy:.1f}%",
            f"{session.total_chars}",
            f"{session.keystrokes}",
            f"{session.efficiency:.1f}%",
        ]

    def _populate_sessions_table(self) -> None:
        sessions = self.data_manager.get_all_sessions()
        self.sessions_table.setRowCount(len(sessions))
        for row, session in enumerate(sessions):
            for column, text in enumerate(self._session_cells(session)):
                item = QTableWidgetItem(text)
                item.setTextAlignment(self._cell_alignment(column))
                if column == 0:
                    item.setData(Qt.UserRole, session.id)
                self.sessions_table.setItem(row, column, item)
        self.sessions_table.setVisible(bool(sessions))
        self.empty_label.setVisible(not sessions)

    def _selected_session_id(self) -> int | None:
        row = self.sessions_table.currentRow()
        if row < 0 or not self.sessions_table.selectionModel().hasSelection():
            return None
        item = self.sessions_table.item(row, 0)
        return None if item is None else item.data(Qt.UserRole)

    def _update_delete_button(self) -> None:
        self.delete_button.setVisible(
            self.tabs.currentIndex() == 0 and self.sessions_table.rowCount() > 0
        )
        self.delete_button.setEnabled(self._selected_session_id() is not None)

    def _delete_selected_session(self) -> None:
        session_id = self._selected_session_id()
        if session_id is None:
            return

        if not confirm(self, "Delete session", "Delete this session? This cannot be undone."):
            return

        try:
            self.data_manager.delete_session(session_id)
            self.data_manager.update_streaks()
        except StorageError:
            logger.exception("Could not delete session %s", session_id)
            show_message(
                self,
                "Session not deleted",
                "That session could not be removed. Check the log for details.",
            )
            return

        logger.info("Deleted session %s", session_id)
        self._update_summary()
        self._rebuild_tabs()
        self._update_delete_button()

    def _build_analytics_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout()
        layout.setSpacing(10)
        layout.setContentsMargins(0, 14, 0, 0)

        self.chart_combo = ComboBox(min_width=150)
        self.chart_combo.addItems(CHART_TYPES)
        self.chart_combo.currentTextChanged.connect(self._update_analytics_chart)
        selector_row = QHBoxLayout()
        selector_row.setSpacing(10)
        selector_row.addWidget(make_label("Show", 11))
        selector_row.addWidget(self.chart_combo)
        selector_row.addStretch()
        layout.addLayout(selector_row)

        card = Card()
        self.analytics_canvas = charts.new_canvas(8, 4.6)
        card.body.addWidget(self.analytics_canvas)
        layout.addWidget(card, 1)

        self._update_analytics_chart(ALL_TIME_CHART)
        widget.setLayout(layout)
        return widget

    def _update_analytics_chart(self, chart_type: str) -> None:
        if self._hover is not None:
            self._hover.disconnect()
            self._hover = None

        sessions = self.data_manager.get_all_sessions()
        if not sessions:
            charts.draw_message(self.analytics_canvas, NO_SESSIONS_MESSAGE)
            return
        if chart_type == LENGTH_CHART:
            groups = charts.group_by_length(self.data_manager.get_performance_by_length())
            charts.draw_by_length(self.analytics_canvas, groups)
            return
        if chart_type == RECENT_CHART:
            cutoff = datetime.now() - timedelta(days=RECENT_DAYS)
            sessions = [
                session for session in sessions if datetime.fromisoformat(session.date) >= cutoff
            ]
        if not sessions:
            charts.draw_message(self.analytics_canvas, NO_RECENT_MESSAGE)
            return
        charts.draw_trend(self.analytics_canvas, sessions)
        self._hover = charts.TrendHover(self.analytics_canvas, sessions)

    def _build_progress_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout()
        layout.setSpacing(12)
        layout.setContentsMargins(0, 14, 0, 0)
        cards = [self._build_personal_bests()]
        improvements = self.data_manager.get_improvement_metrics()
        if improvements["consistency_score"]:
            cards.append(self._build_improvement(improvements))
        cards.append(self._build_streaks())
        for card in cards:
            card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
            layout.addWidget(card)
        layout.addStretch()
        widget.setLayout(layout)
        return widget

    @staticmethod
    def _best_tile(name: str, best: PersonalBest, text: str) -> StatTile:
        note = format_day(datetime.fromisoformat(best["date"])) if best["date"] else ""
        return StatTile(name, text, note)

    def _build_personal_bests(self) -> Card:
        card = Card("Personal Bests")
        bests = self.data_manager.get_personal_bests()
        if not any(best["date"] for best in bests.values()):
            card.body.addWidget(make_label(NO_BESTS_MESSAGE, 11))
            return card

        speed, accuracy = bests["best_wpm"], bests["best_accuracy"]
        efficiency, characters = bests["best_efficiency"], bests["most_chars"]
        card.body.addLayout(
            tile_row(
                [
                    self._best_tile("Speed", speed, f"{speed['value']:.1f} WPM"),
                    self._best_tile("Accuracy", accuracy, f"{accuracy['value']:.1f}%"),
                    self._best_tile("Efficiency", efficiency, f"{efficiency['value']:.1f}%"),
                    self._best_tile("Characters", characters, f"{characters['value']}"),
                ]
            )
        )
        return card

    @staticmethod
    def _change_tile(name: str, change: float, unit: str) -> StatTile:
        color = styles.TEXT_PRIMARY
        if change:
            color = styles.SUCCESS if change > 0 else styles.DANGER
        return StatTile(name, f"{change:+.1f}{unit}", color=color)

    def _build_improvement(self, improvements: ImprovementMetrics) -> Card:
        card = Card("First Sessions Compared With Latest")
        card.body.addLayout(
            tile_row(
                [
                    self._change_tile("Speed", improvements["wpm_improvement"], " WPM"),
                    self._change_tile("Accuracy", improvements["accuracy_improvement"], "%"),
                    StatTile("Consistency", f"{improvements['consistency_score']:.0f} of 100"),
                ]
            )
        )
        return card

    def _build_streaks(self) -> Card:
        card = Card("Daily Practice")
        streak = self.data_manager.get_streak_info()
        days = recent_activity(self.data_manager.get_all_sessions(), datetime.now().date())
        practiced = sum(1 for day in days if day.sessions)
        card.body.addLayout(
            tile_row(
                [
                    StatTile("Current Streak", count_days(streak["current_streak"])),
                    StatTile("Longest Streak", count_days(streak["longest_streak"])),
                    StatTile(f"Last {len(days)} Days", f"{practiced} practiced"),
                ]
            )
        )
        card.body.addWidget(ActivityStrip(days))
        return card
