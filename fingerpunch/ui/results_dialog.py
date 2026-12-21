from __future__ import annotations

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QDialog, QHBoxLayout, QVBoxLayout, QWidget

from fingerpunch.fingers.attribution import FingerReport, finger_advice
from fingerpunch.practice.stats import StatsDict
from fingerpunch.ui import charts, styles
from fingerpunch.ui.widgets import Card, StatTile, make_button, make_label, tile_row

NEW_TEXT_RESULT = 2
MIN_SAMPLES_FOR_CHART = 2
MAX_SLIPS = 4
DIALOG_WIDTH = 580


class ResultsDialog(QDialog):
    def __init__(
        self,
        stats: StatsDict,
        parent: QWidget | None = None,
        finger_report: FingerReport | None = None,
    ) -> None:
        super().__init__(parent)
        self.stats = stats
        self.finger_report = finger_report
        self.setWindowTitle("Session Complete")
        self.setModal(True)
        self.setStyleSheet(styles.WINDOW_STYLE)
        self._init_ui()
        self.resize(DIALOG_WIDTH, self.sizeHint().height())

    def _has_chart(self) -> bool:
        return len(self.stats.get("samples", [])) >= MIN_SAMPLES_FOR_CHART

    def _has_fingers(self) -> bool:
        return self.finger_report is not None and self.finger_report.attributed > 0

    def _init_ui(self) -> None:
        layout = QVBoxLayout()
        layout.setSpacing(12)
        layout.setContentsMargins(24, 24, 24, 24)

        title = make_label("Session Complete", 20, styles.TEXT_PRIMARY, QFont.Weight.Bold)
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        message = make_label(self._performance_message(), 12)
        message.setAlignment(Qt.AlignCenter)
        message.setWordWrap(True)
        layout.addWidget(message)
        layout.addSpacing(4)

        layout.addLayout(self._tiles(self._headline_stats()))
        layout.addLayout(self._tiles(self._detail_stats()))
        if self._has_chart():
            card = Card()
            card.body.addWidget(self._build_chart())
            layout.addWidget(card, 1)
        if self._has_fingers():
            layout.addWidget(self._build_finger_card())

        layout.addSpacing(4)
        layout.addLayout(self._build_buttons())
        self.setLayout(layout)

    @staticmethod
    def _tiles(stats: list[tuple[str, str]]) -> QHBoxLayout:
        return tile_row([StatTile(label, value) for label, value in stats])

    def _headline_stats(self) -> list[tuple[str, str]]:
        return [
            ("Speed", f"{self.stats['wpm']:.1f} WPM"),
            ("Accuracy", f"{self.stats['accuracy']:.1f}%"),
            ("Time", f"{self.stats['time']:.1f}s"),
        ]

    def _detail_stats(self) -> list[tuple[str, str]]:
        return [
            ("Characters", f"{self.stats['total_chars']}"),
            ("Keystrokes", f"{self.stats['keystrokes']}"),
            ("Efficiency", f"{self.stats['efficiency']:.1f}%"),
        ]

    def _build_finger_card(self) -> Card:
        card = Card("Fingers")
        card.body.addLayout(self._tiles(self._finger_stats()))
        practice = self._practice_message()
        if practice:
            advice = make_label(practice, 11, styles.WARNING)
            advice.setWordWrap(True)
            card.body.addWidget(advice)
        return card

    def _build_buttons(self) -> QHBoxLayout:
        retry = make_button("Try Again", styles.primary_button_style())
        retry.clicked.connect(self.accept)
        new_text = make_button("New Text", styles.secondary_button_style())
        new_text.clicked.connect(self.new_text)
        close = make_button("Close", styles.secondary_button_style())
        close.clicked.connect(self.reject)

        row = QHBoxLayout()
        row.setSpacing(10)
        row.addStretch()
        for button in (retry, new_text, close):
            row.addWidget(button)
        row.addStretch()
        return row

    def _build_chart(self) -> FigureCanvas:
        canvas = charts.new_canvas(5.2, 2.2)
        canvas.setMinimumHeight(200)
        charts.draw_session(canvas, self.stats["samples"])
        return canvas

    def _finger_stats(self) -> list[tuple[str, str]]:
        if not self._has_fingers():
            return []

        report = self.finger_report
        rows = [
            (
                "Correct Finger",
                f"{report.accuracy:.1f}% ({report.correct}/{report.attributed})",
            )
        ]
        if report.unattributed:
            rows.append(("Presses Not Seen", f"{report.unattributed}"))
        return rows

    def _practice_message(self) -> str:
        if not self._has_fingers():
            return ""

        lines = []
        weakest = self.finger_report.weakest()
        if weakest:
            listed = ", ".join(f"{count.finger} ({count.accuracy:.0f}%)" for count in weakest)
            lines.append(f"Fingers to work on: {listed}")
        return "\n".join(lines + self._slip_lines())

    def _slip_lines(self) -> list[str]:
        return [
            finger_advice(slip.character, slip.expected, slip.used)
            + (f" ({slip.count} times)" if slip.count > 1 else "")
            for slip in self.finger_report.slips[:MAX_SLIPS]
        ]

    def _performance_message(self) -> str:
        wpm = self.stats["wpm"]
        accuracy = self.stats["accuracy"]

        if accuracy >= 98 and wpm >= 60:
            return "Excellent! You're a typing master."
        elif accuracy >= 95 and wpm >= 40:
            return "Great job! Keep practicing to improve your speed."
        elif accuracy >= 90:
            return "Good work! Focus on accuracy and speed will follow."
        elif accuracy >= 80:
            return "Keep practicing! Accuracy is the foundation of good typing."
        else:
            return "Don't give up! Every expert was once a beginner."

    def new_text(self) -> None:
        self.done(NEW_TEXT_RESULT)
