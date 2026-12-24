"""A small dark-theme design system shared by FingerPunch's widgets.

A handful of neutral surfaces, one accent color, and a few semantic colors
(success/danger/warning) rather than a different saturated color per widget.
"""

from __future__ import annotations

from PySide6.QtGui import QFont

BG_WINDOW = "#18181b"
BG_SURFACE = "#212124"
BG_SURFACE_HOVER = "#2a2a2e"
BG_RAISED = "#29292d"
BORDER = "#333338"
BORDER_STRONG = "#52525b"
TEXT_PRIMARY = "#f4f4f5"
TEXT_SECONDARY = "#a1a1aa"
TEXT_MUTED = "#71717a"


ACCENT = "#6366f1"
ACCENT_HOVER = "#4f46e5"
ACCENT_PRESSED = "#4338ca"
ACCENT_MUTED = "#312e81"


SUCCESS = "#22c55e"
DANGER = "#ef4444"
DANGER_HOVER = "#dc2626"
DANGER_MUTED = "#4a1d20"
WARNING = "#f59e0b"

WINDOW_STYLE = f"background-color: {BG_WINDOW}; color: {TEXT_PRIMARY};"

FONT_FAMILIES = ["Segoe UI", "Inter", "SF Pro Text", "Helvetica Neue", "Arial", "sans-serif"]
FONT_STACK = ", ".join(f'"{name}"' for name in FONT_FAMILIES)


def ui_font(size: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    """A QFont using a cross-platform fallback chain instead of a hardcoded family."""
    font = QFont()
    font.setFamilies(FONT_FAMILIES)
    font.setPointSize(size)
    font.setWeight(weight)
    return font


def label_style(
    color: str = TEXT_SECONDARY,
    size: int | None = None,
    weight: int | None = None,
) -> str:
    rules = [f"color: {color};", "background: transparent;"]
    if size is not None:
        rules.append(f"font-size: {size}px;")
    if weight is not None:
        rules.append(f"font-weight: {weight};")
    return "QLabel { " + " ".join(rules) + " }"


CARD_STYLE = f"""
    QFrame#card {{
        background-color: {BG_SURFACE};
        border: 1px solid {BORDER};
        border-radius: 12px;
    }}
"""

TILE_STYLE = f"""
    QFrame#tile {{
        background-color: {BG_RAISED};
        border: none;
        border-radius: 8px;
    }}
"""

TOOLTIP_STYLE = f"""
    QToolTip {{
        background-color: {BG_RAISED};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER_STRONG};
        border-radius: 6px;
        padding: 5px 8px;
    }}
"""

SCROLLBAR_STYLE = f"""
    QScrollBar:vertical {{
        background: transparent;
        width: 10px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background-color: {BORDER_STRONG};
        border-radius: 3px;
        min-height: 32px;
    }}
    QScrollBar::handle:vertical:hover {{ background-color: {TEXT_MUTED}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0px; width: 0px; border: none; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""


def primary_button_style(min_width: int = 64) -> str:
    return f"""
        QPushButton {{
            padding: 8px 16px;
            background-color: {ACCENT};
            color: white;
            border: none;
            border-radius: 8px;
            font-weight: 600;
            min-width: {min_width}px;
            min-height: 20px;
        }}
        QPushButton:hover {{ background-color: {ACCENT_HOVER}; }}
        QPushButton:pressed {{ background-color: {ACCENT_PRESSED}; }}
        QPushButton:disabled {{ background-color: {BORDER}; color: {TEXT_MUTED}; }}
    """


def secondary_button_style(min_width: int = 64) -> str:
    return f"""
        QPushButton {{
            padding: 8px 16px;
            background-color: transparent;
            color: {TEXT_PRIMARY};
            border: 1px solid {BORDER_STRONG};
            border-radius: 8px;
            font-weight: 600;
            min-width: {min_width}px;
            min-height: 20px;
        }}
        QPushButton:hover {{ background-color: {BG_SURFACE_HOVER}; border-color: {ACCENT}; }}
        QPushButton:pressed {{ background-color: {BG_SURFACE}; }}
        QPushButton:disabled {{ color: {TEXT_MUTED}; border-color: {BORDER}; }}
    """


def danger_button_style(min_width: int = 64) -> str:
    """A muted outline for reset/destructive actions, not a solid alarm-red fill."""
    return f"""
        QPushButton {{
            padding: 8px 16px;
            background-color: transparent;
            color: {DANGER};
            border: 1px solid {DANGER};
            border-radius: 8px;
            font-weight: 600;
            min-width: {min_width}px;
            min-height: 20px;
        }}
        QPushButton:hover {{ background-color: rgba(239, 68, 68, 0.12); }}
        QPushButton:pressed {{ background-color: rgba(239, 68, 68, 0.20); }}
        QPushButton:disabled {{ color: {TEXT_MUTED}; border-color: {BORDER}; }}
    """


def text_surface_style(padding: int = 16, border_radius: int = 10) -> str:
    """Shared style for the large QTextEdit/QTextBrowser reading/typing surfaces."""
    return f"""
        QTextEdit, QTextBrowser {{
            border: 1px solid {BORDER};
            border-radius: {border_radius}px;
            padding: {padding}px;
            background-color: {BG_SURFACE};
            color: {TEXT_PRIMARY};
            selection-background-color: {ACCENT_MUTED};
        }}
        QTextEdit:focus, QTextBrowser:focus {{
            border: 1px solid {ACCENT};
        }}
        QScrollBar:vertical, QScrollBar:horizontal {{
            background: transparent;
            width: 0px;
            height: 0px;
        }}
    """


TABLE_STYLE = SCROLLBAR_STYLE + f"""
    QTableWidget {{
        color: {TEXT_PRIMARY};
        background-color: transparent;
        border: none;
        outline: none;
    }}
    QTableWidget::item {{
        padding: 0 9px;
        border-bottom: 1px solid {BORDER};
    }}
    QTableWidget::item:selected {{
        background-color: {ACCENT_MUTED};
        color: {TEXT_PRIMARY};
    }}
    QHeaderView {{ background-color: transparent; border: none; }}
    QHeaderView::section {{
        padding: 8px 12px;
        color: {TEXT_SECONDARY};
        background-color: transparent;
        border: none;
        border-bottom: 1px solid {BORDER_STRONG};
    }}
"""

TAB_STYLE = f"""
    QTabWidget::pane {{ border: none; border-top: 1px solid {BORDER}; }}
    QTabBar {{ background: transparent; }}
    QTabBar::tab {{
        background-color: transparent;
        color: {TEXT_SECONDARY};
        padding: 10px 4px;
        margin-right: 24px;
        border: none;
        border-bottom: 2px solid transparent;
        font-family: {FONT_STACK};
        font-size: 11pt;
        font-weight: 600;
    }}
    QTabBar::tab:selected {{ color: {TEXT_PRIMARY}; border-bottom: 2px solid {ACCENT}; }}
    QTabBar::tab:hover:!selected {{ color: {TEXT_PRIMARY}; }}
"""

PROGRESS_BAR_STYLE = f"""
    QProgressBar {{
        border: none;
        border-radius: 3px;
        background-color: {BORDER};
        text-align: center;
        color: transparent;
    }}
    QProgressBar::chunk {{
        background-color: {ACCENT};
        border-radius: 3px;
    }}
"""


def combo_box_style(min_width: int = 120) -> str:
    return f"""
        QComboBox {{
            padding: 7px 12px;
            border: 1px solid {BORDER_STRONG};
            border-radius: 8px;
            background-color: {BG_SURFACE};
            color: {TEXT_PRIMARY};
            min-width: {min_width}px;
        }}
        QComboBox:hover {{ background-color: {BG_SURFACE_HOVER}; }}
        QComboBox:focus {{ border: 1px solid {ACCENT}; }}
        QComboBox::drop-down {{ border: none; width: 28px; }}
        QComboBox QAbstractItemView {{
            background-color: {BG_SURFACE};
            color: {TEXT_PRIMARY};
            border: 1px solid {BORDER};
            selection-background-color: {ACCENT_MUTED};
        }}
    """
