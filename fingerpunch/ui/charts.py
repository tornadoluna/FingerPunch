from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import NamedTuple

import matplotlib.dates as mdates
import numpy as np
from matplotlib.axes import Axes
from matplotlib.backend_bases import MouseEvent
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from matplotlib.font_manager import fontManager

from fingerpunch.practice.stats import SampleDict
from fingerpunch.storage.data_manager import LengthPerformance, Session
from fingerpunch.ui import styles

SPEED_COLOR = styles.ACCENT
ACCURACY_COLOR = "#0d9488"
MAX_MARKED_SESSIONS = 40
LENGTH_LIMITS: tuple[int, ...] = (150, 400, 900)
CHART_FONTS = [*styles.FONT_FAMILIES[:-1], "Liberation Sans", "DejaVu Sans"]


class LengthGroup(NamedTuple):
    label: str
    avg_wpm: float
    avg_accuracy: float
    sessions: int


def _font() -> str:
    installed = {entry.name for entry in fontManager.ttflist}
    return next((name for name in CHART_FONTS if name in installed), "sans-serif")


def new_canvas(width: float, height: float) -> FigureCanvas:
    figure = Figure(figsize=(width, height), layout="constrained", facecolor=styles.BG_SURFACE)
    return FigureCanvas(figure)


def _style_axes(ax: Axes, title: str) -> None:
    font = _font()
    ax.set_facecolor(styles.BG_SURFACE)
    for name, spine in ax.spines.items():
        spine.set_visible(name == "bottom")
        spine.set_color(styles.BORDER_STRONG)
    ax.set_axisbelow(True)
    ax.grid(True, axis="y", color=styles.BORDER, linewidth=0.8)
    ax.tick_params(colors=styles.TEXT_SECONDARY, length=0, pad=6, labelsize=9)
    ax.set_title(
        title, loc="left", color=styles.TEXT_PRIMARY, fontsize=11, fontweight="bold",
        family=font, pad=12,
    )
    for label in (*ax.get_xticklabels(), *ax.get_yticklabels()):
        label.set_family(font)


def draw_message(canvas: FigureCanvas, message: str) -> None:
    canvas.figure.clear()
    canvas.figure.text(
        0.5, 0.5, message, ha="center", va="center", color=styles.TEXT_SECONDARY,
        fontsize=11, family=_font(),
    )
    canvas.draw_idle()


def draw_trend(canvas: FigureCanvas, sessions: Sequence[Session]) -> None:
    ordered = sorted(sessions, key=lambda session: session.date)
    dates = [datetime.fromisoformat(session.date) for session in ordered]
    marker = "o" if len(ordered) <= MAX_MARKED_SESSIONS else ""

    canvas.figure.clear()
    speed, accuracy = canvas.figure.subplots(2, 1, sharex=True)
    for ax, title, values, color in (
        (speed, "Speed (WPM)", [session.wpm for session in ordered], SPEED_COLOR),
        (accuracy, "Accuracy (%)", [session.accuracy for session in ordered], ACCURACY_COLOR),
    ):
        ax.plot(
            dates, values, color=color, linewidth=1.6, marker=marker, markersize=6,
            markeredgecolor=styles.BG_SURFACE, markeredgewidth=1.2,
        )
        ax.margins(x=0.03, y=0.15)
        _style_axes(ax, title)

    locator = mdates.AutoDateLocator(minticks=3, maxticks=7)
    accuracy.xaxis.set_major_locator(locator)
    accuracy.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
    offset = accuracy.xaxis.get_offset_text()
    offset.set_color(styles.TEXT_SECONDARY)
    offset.set_family(_font())
    if len(ordered) == 1:
        accuracy.set_xlim(dates[0] - timedelta(days=1), dates[0] + timedelta(days=1))
    canvas.draw_idle()


def session_readout(session: Session) -> str:
    moment = datetime.fromisoformat(session.date)
    return (
        f"{moment:%b} {moment.day}, {moment:%H:%M}   {session.wpm:.1f} WPM"
        f"   {session.accuracy:.1f}%"
    )


class TrendHover:
    def __init__(self, canvas: FigureCanvas, sessions: Sequence[Session]) -> None:
        self._canvas = canvas
        self._sessions = list(sessions)
        self._moments = np.array(
            mdates.date2num([datetime.fromisoformat(item.date) for item in self._sessions])
        )
        self._axes = tuple(canvas.figure.axes)
        self._lines = [
            ax.axvline(
                self._moments[0], color=styles.BORDER_STRONG, linewidth=1, visible=False, zorder=1
            )
            for ax in self._axes
        ]
        self._readout = self._axes[0].set_title(
            "", loc="right", color=styles.TEXT_SECONDARY, fontsize=10, family=_font(), pad=12
        )
        self._shown: int | None = None
        self._connections = [
            canvas.mpl_connect("motion_notify_event", self._on_move),
            canvas.mpl_connect("axes_leave_event", lambda event: self.show(None)),
        ]

    def _on_move(self, event: MouseEvent) -> None:
        if event.inaxes in self._axes and event.xdata is not None:
            self.show(int(np.abs(self._moments - event.xdata).argmin()))

    def show(self, index: int | None) -> None:
        if index == self._shown:
            return
        self._shown = index
        for line in self._lines:
            line.set_visible(index is not None)
            if index is not None:
                line.set_xdata([self._moments[index]] * 2)
        self._readout.set_text("" if index is None else session_readout(self._sessions[index]))
        self._canvas.draw_idle()

    def disconnect(self) -> None:
        for connection in self._connections:
            self._canvas.mpl_disconnect(connection)


def length_label(position: int) -> str:
    if position == 0:
        return f"Up to {LENGTH_LIMITS[0]}"
    if position == len(LENGTH_LIMITS):
        return f"Over {LENGTH_LIMITS[-1]}"
    return f"{LENGTH_LIMITS[position - 1] + 1} to {LENGTH_LIMITS[position]}"


def group_by_length(rows: Sequence[LengthPerformance]) -> list[LengthGroup]:
    groups = []
    floors = (float("-inf"), *LENGTH_LIMITS)
    ceilings = (*LENGTH_LIMITS, float("inf"))
    for position, (floor, ceiling) in enumerate(zip(floors, ceilings, strict=True)):
        members = [row for row in rows if floor < row.text_length <= ceiling]
        count = sum(row.test_count for row in members)
        if not count:
            continue
        groups.append(
            LengthGroup(
                length_label(position),
                sum(row.avg_wpm * row.test_count for row in members) / count,
                sum(row.avg_accuracy * row.test_count for row in members) / count,
                count,
            )
        )
    return groups


def draw_by_length(canvas: FigureCanvas, groups: Sequence[LengthGroup]) -> None:
    places = range(len(groups))
    canvas.figure.clear()
    speed, accuracy = canvas.figure.subplots(2, 1, sharex=True)
    for ax, title, values, color, text in (
        (speed, "Average speed (WPM)", [g.avg_wpm for g in groups], SPEED_COLOR, "{:.1f}"),
        (
            accuracy, "Average accuracy (%)", [g.avg_accuracy for g in groups], ACCURACY_COLOR,
            "{:.1f}%",
        ),
    ):
        bars = ax.bar(places, values, width=0.45, color=color)
        ax.bar_label(
            bars, labels=[text.format(value) for value in values], padding=4,
            color=styles.TEXT_PRIMARY, fontsize=10, family=_font(),
        )
        ax.set_xlim(-0.6, len(groups) - 0.4)
        ax.margins(y=0.2)
        _style_axes(ax, title)
    accuracy.set_yticks([0, 50, 100])
    accuracy.set_xticks(
        places,
        [
            f"{group.label}\n{group.sessions} session{'' if group.sessions == 1 else 's'}"
            for group in groups
        ],
        family=_font(),
    )
    accuracy.set_xlabel(
        "Characters in the text", color=styles.TEXT_SECONDARY, fontsize=10, family=_font(),
        labelpad=8,
    )
    canvas.draw_idle()


def error_samples(samples: Sequence[SampleDict]) -> list[SampleDict]:
    rises = []
    previous = 0
    for sample in samples:
        if sample["errors"] > previous:
            rises.append(sample)
        previous = sample["errors"]
    return rises


def draw_session(canvas: FigureCanvas, samples: Sequence[SampleDict]) -> None:
    canvas.figure.clear()
    ax = canvas.figure.add_subplot(111)
    times = [sample["t"] for sample in samples]
    ax.plot(
        times, [sample["raw_wpm"] for sample in samples], label="Raw",
        color=styles.TEXT_MUTED, linestyle="--", linewidth=1.2,
    )
    ax.plot(
        times, [sample["wpm"] for sample in samples], label="WPM", color=SPEED_COLOR, linewidth=1.8
    )
    errors = error_samples(samples)
    if errors:
        ax.scatter(
            [sample["t"] for sample in errors], [sample["wpm"] for sample in errors],
            label="Errors", color=styles.DANGER, edgecolors=styles.BG_SURFACE, s=40, zorder=5,
        )
    ax.set_ylim(bottom=0)
    ax.margins(x=0.02)
    _style_axes(ax, "Speed (WPM)")
    ax.set_xlabel("Seconds", color=styles.TEXT_SECONDARY, fontsize=9, family=_font())
    ax.legend(
        loc="lower right", bbox_to_anchor=(1.0, 1.0), ncols=3, frameon=False,
        labelcolor=styles.TEXT_SECONDARY, prop={"family": _font(), "size": 9},
    )
    canvas.draw_idle()
