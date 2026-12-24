import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QHelpEvent
from PySide6.QtWidgets import QDialog, QLabel, QPushButton, QToolTip

from fingerpunch.ui import styles
from fingerpunch.ui.widgets import (
    Card,
    ComboBox,
    EdgeToolTips,
    StatTile,
    ToggleSwitch,
    confirm,
    show_message,
    visible_tooltip,
)


@pytest.fixture
def parent(qapp):
    from PySide6.QtWidgets import QWidget

    widget = QWidget()
    yield widget
    widget.deleteLater()


def capture_dialog(result):
    shown = []

    def fake_exec(self):
        shown.append(self)
        return result

    return shown, fake_exec


class TestShowMessage:
    def test_it_shows_the_title_and_message(self, parent):
        shown, fake_exec = capture_dialog(QDialog.Rejected)

        with pytest.MonkeyPatch.context() as m:
            m.setattr(QDialog, "exec", fake_exec)
            show_message(parent, "A title", "A message")

        assert shown[0].windowTitle() == "A title"
        assert [label.text() for label in shown[0].findChildren(QLabel)] == ["A title", "A message"]

    def test_it_offers_only_a_close_button(self, parent):
        shown, fake_exec = capture_dialog(QDialog.Rejected)

        with pytest.MonkeyPatch.context() as m:
            m.setattr(QDialog, "exec", fake_exec)
            show_message(parent, "A title", "A message")

        assert [b.text() for b in shown[0].findChildren(QPushButton)] == ["Close"]


class TestConfirm:
    def test_accepting_returns_true(self, parent):
        _, fake_exec = capture_dialog(QDialog.Accepted)

        with pytest.MonkeyPatch.context() as m:
            m.setattr(QDialog, "exec", fake_exec)
            assert confirm(parent, "Delete session", "Are you sure?") is True

    def test_rejecting_returns_false(self, parent):
        _, fake_exec = capture_dialog(QDialog.Rejected)

        with pytest.MonkeyPatch.context() as m:
            m.setattr(QDialog, "exec", fake_exec)
            assert confirm(parent, "Delete session", "Are you sure?") is False

    def test_closing_the_dialog_any_other_way_returns_false(self, parent):
        _, fake_exec = capture_dialog(0)

        with pytest.MonkeyPatch.context() as m:
            m.setattr(QDialog, "exec", fake_exec)
            assert confirm(parent, "Delete session", "Are you sure?") is False

    def test_it_offers_cancel_and_a_named_confirm_button(self, parent):
        shown, fake_exec = capture_dialog(QDialog.Rejected)

        with pytest.MonkeyPatch.context() as m:
            m.setattr(QDialog, "exec", fake_exec)
            confirm(parent, "Delete session", "Are you sure?", confirm_label="Delete")

        assert [b.text() for b in shown[0].findChildren(QPushButton)] == ["Cancel", "Delete"]

    def test_cancel_is_the_default_button(self, parent):
        shown, fake_exec = capture_dialog(QDialog.Rejected)

        with pytest.MonkeyPatch.context() as m:
            m.setattr(QDialog, "exec", fake_exec)
            confirm(parent, "Delete session", "Are you sure?")

        cancel = next(b for b in shown[0].findChildren(QPushButton) if b.text() == "Cancel")
        assert cancel.isDefault() is True


class TestLongMessages:
    def test_the_dialog_grows_to_fit_the_text(self, parent):
        shown, fake_exec = capture_dialog(QDialog.Rejected)

        with pytest.MonkeyPatch.context() as m:
            m.setattr(QDialog, "exec", fake_exec)
            show_message(parent, "A title", "Short.")
            show_message(parent, "A title", "A much longer explanation. " * 20)

        short, long = (dialog.layout().totalHeightForWidth(dialog.width()) for dialog in shown)
        assert long > short
        assert shown[1].maximumHeight() > long


class TestCard:
    def test_the_heading_is_shown(self, parent):
        card = Card("A heading", parent)

        assert card.heading.text() == "A heading"
        assert card.heading.isVisibleTo(card) is True

    def test_a_card_without_a_title_has_no_heading(self, parent):
        card = Card(parent=parent)

        assert card.heading.isVisibleTo(card) is False


class TestStatTile:
    def test_the_note_only_takes_space_when_there_is_one(self, qapp):
        plain, noted = StatTile("Speed", "42"), StatTile("Speed", "42", "Dec 1")

        assert plain.note.isVisibleTo(plain) is False
        assert noted.note.isVisibleTo(noted) is True
        assert noted.sizeHint().height() > plain.sizeHint().height()


class TestComboBox:
    def test_it_draws_an_arrow_so_it_reads_as_a_dropdown(self, qapp):
        combo = ComboBox()
        combo.resize(160, 36)
        image = combo.grab().toImage()
        background = QColor(styles.BG_SURFACE)

        arrow = [
            image.pixelColor(x, y)
            for x in range(combo.width() - 22, combo.width() - 10)
            for y in range(12, 24)
        ]

        assert any(abs(color.lightness() - background.lightness()) > 60 for color in arrow)


class TestToggleSwitch:
    @pytest.fixture
    def switch(self, qapp):
        widget = ToggleSwitch("Double space")
        widget.resize(widget.sizeHint())
        yield widget
        widget.deleteLater()

    def pixel(self, widget, point):
        return widget.grab().toImage().pixelColor(point.toPoint())

    def test_it_starts_off(self, switch):
        assert switch.isCheckable()
        assert switch.isChecked() is False

    def test_a_click_flips_it_and_says_so(self, switch):
        flips = []
        switch.toggled.connect(flips.append)

        switch.click()
        switch.click()

        assert flips == [True, False]

    def test_the_knob_slides_right_when_on(self, switch):
        off = switch.knob_rect()

        switch.setChecked(True)

        assert switch.knob_rect().left() > off.left()
        assert switch.track_rect().contains(switch.knob_rect())

    def test_the_track_lights_up_when_on(self, switch):
        spot = switch.track_rect().topLeft() + QPointF(4, switch.TRACK_HEIGHT / 2)
        switch.setChecked(True)
        lit = self.pixel(switch, switch.track_rect().topRight() + QPointF(-switch.TRACK_HEIGHT - 2, switch.TRACK_HEIGHT / 2))

        assert lit.name() == QColor(styles.ACCENT).name()
        switch.setChecked(False)
        assert self.pixel(switch, spot).name() != QColor(styles.ACCENT).name()

    def test_the_label_makes_it_wider(self, qapp):
        bare = ToggleSwitch()

        assert ToggleSwitch("Double space").sizeHint().width() > bare.sizeHint().width()
        assert bare.sizeHint().width() == ToggleSwitch.TRACK_WIDTH + 2

    def test_clicking_does_not_steal_focus_from_typing(self, switch):
        assert switch.focusPolicy() == Qt.TabFocus


class TestEdgeToolTips:
    @pytest.fixture
    def button(self, qapp):
        button = QPushButton("Hover me")
        button.setGeometry(200, 150, 120, 30)
        button.show()
        qapp.processEvents()
        yield button
        QToolTip.hideText()
        button.deleteLater()

    def hover(self, widget, x):
        spot = QPoint(x, widget.height() // 2)
        return EdgeToolTips().eventFilter(widget, QHelpEvent(QEvent.Type.ToolTip, spot, widget.mapToGlobal(spot)))

    def test_the_tip_opens_under_the_left_edge_wherever_you_hover(self, button):
        button.setToolTip("Explains the button")
        corner = button.mapToGlobal(QPoint(0, button.height() + EdgeToolTips.GAP))

        for x in (5, 60, 115):
            assert self.hover(button, x)
            tip = visible_tooltip()
            assert tip.text() == "Explains the button"
            assert tip.pos() == corner

    def test_the_tip_stays_on_screen_near_the_right_edge(self, button):
        screen = button.screen().availableGeometry()
        button.move(screen.right() - button.width(), 150)
        button.setToolTip("A tip long enough to run past the right edge of the screen")

        self.hover(button, 10)

        tip = visible_tooltip()
        assert tip.frameGeometry().right() <= screen.right()
        assert tip.x() < button.mapToGlobal(QPoint(0, 0)).x()

    def test_the_tip_opens_above_when_there_is_no_room_below(self, button):
        screen = button.screen().availableGeometry()
        button.move(200, screen.bottom() - button.height())
        button.setToolTip("Explains the button")

        self.hover(button, 10)

        tip = visible_tooltip()
        assert tip.frameGeometry().bottom() < button.mapToGlobal(QPoint(0, 0)).y()
        assert tip.x() == button.mapToGlobal(QPoint(0, 0)).x()

    def test_widgets_without_a_tip_are_left_alone(self, button):
        assert not self.hover(button, 10)
        assert visible_tooltip() is None

    def test_other_events_pass_through(self, button):
        button.setToolTip("Explains the button")

        assert not EdgeToolTips().eventFilter(button, QEvent(QEvent.Type.Enter))
