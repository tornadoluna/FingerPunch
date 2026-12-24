from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QDialog, QHBoxLayout, QVBoxLayout, QWidget

from fingerpunch.ui import styles
from fingerpunch.ui.palette import PALETTES, Palette
from fingerpunch.ui.widgets import ComboBox, make_button, make_label

DIALOG_WIDTH = 420


class SettingsDialog(QDialog):
    palette_chosen = Signal(object)

    def __init__(self, palette: Palette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setModal(True)
        self.setStyleSheet(styles.WINDOW_STYLE)
        self.setMinimumWidth(DIALOG_WIDTH)

        self.palette_combo = ComboBox(min_width=140)
        for option in PALETTES:
            self.palette_combo.addItem(option.name, option.key)
        self.palette_combo.setCurrentIndex(self.palette_combo.findData(palette.key))
        self.palette_description = make_label(palette.description, 10)
        self.palette_description.setWordWrap(True)
        self.palette_combo.currentIndexChanged.connect(self._choose_palette)

        row = QHBoxLayout()
        row.addWidget(make_label("Finger colors", 11, styles.TEXT_PRIMARY, QFont.Weight.DemiBold))
        row.addStretch()
        row.addWidget(self.palette_combo)

        close = make_button("Close", styles.secondary_button_style())
        close.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(close)

        layout = QVBoxLayout()
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(8)
        title = make_label("Settings", 18, styles.TEXT_PRIMARY, QFont.Weight.Bold)
        title.setAlignment(Qt.AlignLeft)
        layout.addWidget(title)
        layout.addSpacing(8)
        layout.addLayout(row)
        layout.addWidget(self.palette_description)
        layout.addSpacing(12)
        layout.addLayout(buttons)
        self.setLayout(layout)

    def _choose_palette(self, position: int) -> None:
        chosen = PALETTES[position]
        self.palette_description.setText(chosen.description)
        self.palette_chosen.emit(chosen)
