import pytest

from fingerpunch.ui.palette import COLORBLIND, PALETTES, STANDARD
from fingerpunch.ui.settings_dialog import SettingsDialog


@pytest.fixture
def dialog(qapp):
    def build(palette=STANDARD):
        widget = SettingsDialog(palette)
        built.append(widget)
        return widget

    built = []
    yield build
    for widget in built:
        widget.deleteLater()


def test_every_palette_is_offered(dialog):
    combo = dialog().palette_combo

    assert [combo.itemData(i) for i in range(combo.count())] == [p.key for p in PALETTES]


def test_it_opens_on_the_current_palette(dialog):
    widget = dialog(COLORBLIND)

    assert widget.palette_combo.currentData() == "colorblind"
    assert widget.palette_description.text() == COLORBLIND.description


def test_choosing_a_palette_announces_it_and_explains_it(dialog):
    widget = dialog()
    chosen = []
    widget.palette_chosen.connect(chosen.append)

    widget.palette_combo.setCurrentIndex(widget.palette_combo.findData("colorblind"))

    assert chosen == [COLORBLIND]
    assert widget.palette_description.text() == COLORBLIND.description
