from itertools import pairwise
from types import SimpleNamespace

import matplotlib.dates as mdates
import pytest

from fingerpunch.storage.data_manager import LengthPerformance, Session
from fingerpunch.ui import charts


def a_session(date, wpm=50.0, accuracy=95.0):
    return Session(1, date, wpm, accuracy, 30.0, 200, 210, 90.0, 100, "sample")


SESSIONS = [
    a_session("2026-12-03T18:05:00", 46.0, 97.0),
    a_session("2026-12-02T09:00:00", 43.0, 92.0),
    a_session("2026-12-01T09:00:00", 40.0, 95.0),
]


def a_length(length, wpm=40.0, accuracy=95.0, count=1):
    return LengthPerformance(length, wpm, wpm, accuracy, accuracy, count)


@pytest.fixture
def canvas(qapp):
    widget = charts.new_canvas(8, 4.6)
    widget.resize(800, 460)
    yield widget
    widget.deleteLater()


def readout(canvas):
    return canvas.figure.axes[0].get_title(loc="right")


class TestTrend:
    def test_speed_and_accuracy_get_their_own_axes(self, canvas):
        charts.draw_trend(canvas, SESSIONS)

        speed, accuracy = canvas.figure.axes
        assert list(speed.lines[0].get_ydata()) == [40.0, 43.0, 46.0]
        assert list(accuracy.lines[0].get_ydata()) == [95.0, 92.0, 97.0]
        assert speed.get_title(loc="left") == "Speed (WPM)"
        assert accuracy.get_title(loc="left") == "Accuracy (%)"

    @pytest.mark.parametrize("days", [1, 3, 28])
    def test_no_label_is_cut_off_or_overlaps(self, canvas, days):
        charts.draw_trend(
            canvas, [a_session(f"2026-11-{day:02d}T10:00:00") for day in range(1, days + 1)]
        )
        canvas.draw()
        width, height = canvas.get_width_height()
        axis = canvas.figure.axes[1]
        start, end = axis.get_xlim()
        labels = [
            label.get_window_extent()
            for label in axis.get_xticklabels()
            if label.get_text() and start <= label.get_position()[0] <= end
        ]

        assert labels
        for box in labels:
            assert box.x0 >= 0 and box.x1 <= width and box.y0 >= 0 and box.y1 <= height
        ordered = sorted(labels, key=lambda box: box.x0)
        assert all(a.x1 <= b.x0 for a, b in pairwise(ordered))

    def test_a_single_session_is_shown_within_days_not_years(self, canvas):
        charts.draw_trend(canvas, SESSIONS[:1])

        start, end = canvas.figure.axes[0].get_xlim()
        assert end - start == pytest.approx(2.0)
        assert start < mdates.datestr2num(SESSIONS[0].date) < end

    def test_sessions_from_one_day_still_name_the_day(self, canvas):
        charts.draw_trend(
            canvas, [a_session(f"2026-12-03T18:{minute}:00") for minute in (10, 35, 59)]
        )
        canvas.draw()

        assert canvas.figure.axes[1].xaxis.get_offset_text().get_text() == "2026-Dec-03"

    def test_many_sessions_drop_the_markers(self, canvas):
        charts.draw_trend(canvas, SESSIONS)
        assert canvas.figure.axes[0].lines[0].get_marker() == "o"

        charts.draw_trend(canvas, SESSIONS * charts.MAX_MARKED_SESSIONS)
        assert canvas.figure.axes[0].lines[0].get_marker() == ""


class TestHover:
    def test_the_nearest_session_is_read_out(self, canvas):
        charts.draw_trend(canvas, SESSIONS)
        hover = charts.TrendHover(canvas, SESSIONS)
        near = mdates.datestr2num("2026-12-03T10:00:00")

        hover._on_move(SimpleNamespace(inaxes=canvas.figure.axes[1], xdata=near))

        assert readout(canvas) == "Dec 3, 18:05   46.0 WPM   97.0%"
        for ax in canvas.figure.axes:
            assert ax.lines[-1].get_visible() is True
            assert ax.lines[-1].get_xdata()[0] == mdates.datestr2num("2026-12-03T18:05:00")

    def test_leaving_the_chart_clears_it(self, canvas):
        charts.draw_trend(canvas, SESSIONS)
        hover = charts.TrendHover(canvas, SESSIONS)
        hover.show(1)

        canvas.callbacks.process("axes_leave_event", None)

        assert readout(canvas) == ""
        assert canvas.figure.axes[0].lines[-1].get_visible() is False

    def test_the_space_around_the_chart_is_ignored(self, canvas):
        charts.draw_trend(canvas, SESSIONS)
        hover = charts.TrendHover(canvas, SESSIONS)

        hover._on_move(SimpleNamespace(inaxes=None, xdata=None))

        assert readout(canvas) == ""

    def test_once_disconnected_it_stops_listening(self, canvas):
        charts.draw_trend(canvas, SESSIONS)
        hover = charts.TrendHover(canvas, SESSIONS)
        hover.show(1)
        before = readout(canvas)

        hover.disconnect()
        canvas.callbacks.process("axes_leave_event", None)

        assert readout(canvas) == before != ""


class TestByLength:
    def test_lengths_are_gathered_into_ranges(self):
        groups = charts.group_by_length(
            [a_length(length) for length in (60, 150, 151, 400, 401, 900, 901, 3000)]
        )

        assert [(group.label, group.sessions) for group in groups] == [
            ("Up to 150", 2), ("151 to 400", 2), ("401 to 900", 2), ("Over 900", 2),
        ]

    def test_averages_count_every_session_equally(self):
        (group,) = charts.group_by_length(
            [a_length(200, 40.0, 90.0, 3), a_length(210, 60.0, 98.0, 1)]
        )

        assert group.avg_wpm == pytest.approx(45.0)
        assert group.avg_accuracy == pytest.approx(92.0)
        assert group.sessions == 4

    def test_ranges_nobody_typed_are_left_out(self):
        assert [group.label for group in charts.group_by_length([a_length(2000)])] == ["Over 900"]

    def test_each_bar_is_labelled_with_its_value(self, canvas):
        groups = charts.group_by_length([a_length(100, 41.26, 93.0), a_length(200, 44.0, 95.0, 2)])

        charts.draw_by_length(canvas, groups)

        speed, accuracy = canvas.figure.axes
        assert [text.get_text() for text in speed.texts] == ["41.3", "44.0"]
        assert [text.get_text() for text in accuracy.texts] == ["93.0%", "95.0%"]
        assert [label.get_text() for label in accuracy.get_xticklabels()] == [
            "Up to 150\n1 session", "151 to 400\n2 sessions",
        ]
