from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from typing import NamedTuple

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent
from PySide6.QtWidgets import QWidget

from fingerpunch.storage.data_manager import Session
from fingerpunch.ui import styles

STRIP_DAYS = 14
CELL_HEIGHT = 26.0
CELL_GAP = 6.0
LABEL_HEIGHT = 18.0


class ActivityDay(NamedTuple):
    day: date
    sessions: int


def recent_activity(sessions: Iterable[Session], today: date) -> list[ActivityDay]:
    counts = Counter(datetime.fromisoformat(session.date).date() for session in sessions)
    days = [today - timedelta(days=offset) for offset in reversed(range(STRIP_DAYS))]
    return [ActivityDay(day, counts[day]) for day in days]


class ActivityStrip(QWidget):
    def __init__(self, days: list[ActivityDay], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.days = days
        self.setFixedHeight(int(CELL_HEIGHT + LABEL_HEIGHT))

    def cell(self, index: int) -> QRectF:
        pitch = (self.width() + CELL_GAP) / len(self.days)
        return QRectF(index * pitch, 0.0, pitch - CELL_GAP, CELL_HEIGHT)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setFont(styles.ui_font(9))
        for index, (day, sessions) in enumerate(self.days):
            cell = self.cell(index)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(styles.ACCENT if sessions else styles.BG_RAISED))
            painter.drawRoundedRect(cell, 5, 5)
            if sessions:
                painter.setPen(QColor(styles.TEXT_PRIMARY))
                painter.drawText(cell, Qt.AlignCenter, f"{sessions}")
            painter.setPen(QColor(styles.TEXT_SECONDARY))
            painter.drawText(
                QRectF(cell.left(), CELL_HEIGHT, cell.width(), LABEL_HEIGHT),
                Qt.AlignCenter, f"{day:%a}"[:2],
            )
        painter.end()
