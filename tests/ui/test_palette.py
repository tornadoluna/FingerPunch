import itertools
import math
from unittest.mock import MagicMock

import pytest
from PySide6.QtGui import QColor

from fingerpunch.fingers.finger_map import Digit, Finger, Hand
from fingerpunch.storage.data_manager import DataManager, StorageError
from fingerpunch.ui import styles
from fingerpunch.ui.finger_guide import finger_color
from fingerpunch.ui.palette import (
    COLORBLIND,
    PALETTE_SETTING,
    PALETTES,
    STANDARD,
    palette_named,
    remember_palette,
    saved_palette,
)

SURFACES = (styles.BG_SURFACE, styles.BG_WINDOW)
TYPING_DIGITS = (Digit.PINKY, Digit.RING, Digit.MIDDLE, Digit.INDEX)
CVD = {
    "protan": ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
    "deutan": ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881)),
    "tritan": ((1.255528, -0.076749, -0.178779), (-0.078411, 0.930809, 0.147602), (0.004733, 0.691367, 0.303900)),
}
MIN_NORMAL_DIFFERENCE = 15
MIN_CVD_DIFFERENCE = 8


def linear(colour):
    channels = QColor(colour).getRgbF()[:3]
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]


def contrast(first, second):
    lums = sorted(
        (0.2126 * r + 0.7152 * g + 0.0722 * b for r, g, b in (linear(first), linear(second))),
        reverse=True,
    )
    return (lums[0] + 0.05) / (lums[1] + 0.05)


def oklab(rgb):
    r, g, b = rgb
    cone = (
        0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b,
        0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b,
        0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b,
    )
    l, m, s = (math.copysign(abs(v) ** (1 / 3), v) for v in cone)
    return (
        0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
        1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
        0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s,
    )


def seen_as(colour, vision):
    rgb = linear(colour)
    if vision == "normal":
        return rgb
    return [min(1, max(0, sum(a * b for a, b in zip(row, rgb, strict=True)))) for row in CVD[vision]]


def difference(first, second, vision):
    return 100 * math.dist(oklab(seen_as(first, vision)), oklab(seen_as(second, vision)))


def signal_colours(palette):
    named = {digit.value: palette.fingers[digit] for digit in TYPING_DIGITS}
    return named | {"correct": palette.correct, "incorrect": palette.incorrect}


@pytest.mark.parametrize("palette", PALETTES, ids=lambda palette: palette.key)
class TestEveryPalette:
    def test_every_digit_has_its_own_colour(self, palette):
        assert set(palette.fingers) == set(Digit)
        assert len(set(palette.fingers.values())) == len(Digit)

    def test_colours_are_readable_as_text(self, palette):
        floor = 7.0 if palette is COLORBLIND else 4.5
        for name, colour in signal_colours(palette).items():
            for surface in SURFACES:
                assert contrast(colour, surface) >= floor, f"{name} on {surface}"

    def test_the_thumb_is_readable_too(self, palette):
        assert contrast(palette.fingers[Digit.THUMB], styles.BG_SURFACE) >= 4.5

    def test_a_wrong_letter_is_readable_on_its_background(self, palette):
        assert contrast(palette.incorrect, palette.incorrect_background) >= 4.5

    @pytest.mark.parametrize("vision", ["normal", *CVD])
    def test_colours_stay_apart(self, palette, vision):
        floor = MIN_NORMAL_DIFFERENCE if vision == "normal" else MIN_CVD_DIFFERENCE
        for (first, a), (second, b) in itertools.combinations(signal_colours(palette).items(), 2):
            assert difference(a, b, vision) >= floor, f"{first}/{second} for {vision}"

    def test_key_labels_are_readable(self, palette):
        for digit in Digit:
            finger = Finger(Hand.LEFT, digit)
            active = finger_color(finger, True, palette).name()
            dim = finger_color(finger, False, palette).name()
            assert contrast(styles.BG_WINDOW, active) >= 4.5, f"active {digit.value}"
            assert contrast(styles.TEXT_PRIMARY, dim) >= 4.5, f"dim {digit.value}"


def test_only_the_colourblind_palette_draws_markers():
    assert COLORBLIND.markers is True
    assert STANDARD.markers is False


def test_the_old_palette_would_fail_the_check():
    old_ring, old_middle = "#9333ea", "#2563eb"
    assert difference(old_ring, old_middle, "deutan") < MIN_CVD_DIFFERENCE


class TestChoosing:
    def test_a_palette_is_found_by_key(self):
        assert palette_named("colorblind") is COLORBLIND

    @pytest.mark.parametrize("key", ["missing", None, 3, ["colorblind"]])
    def test_anything_else_falls_back_to_standard(self, key):
        assert palette_named(key) is STANDARD

    def test_the_choice_round_trips(self, tmp_path):
        settings = DataManager(str(tmp_path / "s.db"))

        remember_palette(settings, COLORBLIND)

        assert settings.get_setting(PALETTE_SETTING) == "colorblind"
        assert saved_palette(settings) is COLORBLIND

    def test_nothing_saved_means_standard(self, tmp_path):
        assert saved_palette(DataManager(str(tmp_path / "s.db"))) is STANDARD

    def test_an_unreadable_setting_means_standard(self):
        settings = MagicMock()
        settings.get_setting.side_effect = StorageError("locked")

        assert saved_palette(settings) is STANDARD

    def test_a_failed_save_is_not_raised(self):
        settings = MagicMock()
        settings.save_setting.side_effect = StorageError("locked")

        remember_palette(settings, COLORBLIND)

        settings.save_setting.assert_called_once()
