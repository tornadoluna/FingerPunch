from __future__ import annotations

import time

from PySide6.QtCore import (
    QEvent,
    QMimeData,
    QObject,
    QPoint,
    QPointF,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QPainter,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from fingerpunch.ui import styles


class TypingInput(QTextEdit):
    key_pressed = Signal(str, float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(False)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        text = event.text()
        if text and text.isprintable() and not event.isAutoRepeat():
            self.key_pressed.emit(text, time.monotonic())
        super().keyPressEvent(event)

    def canInsertFromMimeData(self, source: QMimeData) -> bool:
        return False

    def insertFromMimeData(self, source: QMimeData) -> None:
        return


def make_label(
    text: str,
    size: int,
    color: str = styles.TEXT_SECONDARY,
    weight: QFont.Weight = QFont.Weight.Normal,
) -> QLabel:
    label = QLabel(text)
    label.setFont(styles.ui_font(size, weight))
    label.setStyleSheet(styles.label_style(color))
    return label


def make_button(text: str, style: str) -> QPushButton:
    button = QPushButton(text)
    button.setFont(styles.ui_font(11, QFont.Weight.DemiBold))
    button.setStyleSheet(style)
    return button


class Card(QFrame):
    def __init__(self, title: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.setStyleSheet(styles.CARD_STYLE)
        self.heading = make_label(title, 12, styles.TEXT_PRIMARY, QFont.Weight.DemiBold)
        self.heading.setVisible(bool(title))

        self.header = QHBoxLayout()
        self.header.setSpacing(8)
        self.header.addWidget(self.heading)
        self.header.addStretch()

        self.body = QVBoxLayout()
        self.body.setSpacing(10)

        layout = QVBoxLayout()
        layout.setContentsMargins(16, 12, 16, 16)
        layout.setSpacing(10)
        layout.addLayout(self.header)
        layout.addLayout(self.body, 1)
        self.setLayout(layout)


class StatTile(QFrame):
    def __init__(
        self, label: str, value: str, note: str = "", color: str = styles.TEXT_PRIMARY
    ) -> None:
        super().__init__()
        self.setObjectName("tile")
        self.setStyleSheet(styles.TILE_STYLE)
        self.label = make_label(label, 10)
        self.value = make_label(value, 17, color, QFont.Weight.Bold)
        self.note = make_label(note, 9, styles.TEXT_MUTED)
        self.note.setVisible(bool(note))

        layout = QVBoxLayout()
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(2)
        layout.addWidget(self.label)
        layout.addWidget(self.value)
        layout.addWidget(self.note)
        self.setLayout(layout)


def tile_row(tiles: list[StatTile]) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(10)
    for tile in tiles:
        row.addWidget(tile, 1)
    return row


class ComboBox(QComboBox):
    def __init__(self, min_width: int = 120) -> None:
        super().__init__()
        self.setFont(styles.ui_font(11))
        self.setStyleSheet(styles.combo_box_style(min_width))

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(styles.TEXT_SECONDARY), 1.6, Qt.SolidLine, Qt.RoundCap))
        x, y = self.width() - 16.0, self.height() / 2 + 2
        painter.drawPolyline([QPointF(x - 4, y - 4), QPointF(x, y), QPointF(x + 4, y - 4)])
        painter.end()


class ToggleSwitch(QAbstractButton):
    TRACK_WIDTH = 34
    TRACK_HEIGHT = 18
    KNOB_MARGIN = 3
    LABEL_GAP = 8

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setText(text)
        self.setCheckable(True)
        self.setFont(styles.ui_font(11))
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)

    def sizeHint(self) -> QSize:
        label = QFontMetrics(self.font()).horizontalAdvance(self.text())
        width = self.TRACK_WIDTH + (self.LABEL_GAP + label if self.text() else 0)
        return QSize(width + 2, max(self.TRACK_HEIGHT + 4, QFontMetrics(self.font()).height()))

    def track_rect(self) -> QRectF:
        top = (self.height() - self.TRACK_HEIGHT) / 2
        return QRectF(1, top, self.TRACK_WIDTH, self.TRACK_HEIGHT)

    def knob_rect(self) -> QRectF:
        track = self.track_rect()
        size = self.TRACK_HEIGHT - 2 * self.KNOB_MARGIN
        left = track.right() - self.KNOB_MARGIN - size if self.isChecked() else track.left() + self.KNOB_MARGIN
        return QRectF(left, track.top() + self.KNOB_MARGIN, size, size)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        track = self.track_rect()
        outline = QPen(QColor(styles.ACCENT), 2) if self.hasFocus() else Qt.NoPen
        painter.setPen(outline)
        painter.setBrush(QColor(styles.ACCENT if self.isChecked() else styles.BORDER_STRONG))
        painter.drawRoundedRect(track, track.height() / 2, track.height() / 2)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(styles.TEXT_PRIMARY))
        painter.drawEllipse(self.knob_rect())
        if self.text():
            painter.setPen(QColor(styles.TEXT_PRIMARY if self.isChecked() else styles.TEXT_SECONDARY))
            painter.drawText(
                QRectF(track.right() + self.LABEL_GAP, 0, self.width(), self.height()),
                Qt.AlignVCenter | Qt.AlignLeft,
                self.text(),
            )
        painter.end()


class EdgeToolTips(QObject):
    GAP = 4

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() != QEvent.Type.ToolTip or not isinstance(watched, QWidget) or not watched.toolTip():
            return False
        corner = watched.mapToGlobal(QPoint(0, watched.height() + self.GAP))
        QToolTip.showText(corner, watched.toolTip(), watched, watched.rect())
        tip = visible_tooltip()
        if tip is not None:
            screen = watched.screen().availableGeometry()
            size = tip.frameGeometry().size()
            x = min(corner.x(), screen.right() + 1 - size.width())
            y = corner.y()
            if y + size.height() > screen.bottom() + 1:
                y = watched.mapToGlobal(QPoint(0, 0)).y() - self.GAP - size.height()
            tip.move(x, y)
        return True


def visible_tooltip() -> QLabel | None:
    for widget in QApplication.topLevelWidgets():
        if widget.metaObject().className() == "QTipLabel" and widget.isVisible():
            return widget
    return None


def _message_dialog(parent: QWidget | None, title: str, message: str) -> tuple[QDialog, QVBoxLayout]:
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setStyleSheet(styles.WINDOW_STYLE)
    dialog.setFixedWidth(420)

    layout = QVBoxLayout()
    layout.setSpacing(10)
    layout.setContentsMargins(24, 22, 24, 20)
    layout.addWidget(make_label(title, 14, styles.TEXT_PRIMARY, QFont.Weight.Bold))

    body = make_label(message, 11)
    body.setWordWrap(True)
    layout.addWidget(body)
    layout.addSpacing(8)
    dialog.setLayout(layout)
    return dialog, layout


def _button_row(buttons: list[QPushButton]) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(10)
    row.addStretch()
    for button in buttons:
        row.addWidget(button)
    return row


def show_message(parent: QWidget | None, title: str, message: str) -> None:
    """A simple modal message box, styled to match the app."""
    dialog, layout = _message_dialog(parent, title, message)
    close_button = make_button("Close", styles.secondary_button_style())
    close_button.clicked.connect(dialog.reject)
    layout.addLayout(_button_row([close_button]))
    dialog.exec()


def confirm(parent: QWidget, title: str, message: str, confirm_label: str = "Delete") -> bool:
    dialog, layout = _message_dialog(parent, title, message)
    cancel_button = make_button("Cancel", styles.secondary_button_style())
    cancel_button.setDefault(True)
    cancel_button.clicked.connect(dialog.reject)
    confirm_button = make_button(confirm_label, styles.danger_button_style())
    confirm_button.clicked.connect(dialog.accept)
    layout.addLayout(_button_row([cancel_button, confirm_button]))
    return dialog.exec() == QDialog.Accepted
