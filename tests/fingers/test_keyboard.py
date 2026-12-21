import random

import pytest

from fingerpunch.fingers.finger_map import expected_fingers
from fingerpunch.fingers.keyboard import (
    KEY_POSITIONS,
    MIN_SAMPLES,
    KeySample,
    fit_keyboard,
    key_position,
)
from fingerpunch.ui.calibration_dialog import CALIBRATION_KEYS
from tests.hands import KEYBOARD, image_point


def sample(key, shift=(0.0, 0.0), at=None):
    position = KEY_POSITIONS[at or key]
    point = image_point(
        position._replace(column=position.column + shift[0], row=position.row + shift[1])
    )
    return KeySample(key, point.x, point.y)


def samples(keys=CALIBRATION_KEYS, spread=0.0, seed=0):
    rng = random.Random(seed)
    return [
        sample(key, (rng.uniform(-spread, spread), rng.uniform(-spread, spread))) for key in keys
    ]


def worst_error(keyboard):
    return max(
        keyboard.distance(position, *image_point(position)[:2])
        for position in KEY_POSITIONS.values()
    )


class TestKeyPositions:
    def test_neighbours_in_a_row_are_one_key_apart(self):
        assert key_position("g").column - key_position("f").column == 1

    def test_lower_rows_sit_further_right(self):
        assert key_position("q").column < key_position("a").column < key_position("z").column

    def test_capitals_share_the_key_of_their_letter(self):
        assert key_position("F") == key_position("f")

    @pytest.mark.parametrize("character", [" ", "\t", "é", "1"])
    def test_keys_that_are_not_mapped_have_no_position(self, character):
        assert key_position(character) is None

    def test_every_mapped_key_belongs_to_exactly_one_finger(self):
        assert all(len(expected_fingers(key)) == 1 for key in KEY_POSITIONS)


class TestFitting:
    def test_exact_samples_recover_every_key(self):
        assert worst_error(fit_keyboard(samples())) < 1e-6

    @pytest.mark.parametrize("seed", range(10))
    def test_untidy_presses_still_place_every_key(self, seed):
        assert worst_error(fit_keyboard(samples(spread=0.3, seed=seed))) < 0.5

    def test_a_few_slips_are_set_aside(self):
        pressed = samples()
        pressed[2] = sample("q", at="p")
        pressed[7] = sample("m", at="a")

        assert worst_error(fit_keyboard(pressed)) < 1e-6

    def test_too_few_samples_are_refused(self):
        assert fit_keyboard(samples(CALIBRATION_KEYS[: MIN_SAMPLES - 1])) is None

    def test_enough_samples_that_disagree_are_refused(self):
        rng = random.Random(3)
        scattered = [KeySample(key, rng.random(), rng.random()) for key in CALIBRATION_KEYS]

        assert fit_keyboard(scattered) is None

    def test_one_row_alone_cannot_place_the_keyboard(self):
        assert fit_keyboard(samples("qwertyuiop")) is None

    def test_a_finger_that_never_moved_cannot_place_the_keyboard(self):
        still = [KeySample(key, 0.5, 0.5) for key in CALIBRATION_KEYS]

        assert fit_keyboard(still) is None


class TestDistance:
    def test_distance_is_measured_in_keys(self):
        point = image_point(key_position("f"))

        assert KEYBOARD.distance(key_position("f"), point.x, point.y) == pytest.approx(0)
        assert KEYBOARD.distance(key_position("j"), point.x, point.y) == pytest.approx(3)
