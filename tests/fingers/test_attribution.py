import pytest

from fingerpunch.camera.landmarks import LandmarkSnapshot
from fingerpunch.fingers.attribution import (
    BUFFER_SECONDS,
    MAX_FRAME_GAP,
    MIN_PRESSES_FOR_ADVICE,
    PENDING_LIMIT,
    Attribution,
    FingerCount,
    FingerReport,
    FingertipTrack,
    KeyboardCalibrator,
    KeySlip,
    Keystroke,
    PressAttributor,
    calibration_finger,
    feedback_message,
    summarise,
)
from fingerpunch.fingers.finger_map import FINGERS, Hand, expected_fingers
from fingerpunch.fingers.keyboard import KEY_POSITIONS, KeyPosition, key_position
from fingerpunch.ui.calibration_dialog import CALIBRATION_KEYS
from tests.hands import (
    FRAME,
    KEYBOARD,
    LEFT_INDEX,
    LEFT_MIDDLE,
    LEFT_PINKY,
    LEFT_RING,
    RIGHT_INDEX,
    RIGHT_MIDDLE,
    RIGHT_PINKY,
    a_hand,
    image_point,
    pressing,
    snapshot,
)


def keystroke(character, timestamp=10.0):
    (expected,) = expected_fingers(character)
    return Keystroke(timestamp, character, expected)


@pytest.fixture
def attributor():
    created = PressAttributor()
    created.keyboard = KEYBOARD
    return created


def resolve(attributor, character, snapshots, timestamp=10.0):
    attributor.record_keystroke(timestamp, character)
    for item in snapshots:
        attributor.record_snapshot(item)
    (result,) = attributor.take()
    return result


class TestNamingTheFinger:
    @pytest.mark.parametrize("key", sorted(KEY_POSITIONS))
    def test_the_right_finger_is_accepted_on_every_key(self, attributor, key):
        (finger,) = expected_fingers(key)

        result = resolve(attributor, key, pressing(finger, key, 10.0))

        assert result.finger == finger
        assert result.correct is True

    @pytest.mark.parametrize("key, finger", [
        ("t", LEFT_MIDDLE),
        ("r", LEFT_MIDDLE),
        ("w", LEFT_INDEX),
        ("y", LEFT_INDEX),
        ("o", RIGHT_INDEX),
        ("p", RIGHT_MIDDLE),
    ])
    def test_a_wrong_finger_is_named(self, attributor, key, finger):
        result = resolve(attributor, key, pressing(finger, key, 10.0))

        assert result.finger == finger
        assert result.correct is False

    def test_a_key_nobody_is_near_is_not_attributed(self, attributor):
        assert resolve(attributor, "t", pressing(None, "t", 10.0)).finger is None

    def test_two_fingers_on_the_key_are_not_guessed_between(self, attributor):
        on_key = key_position("t")
        beside = KeyPosition(on_key.column - 0.2, on_key.row)
        frames = [
            snapshot(10.0 + offset, {LEFT_INDEX: beside, LEFT_MIDDLE: on_key})
            for offset in (-FRAME, FRAME)
        ]

        assert resolve(attributor, "t", frames).finger is None

    def test_two_wrong_fingers_close_together_are_still_a_wrong_press(self, attributor):
        on_key = key_position("p")
        beside = KeyPosition(on_key.column - 0.2, on_key.row)
        away = KeyPosition(on_key.column - 3, on_key.row)
        moved = {RIGHT_INDEX: on_key, RIGHT_MIDDLE: beside, RIGHT_PINKY: away}
        frames = [snapshot(10.0 + offset, moved) for offset in (-FRAME, FRAME)]

        result = resolve(attributor, "p", frames)

        assert result.finger == RIGHT_INDEX
        assert result.correct is False

    def test_a_hand_out_of_view_is_not_attributed(self, attributor):
        frames = [snapshot(10.0 + offset, sides=(Hand.RIGHT,)) for offset in (-FRAME, FRAME)]

        assert resolve(attributor, "f", frames).finger is None

    def test_no_hands_at_all_is_not_attributed(self, attributor):
        frames = [LandmarkSnapshot(10.0 + offset, ()) for offset in (-FRAME, FRAME)]

        assert resolve(attributor, "f", frames).finger is None


class TestFingertipTrack:
    def test_a_moment_between_frames_is_interpolated(self):
        track = FingertipTrack()
        track.record(snapshot(1.0, {LEFT_INDEX: key_position("f")}))
        track.record(snapshot(1.1, {LEFT_INDEX: key_position("g")}))

        tip = track.at(1.025)[LEFT_INDEX]

        assert KEYBOARD.locate(tip.x, tip.y).column == pytest.approx(
            key_position("f").column + 0.25
        )

    def test_a_moment_after_the_last_frame_is_unknown(self):
        track = FingertipTrack()
        track.record(snapshot(1.0))

        assert track.at(1.05) == {}

    def test_a_moment_before_the_first_frame_is_unknown(self):
        track = FingertipTrack()
        track.record(snapshot(1.0))

        assert track.at(0.95) == {}

    def test_a_long_gap_between_frames_is_not_bridged(self):
        track = FingertipTrack()
        track.record(snapshot(1.0))
        track.record(snapshot(1.0 + MAX_FRAME_GAP + 0.01))

        assert track.at(1.1) == {}

    @pytest.mark.parametrize("strong_first", [True, False])
    def test_the_more_confident_of_two_matching_hands_is_used(self, strong_first):
        resting = snapshot(0.0).hands[0]
        moved = {finger: key_position("p") for finger in FINGERS}
        ghost = a_hand(Hand.LEFT, moved, confidence=0.2)
        hands = (resting, ghost) if strong_first else (ghost, resting)
        track = FingertipTrack()
        track.record(LandmarkSnapshot(1.0, hands))
        track.record(LandmarkSnapshot(1.1, hands))

        tip = track.at(1.05)[LEFT_INDEX]

        assert KEYBOARD.distance(key_position("f"), tip.x, tip.y) == pytest.approx(0)

    def test_old_frames_are_dropped(self):
        track = FingertipTrack()
        for index in range(500):
            track.record(snapshot(index * FRAME))

        assert len(track) <= BUFFER_SECONDS / FRAME + 2


class TestPendingKeystrokes:
    def test_nothing_is_judged_before_calibration(self):
        assert PressAttributor().record_keystroke(1.0, "f") is False

    @pytest.mark.parametrize("character", [" ", "\t", "1"])
    def test_keys_without_a_position_are_not_judged(self, attributor, character):
        assert attributor.record_keystroke(1.0, character) is False
        assert attributor.pending == 0

    def test_a_press_waits_for_the_frame_after_it(self, attributor):
        before, after = pressing(LEFT_INDEX, "f", 10.0, count=2)
        attributor.record_snapshot(before)
        attributor.record_keystroke(10.0, "f")
        assert attributor.take() == []

        attributor.record_snapshot(after)

        assert [item.finger for item in attributor.take()] == [LEFT_INDEX]

    def test_results_are_handed_over_once(self, attributor):
        resolve(attributor, "f", pressing(LEFT_INDEX, "f", 10.0))

        assert attributor.take() == []

    def test_fast_presses_are_resolved_in_order(self, attributor):
        for index, (key, finger) in enumerate(
            (("t", LEFT_INDEX), ("e", LEFT_MIDDLE), ("y", RIGHT_INDEX))
        ):
            at = 10.0 + index * 4 * FRAME
            attributor.record_keystroke(at, key)
            for item in pressing(finger, key, at):
                attributor.record_snapshot(item)

        assert [item.finger for item in attributor.take()] == [
            LEFT_INDEX,
            LEFT_MIDDLE,
            RIGHT_INDEX,
        ]

    def test_the_final_press_of_a_session_is_not_counted_as_missed(self, attributor):
        attributor.record_snapshot(snapshot(10.0))
        attributor.record_keystroke(10.01, "f")

        attributor.flush()

        assert attributor.pending == 0
        assert attributor.take() == []

    def test_presses_after_the_camera_stalled_count_as_missed(self, attributor):
        attributor.record_snapshot(snapshot(10.0))
        attributor.record_keystroke(10.01 + MAX_FRAME_GAP, "f")

        attributor.flush()

        assert [item.finger for item in attributor.take()] == [None]

    def test_losing_the_calibration_leaves_waiting_presses_unjudged(self, attributor):
        attributor.record_keystroke(10.0, "f")
        attributor.keyboard = None

        for item in pressing(LEFT_INDEX, "f", 10.0):
            attributor.record_snapshot(item)

        assert [item.finger for item in attributor.take()] == [None]

    def test_waiting_presses_do_not_pile_up(self, attributor):
        for index in range(PENDING_LIMIT * 2):
            attributor.record_keystroke(float(index), "f")

        assert attributor.pending == PENDING_LIMIT

    def test_resetting_keeps_the_calibration_and_nothing_else(self, attributor):
        before, after = pressing(LEFT_INDEX, "f", 10.0, count=2)
        attributor.record_snapshot(before)
        attributor.record_keystroke(10.0, "f")

        attributor.reset()
        attributor.record_snapshot(after)

        assert attributor.pending == 0
        assert attributor.take() == []
        assert attributor.keyboard == KEYBOARD


class TestCalibrating:
    def press(self, calibrator, key, at, finger=None):
        finger = finger or calibration_finger(key)
        accepted = calibrator.record_keystroke(at, key)
        for item in pressing(finger, key, at):
            calibrator.record_snapshot(item)
        return accepted

    def test_each_hand_calibrates_with_its_index_finger(self):
        assert calibration_finger("a") == LEFT_INDEX
        assert calibration_finger("p") == RIGHT_INDEX

    def test_the_prompted_keys_produce_a_matching_keyboard(self):
        calibrator = KeyboardCalibrator(CALIBRATION_KEYS)
        for index, key in enumerate(CALIBRATION_KEYS):
            assert calibrator.target == key
            assert self.press(calibrator, key, 10.0 + index) is True

        assert calibrator.is_finished is True
        keyboard = calibrator.keyboard()
        point = image_point(key_position("g"))
        assert keyboard.distance(key_position("g"), point.x, point.y) < 1e-6

    def test_a_different_key_does_not_move_the_prompt(self):
        calibrator = KeyboardCalibrator("fj")

        assert calibrator.record_keystroke(1.0, "k") is False
        assert calibrator.target == "f"

    def test_keys_after_the_last_prompt_are_ignored(self):
        calibrator = KeyboardCalibrator("f")
        self.press(calibrator, "f", 1.0)

        assert calibrator.record_keystroke(2.0, "f") is False

    def test_it_waits_for_the_frame_after_the_last_press(self):
        calibrator = KeyboardCalibrator("f")
        calibrator.record_keystroke(1.0, "f")

        assert calibrator.target is None
        assert calibrator.is_finished is False

    def test_a_press_the_camera_missed_gives_no_sample(self):
        calibrator = KeyboardCalibrator("f")
        calibrator.record_keystroke(1.0, "f")
        calibrator.record_snapshot(LandmarkSnapshot(1.1, ()))

        assert calibrator.is_finished is True
        assert calibrator.samples == []
        assert calibrator.keyboard() is None


class TestSummarising:
    def test_an_empty_session_reports_nothing(self):
        report = summarise([])

        assert report == FingerReport(0, 0, 0, ())
        assert report.accuracy == 0.0

    def test_presses_are_counted_against_the_expected_finger(self):
        report = summarise(
            [Attribution(keystroke("f"), LEFT_INDEX), Attribution(keystroke("f"), LEFT_MIDDLE)]
        )

        assert report.fingers == (FingerCount(LEFT_INDEX, 2, 1),)
        assert report.accuracy == pytest.approx(50.0)

    def test_missed_presses_are_kept_apart_from_mistakes(self):
        report = summarise([Attribution(keystroke("f"), None)])

        assert report == FingerReport(0, 0, 1, ())

    def test_fingers_are_listed_left_to_right(self):
        report = summarise(
            [
                Attribution(keystroke(";"), RIGHT_PINKY),
                Attribution(keystroke("a"), LEFT_PINKY),
                Attribution(keystroke("f"), LEFT_INDEX),
            ]
        )

        assert [count.finger for count in report.fingers] == [LEFT_PINKY, LEFT_INDEX, RIGHT_PINKY]


class TestFingerCounts:
    def test_accuracy_of_an_unused_finger_is_zero(self):
        assert FingerCount(LEFT_INDEX, 0, 0).accuracy == 0.0

    def test_accuracy_is_correct_over_presses(self):
        assert FingerCount(LEFT_INDEX, 4, 3).accuracy == pytest.approx(75.0)

    def test_weakest_ignores_fingers_with_too_few_presses(self):
        report = FingerReport(10, 9, 0, (FingerCount(LEFT_RING, MIN_PRESSES_FOR_ADVICE - 1, 0),))

        assert report.weakest() == ()

    def test_weakest_ignores_perfect_fingers(self):
        assert FingerReport(10, 10, 0, (FingerCount(LEFT_RING, 10, 10),)).weakest() == ()

    def test_weakest_is_ordered_by_accuracy_then_volume(self):
        low = FingerCount(LEFT_RING, 10, 1)
        small = FingerCount(LEFT_PINKY, 4, 2)
        large = FingerCount(RIGHT_PINKY, 20, 10)

        assert FingerReport(34, 13, 0, (small, low, large)).weakest() == (low, large, small)

    def test_weakest_respects_the_limit(self):
        counts = tuple(FingerCount(finger, 10, index) for index, finger in enumerate(FINGERS))

        assert len(FingerReport(100, 45, 0, counts).weakest(limit=2)) == 2


class TestMessages:
    def test_a_correct_press_is_confirmed(self):
        assert feedback_message(Attribution(keystroke("f"), LEFT_INDEX)) == "F: correct finger"

    def test_a_wrong_press_says_which_finger_to_use(self):
        message = feedback_message(Attribution(keystroke("y"), LEFT_INDEX))

        assert message == "Y: use your right index, not your left index"

    def test_an_unclear_press_says_so(self):
        message = feedback_message(Attribution(keystroke("f"), None))

        assert message == "F: could not see which finger you used"


class TestSlips:
    def test_repeated_slips_are_counted_most_frequent_first(self):
        report = summarise(
            [
                Attribution(keystroke("t"), LEFT_MIDDLE),
                Attribution(keystroke("y"), LEFT_INDEX),
                Attribution(keystroke("Y"), LEFT_INDEX),
                Attribution(keystroke("f"), LEFT_INDEX),
                Attribution(keystroke("f"), None),
            ]
        )

        assert report.slips == (
            KeySlip("y", RIGHT_INDEX, LEFT_INDEX, 2),
            KeySlip("t", LEFT_INDEX, LEFT_MIDDLE, 1),
        )

    def test_different_wrong_fingers_on_one_key_are_kept_apart(self):
        report = summarise(
            [
                Attribution(keystroke("t"), LEFT_MIDDLE),
                Attribution(keystroke("t"), RIGHT_INDEX),
            ]
        )

        assert {slip.used for slip in report.slips} == {LEFT_MIDDLE, RIGHT_INDEX}


def a_slip(character, intended, finger):
    fingers = expected_fingers(intended)
    expected = next(iter(fingers)) if len(fingers) == 1 else None
    return Attribution(Keystroke(1.0, character, expected, 0, intended), finger)


class TestWrongKeys:
    def test_the_press_is_judged_against_the_key_that_was_wanted(self):
        slip = a_slip("t", "y", LEFT_INDEX)

        assert slip.correct is False
        assert slip.wrong_finger is True
        assert feedback_message(slip) == "Y: use your right index, not your left index"

    def test_the_right_finger_on_the_wrong_key_is_a_miss_but_not_a_wrong_finger(self):
        slip = a_slip("u", "y", RIGHT_INDEX)

        assert slip.correct is False
        assert slip.wrong_finger is False
        assert feedback_message(slip) == "Pressed U instead of Y"

    def test_it_counts_even_when_the_finger_was_not_seen(self):
        slip = a_slip("t", "y", None)

        assert slip.judged is True
        assert slip.correct is False
        assert feedback_message(slip) == "Pressed T instead of Y"

    def test_a_key_in_place_of_a_space_blames_no_finger(self):
        slip = a_slip("y", " ", RIGHT_INDEX)

        assert slip.correct is False
        assert slip.wrong_finger is False
        assert feedback_message(slip) == "Pressed Y instead of Space"

    def test_a_missed_shift_is_not_a_wrong_key(self):
        assert a_slip("t", "T", LEFT_INDEX).correct is True

    def test_correcting_a_wrong_key_does_not_restore_a_perfect_score(self):
        report = summarise(
            [a_slip("t", "y", LEFT_INDEX), Attribution(keystroke("y"), RIGHT_INDEX)]
        )

        assert (report.correct, report.attributed) == (1, 2)
        assert report.slips == (KeySlip("y", RIGHT_INDEX, LEFT_INDEX, 1),)
        assert report.fingers == (FingerCount(RIGHT_INDEX, 2, 1),)

    def test_misses_without_a_wrong_finger_are_not_listed_as_slips(self):
        report = summarise(
            [
                a_slip("u", "y", RIGHT_INDEX),
                a_slip("t", "y", None),
                a_slip("y", " ", RIGHT_INDEX),
            ]
        )

        assert (report.correct, report.attributed, report.unattributed) == (0, 3, 0)
        assert report.slips == ()
        assert report.fingers == (FingerCount(RIGHT_INDEX, 2, 0),)

    @pytest.mark.parametrize("pressed, intended", [("t", "y"), (" ", "y"), ("5", "y"), ("y", " ")])
    def test_a_wrong_key_is_always_recorded(self, attributor, pressed, intended):
        assert attributor.record_keystroke(10.0, pressed, 0, intended) is True
        for item in pressing(LEFT_INDEX, "t", 10.0):
            attributor.record_snapshot(item)

        (attribution,) = attributor.take()
        assert attribution.judged is True
        assert attribution.correct is False
        assert attribution.keystroke.expected == (None if intended == " " else RIGHT_INDEX)

    def test_a_space_in_the_right_place_is_still_not_judged(self, attributor):
        assert attributor.record_keystroke(10.0, " ", 0, " ") is False

    def test_a_wrong_key_at_the_very_end_is_not_dropped(self, attributor):
        attributor.record_snapshot(snapshot(10.0))
        attributor.record_keystroke(10.01, "t", 0, "y")

        attributor.flush()

        assert len(attributor.take()) == 1
