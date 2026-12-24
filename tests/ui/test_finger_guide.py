import string

import pytest
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor

from fingerpunch.fingers.attribution import Attribution, Keystroke
from fingerpunch.fingers.finger_map import Hand, expected_fingers
from fingerpunch.ui import finger_guide, styles
from fingerpunch.ui.finger_guide import (
    EITHER_THUMB,
    FIX_TITLE,
    MISTAKE_MS,
    NO_KEY_TITLE,
    VIEW_HEIGHT,
    VIEW_WIDTH,
    FingerGuide,
    finger_color,
    finger_line,
    key_prompt,
    key_rect,
    shift_rect,
)
from fingerpunch.ui.palette import COLORBLIND, STANDARD
from tests.hands import (
    LEFT_INDEX,
    LEFT_PINKY,
    LEFT_RING,
    LEFT_THUMB,
    RIGHT_INDEX,
    RIGHT_PINKY,
    RIGHT_THUMB,
)


@pytest.fixture
def guide(qapp):
    widget = FingerGuide()
    yield widget
    widget.deleteLater()


def a_press(character, used):
    (expected,) = expected_fingers(character)
    return Attribution(Keystroke(1.0, character, expected), used)


def near(actual, expected, tolerance=3):
    return all(
        abs(a - b) <= tolerance
        for a, b in zip(actual.getRgb()[:3], expected.getRgb()[:3], strict=True)
    )


def color_at(guide, point):
    return guide.view.grab().toImage().pixelColor(point.toPoint())


def key_color(guide, rect):
    return color_at(guide, rect.topLeft() + QPointF(5, 5))


def finger_middle(finger):
    start, end = finger_line(finger)
    return (start + end) / 2


def finger_edge(finger):
    return finger_middle(finger) + QPointF(finger_guide.FINGER_WIDTH / 2 + 0.5, 0)


class TestPrompt:
    @pytest.mark.parametrize("letter", string.ascii_lowercase)
    def test_every_letter_names_its_finger(self, letter):
        (finger,) = expected_fingers(letter)

        prompt = key_prompt(letter)

        assert prompt.title == f"Next key: {letter.upper()}"
        assert prompt.finger.lower() == f"{finger} finger"

    def test_a_left_hand_capital_holds_shift_with_the_right_pinky(self):
        assert key_prompt("T") == ("Next key: Shift (right pinky) + T", "Left index finger")

    def test_a_right_hand_capital_holds_shift_with_the_left_pinky(self):
        assert key_prompt("Y") == ("Next key: Shift (left pinky) + Y", "Right index finger")

    def test_space_can_use_either_thumb(self):
        assert key_prompt(" ") == ("Next key: Space", EITHER_THUMB)

    def test_a_key_nobody_is_assigned_names_no_finger(self):
        assert key_prompt("é") == ("Next key: é", "")


class TestLayout:
    def test_everything_fits_inside_the_picture(self):
        rects = [key_rect(key) for key in string.ascii_lowercase + " ;,./"]
        rects += [shift_rect(hand) for hand in Hand]

        assert all(rect.left() >= 0 and rect.right() <= VIEW_WIDTH for rect in rects)
        assert all(rect.bottom() <= VIEW_HEIGHT for rect in rects)

    def test_no_two_keys_overlap(self):
        rects = [key_rect(key) for key in string.ascii_lowercase + " ;,./"]
        rects += [shift_rect(hand) for hand in Hand]

        overlaps = [
            (a, b) for i, a in enumerate(rects) for b in rects[i + 1 :] if a.intersects(b)
        ]
        assert overlaps == []

    def test_the_hands_mirror_each_other(self):
        left, right = finger_middle(LEFT_PINKY), finger_middle(RIGHT_PINKY)

        assert left.x() == VIEW_WIDTH - right.x()
        assert left.x() < finger_middle(LEFT_INDEX).x() < finger_middle(LEFT_THUMB).x()

    def test_a_key_off_the_picture_has_no_place(self):
        assert key_rect("1") is None


class TestNextKey:
    def test_the_key_and_its_finger_light_up(self, guide):
        bright, dim = finger_color(RIGHT_INDEX, True), finger_color(RIGHT_INDEX, False)
        assert near(key_color(guide, key_rect("y")), dim)
        assert near(color_at(guide, finger_middle(RIGHT_INDEX)), dim)

        guide.show_next("y")

        assert near(key_color(guide, key_rect("y")), bright)
        assert near(color_at(guide, finger_middle(RIGHT_INDEX)), bright)
        assert near(key_color(guide, key_rect("u")), dim)
        assert near(color_at(guide, finger_middle(LEFT_INDEX)), dim)

    def test_a_capital_lights_the_other_hands_shift_as_well(self, guide):
        guide.show_next("T")

        assert guide.view.active_fingers() == {LEFT_INDEX, RIGHT_PINKY}
        assert near(key_color(guide, key_rect("t")), finger_color(LEFT_INDEX, True))
        assert near(key_color(guide, shift_rect(Hand.RIGHT)), finger_color(RIGHT_PINKY, True))
        assert near(key_color(guide, shift_rect(Hand.LEFT)), finger_color(LEFT_PINKY, False))

    def test_space_lights_both_thumbs(self, guide):
        guide.show_next(" ")

        assert guide.view.active_fingers() == {LEFT_THUMB, RIGHT_THUMB}
        assert near(key_color(guide, key_rect(" ")), finger_color(LEFT_THUMB, True))

    def test_nothing_is_lit_once_the_text_is_typed(self, guide):
        guide.show_next("y")

        guide.show_end(finished=True)

        assert guide.view.active_fingers() == frozenset()
        assert guide.title.text() == NO_KEY_TITLE
        assert guide.finger.text() == ""

    def test_mistakes_left_at_the_end_are_pointed_out(self, guide):
        guide.show_end(finished=False)

        assert guide.title.text() == FIX_TITLE



class TestPressFeedback:
    def test_a_wrong_press_says_what_to_do_instead(self, guide):
        guide.show_press(a_press("y", LEFT_INDEX))

        assert guide.feedback.text() == "Y: use your right index, not your left index"
        assert STANDARD.incorrect in guide.feedback.styleSheet()

    def test_the_key_and_the_finger_used_are_outlined(self, guide):
        mistake = QColor(STANDARD.incorrect)
        edge = key_rect("y").topLeft() + QPointF(10, 0)
        assert not near(color_at(guide, edge), mistake, 40)
        assert not near(color_at(guide, finger_edge(LEFT_INDEX)), mistake, 40)

        guide.show_press(a_press("y", LEFT_INDEX))

        assert near(color_at(guide, edge), mistake, 40)
        assert near(color_at(guide, finger_edge(LEFT_INDEX)), mistake, 40)
        assert not near(color_at(guide, finger_edge(RIGHT_INDEX)), mistake, 40)

    def test_a_right_press_is_confirmed(self, guide):
        guide.show_press(a_press("f", LEFT_INDEX))

        assert guide.feedback.text() == "F: correct finger"
        assert STANDARD.correct in guide.feedback.styleSheet()
        assert guide.view.mistake is None

    def test_an_unseen_press_is_muted_and_not_counted(self, guide):
        guide.show_press(a_press("f", None))

        assert guide.feedback.text() == "F: could not see which finger you used"
        assert styles.TEXT_MUTED in guide.feedback.styleSheet()
        assert guide.tally.text() == ""

    @pytest.mark.parametrize("finger", [LEFT_INDEX, None])
    def test_a_mistake_is_not_wiped_by_the_next_press(self, guide, finger):
        guide.show_press(a_press("y", LEFT_INDEX))
        before = guide.feedback.text()

        guide.show_press(a_press("f", finger))

        assert guide.feedback.text() == before
        assert guide.view.mistake is not None

    def test_a_newer_mistake_replaces_it(self, guide):
        guide.show_press(a_press("y", LEFT_INDEX))

        guide.show_press(a_press("f", RIGHT_INDEX))

        assert guide.feedback.text() == "F: use your left index, not your right index"

    def test_a_mistake_fades_after_a_few_seconds(self, guide):
        guide.show_press(a_press("y", LEFT_INDEX))
        assert guide._mistake_timer.isActive()
        assert guide._mistake_timer.interval() == MISTAKE_MS

        guide._mistake_timer.timeout.emit()

        assert guide.feedback.text() == ""
        assert guide.view.mistake is None
        guide.show_press(a_press("f", LEFT_INDEX))
        assert guide.feedback.text() == "F: correct finger"

    def test_a_corrected_wrong_key_still_shows_in_the_tally(self, guide):
        wrong = Attribution(Keystroke(1.0, "u", RIGHT_INDEX, 0, "y"), RIGHT_INDEX)

        guide.show_press(wrong)
        guide.show_press(a_press("y", RIGHT_INDEX))

        assert guide.tally.text() == "Correct finger: 1 of 2"
        assert guide.feedback.text() == "Pressed U instead of Y"
        assert STANDARD.incorrect in guide.feedback.styleSheet()
        assert guide.view.mistake == wrong

    def test_the_tally_counts_judged_presses(self, guide):
        guide.show_press(a_press("y", LEFT_INDEX))
        guide.show_press(a_press("f", LEFT_INDEX))
        guide.show_press(a_press("f", None))

        assert guide.tally.text() == "Correct finger: 1 of 2"

    def test_resetting_starts_the_tally_again(self, guide):
        guide.set_hint("a hint")
        guide.show_press(a_press("y", LEFT_INDEX))

        guide.reset()

        assert guide.tally.text() == ""
        assert guide.feedback.text() == "a hint"
        assert guide.view.mistake is None
        guide.show_press(a_press("f", LEFT_INDEX))
        assert guide.tally.text() == "Correct finger: 1 of 1"


class TestPalettes:
    def corner(self, guide, character):
        rect = key_rect(character)
        return guide.view.grab().toImage().copy(
            int(rect.right()) - 6, int(rect.bottom()) - 8, 6, 8
        )

    def test_the_guide_starts_on_the_standard_palette(self, guide):
        assert guide.palette is STANDARD
        assert guide.view.palette is STANDARD

    def test_keys_take_the_chosen_palette(self, guide):
        guide.show_next("t")

        guide.set_palette(COLORBLIND)

        assert near(key_color(guide, key_rect("t")), finger_color(LEFT_INDEX, True, COLORBLIND))

    def test_markers_are_drawn_only_when_the_palette_asks(self, guide):
        guide.set_palette(COLORBLIND._replace(markers=False))
        plain = self.corner(guide, "q")

        guide.set_palette(COLORBLIND)

        assert self.corner(guide, "q") != plain

    def test_markers_label_the_fingers_too(self, guide):
        _, end = finger_line(LEFT_RING)
        box = QRectF(end.x() - 4, end.y() - 4, 8, 8).toRect()
        guide.set_palette(COLORBLIND._replace(markers=False))
        plain = guide.view.grab().toImage().copy(box)

        guide.set_palette(COLORBLIND)

        assert guide.view.grab().toImage().copy(box) != plain

    def test_mistakes_use_the_palette_colours(self, guide):
        guide.set_palette(COLORBLIND)

        guide.show_press(a_press("y", LEFT_INDEX))
        assert COLORBLIND.incorrect in guide.feedback.styleSheet()
        assert near(color_at(guide, finger_edge(LEFT_INDEX)), QColor(COLORBLIND.incorrect), 40)

        guide._mistake_timer.timeout.emit()
        guide.show_press(a_press("f", LEFT_INDEX))
        assert COLORBLIND.correct in guide.feedback.styleSheet()
