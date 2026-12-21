from datetime import date
from itertools import pairwise

import pytest
from PySide6.QtGui import QColor

from fingerpunch.storage.data_manager import Session
from fingerpunch.ui import styles
from fingerpunch.ui.activity_strip import (
    STRIP_DAYS,
    ActivityDay,
    ActivityStrip,
    recent_activity,
)

TODAY = date(2026, 12, 20)


def a_session(moment):
    return Session(1, moment, 50.0, 95.0, 30.0, 200, 210, 90.0, 100, "sample")


class TestRecentActivity:
    def test_the_window_ends_today(self):
        days = recent_activity([], TODAY)

        assert len(days) == STRIP_DAYS
        assert days[0] == ActivityDay(date(2026, 12, 7), 0)
        assert days[-1] == ActivityDay(TODAY, 0)

    def test_sessions_are_counted_on_their_own_day(self):
        days = dict(
            recent_activity(
                [
                    a_session("2026-12-20T00:01:00"),
                    a_session("2026-12-19T23:59:00"),
                    a_session("2026-12-19T08:00:00"),
                    a_session("2026-12-06T08:00:00"),
                ],
                TODAY,
            )
        )

        assert days[TODAY] == 1
        assert days[date(2026, 12, 19)] == 2
        assert sum(days.values()) == 3


class TestStrip:
    @pytest.fixture
    def strip(self, qapp):
        widget = ActivityStrip(recent_activity([a_session("2026-12-20T10:00:00")], TODAY))
        widget.resize(700, widget.height())
        yield widget
        widget.deleteLater()

    def test_the_cells_fill_the_width_without_touching(self, strip):
        cells = [strip.cell(index) for index in range(len(strip.days))]

        assert cells[0].left() == 0
        assert cells[-1].right() == pytest.approx(strip.width())
        assert all(a.right() < b.left() for a, b in pairwise(cells))

    def test_only_practiced_days_are_filled(self, strip):
        image = strip.grab().toImage()

        def color(index):
            corner = strip.cell(index).topLeft()
            return image.pixelColor(int(corner.x()) + 8, 5)

        assert color(STRIP_DAYS - 1) == QColor(styles.ACCENT)
        assert color(0) == QColor(styles.BG_RAISED)
