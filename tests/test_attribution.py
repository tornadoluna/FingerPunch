import random

import pytest

from fingerpunch.camera.attribution import (
    LOOKAHEAD_SECONDS,
    MIN_DESCENT,
    MIN_PRESSES_FOR_ADVICE,
    MIN_SAMPLES,
    PENDING_LIMIT,
    SNAPSHOT_LIMIT,
    Attribution,
    FingerCount,
    FingerReport,
    Keystroke,
    PressAttributor,
    attribute,
    describe_key,
    feedback_message,
    hand_scale,
    summarise,
    target_finger,
)
from fingerpunch.camera.landmarks import (
    FINGERTIP_LANDMARKS,
    LANDMARKS_PER_HAND,
    DetectedHand,
    LandmarkSnapshot,
    Point,
)
from fingerpunch.finger_map import FINGERS, Digit, Finger, Hand, expected_fingers

FRAME = 0.033
BASE = 2.5
START = 10.0
SCALE = 0.15
DEPTH = 0.5

LEFT_INDEX = Finger(Hand.LEFT, Digit.INDEX)
LEFT_MIDDLE = Finger(Hand.LEFT, Digit.MIDDLE)
LEFT_RING = Finger(Hand.LEFT, Digit.RING)
LEFT_PINKY = Finger(Hand.LEFT, Digit.PINKY)
LEFT_THUMB = Finger(Hand.LEFT, Digit.THUMB)
RIGHT_INDEX = Finger(Hand.RIGHT, Digit.INDEX)
RIGHT_THUMB = Finger(Hand.RIGHT, Digit.THUMB)
RIGHT_PINKY = Finger(Hand.RIGHT, Digit.PINKY)


def make_hand(side, extensions, confidence=0.9, wrist_y=0.2, scale=SCALE):
    x = 0.3 if side is Hand.LEFT else 0.7
    points = [Point(x, wrist_y, 0.0) for _ in range(LANDMARKS_PER_HAND)]
    points[9] = Point(x, wrist_y + scale, 0.0)
    for digit, index in FINGERTIP_LANDMARKS.items():
        points[index] = Point(x, wrist_y + extensions.get(digit, BASE) * scale, 0.0)
    return DetectedHand(side, tuple(points), confidence)


def build(frames, start=START, step=FRAME, confidence=0.9, wrist_ys=None):
    snapshots = []
    for index, extensions in enumerate(frames):
        by_side = {}
        for finger, value in extensions.items():
            by_side.setdefault(finger.hand, {})[finger.digit] = value
        wrist_y = 0.2 if wrist_ys is None else wrist_ys[index]
        hands = tuple(
            make_hand(side, digits, confidence, wrist_y) for side, digits in by_side.items()
        )
        snapshots.append(LandmarkSnapshot(start + index * step, hands))
    return snapshots


def flat(count=12, fingers=FINGERS):
    return [{finger: BASE for finger in fingers} for _ in range(count)]


def press(frames, finger, at, depth=DEPTH, width=3):
    for index, extensions in enumerate(frames):
        extensions[finger] = BASE + max(0.0, depth * (1 - abs(index - at) / width))
    return frames


def moment(index, start=START, step=FRAME):
    return start + index * step


def keystroke(character, at=6, start=START, step=FRAME):
    return Keystroke(moment(at, start, step), character, expected_fingers(character))


class TestHandGeometry:
    def test_scale_is_the_wrist_to_knuckle_distance(self):
        hand = make_hand(Hand.LEFT, {}, scale=0.2)

        assert hand_scale(hand) == pytest.approx(0.2)

    def test_a_collapsed_hand_contributes_nothing(self):
        frames = press(flat(), LEFT_INDEX, 6)
        snapshots = [
            LandmarkSnapshot(
                snapshot.timestamp,
                tuple(
                    DetectedHand(h.hand, tuple(Point(p.x, 0.2, p.z) for p in h.points), h.confidence)
                    for h in snapshot.hands
                ),
            )
            for snapshot in build(frames)
        ]

        assert attribute(snapshots, keystroke("f")).finger is None

    @pytest.mark.parametrize("weak_first", [True, False])
    def test_only_the_most_confident_hand_of_a_side_is_used(self, weak_first):
        frames = press(flat(fingers=[LEFT_INDEX, LEFT_MIDDLE]), LEFT_INDEX, 6)
        snapshots = []
        for snapshot in build(frames):
            strong = snapshot.hands[0]
            weak = make_hand(Hand.LEFT, {digit: BASE for digit in Digit}, confidence=0.1)
            pair = (weak, strong) if weak_first else (strong, weak)
            snapshots.append(LandmarkSnapshot(snapshot.timestamp, pair))

        assert attribute(snapshots, keystroke("f")).finger == LEFT_INDEX


class TestAttributingOnePress:
    def test_the_descending_finger_is_named(self):
        snapshots = build(press(flat(), LEFT_INDEX, 6))

        result = attribute(snapshots, keystroke("f"))

        assert result.finger == LEFT_INDEX
        assert result.correct is True
        assert result.confidence > 0

    def test_a_press_by_the_wrong_finger_is_named_and_marked_wrong(self):
        snapshots = build(press(flat(), LEFT_INDEX, 6))

        result = attribute(snapshots, keystroke("y"))

        assert result.finger == LEFT_INDEX
        assert result.correct is False

    def test_still_hands_attribute_to_nobody(self):
        result = attribute(build(flat()), keystroke("f"))

        assert result.finger is None
        assert result.correct is False
        assert result.confidence == 0.0

    def test_no_snapshots_at_all_attribute_to_nobody(self):
        assert attribute([], keystroke("f")).finger is None

    def test_a_dip_smaller_than_the_threshold_is_ignored(self):
        snapshots = build(press(flat(), LEFT_INDEX, 6, depth=MIN_DESCENT / 2))

        assert attribute(snapshots, keystroke("f")).finger is None

    def test_a_dip_above_the_threshold_is_accepted(self):
        snapshots = build(press(flat(), LEFT_INDEX, 6, depth=MIN_DESCENT * 4))

        assert attribute(snapshots, keystroke("f")).finger == LEFT_INDEX

    def test_too_few_frames_in_the_window_attribute_to_nobody(self):
        frames = press(flat(count=MIN_SAMPLES - 1), LEFT_INDEX, 1)
        snapshots = build(frames)

        assert attribute(snapshots, keystroke("f", at=1)).finger is None

    def test_frames_outside_the_window_are_not_consulted(self):
        snapshots = build(press(flat(), LEFT_INDEX, 6), step=1.0)

        assert attribute(snapshots, keystroke("f", at=6, step=1.0)).finger is None


class TestRejectingNonPresses:
    def test_the_whole_hand_moving_down_is_not_a_press(self):
        frames = flat()
        wrist_ys = [0.2 + index * 0.01 for index in range(len(frames))]
        snapshots = build(frames, wrist_ys=wrist_ys)

        assert attribute(snapshots, keystroke("f")).finger is None

    def test_a_finger_only_lifting_is_not_a_press(self):
        frames = flat()
        for index, extensions in enumerate(frames):
            extensions[LEFT_INDEX] = BASE + DEPTH - index * 0.05
        snapshots = build(frames)

        assert attribute(snapshots, keystroke("f")).finger is None

    def test_the_press_nearest_the_keystroke_wins(self):
        frames = press(flat(), LEFT_MIDDLE, 3)
        frames = press(frames, LEFT_INDEX, 6)
        snapshots = build(frames)

        assert attribute(snapshots, keystroke("f")).finger == LEFT_INDEX


class TestAmbiguity:
    def test_two_equal_presses_that_disagree_attribute_to_nobody(self):
        frames = press(flat(), LEFT_INDEX, 6)
        frames = press(frames, RIGHT_INDEX, 6)
        snapshots = build(frames)

        assert attribute(snapshots, keystroke("f")).finger is None

    def test_two_equal_presses_that_agree_still_attribute(self):
        frames = press(flat(), LEFT_THUMB, 6)
        frames = press(frames, RIGHT_THUMB, 6)
        snapshots = build(frames)

        result = attribute(snapshots, keystroke(" "))

        assert result.finger in (LEFT_THUMB, RIGHT_THUMB)
        assert result.correct is True

    def test_two_equal_wrong_presses_still_attribute(self):
        frames = press(flat(), LEFT_PINKY, 6)
        frames = press(frames, LEFT_RING, 6)
        snapshots = build(frames)

        result = attribute(snapshots, keystroke("f"))

        assert result.finger in (LEFT_PINKY, LEFT_RING)
        assert result.correct is False

    def test_a_clear_winner_beats_a_disagreeing_runner_up(self):
        frames = press(flat(), LEFT_INDEX, 6, depth=DEPTH)
        frames = press(frames, RIGHT_INDEX, 6, depth=DEPTH * 0.2)
        snapshots = build(frames)

        assert attribute(snapshots, keystroke("f")).finger == LEFT_INDEX

    def test_confidence_reflects_the_margin_over_the_runner_up(self):
        clear = attribute(build(press(flat(), LEFT_INDEX, 6)), keystroke("f"))
        contested = attribute(
            build(press(press(flat(), LEFT_INDEX, 6), LEFT_MIDDLE, 6, depth=DEPTH * 0.9)),
            keystroke("f"),
        )

        assert clear.confidence > contested.confidence


class TestPendingQueue:
    def test_a_key_with_no_assigned_finger_is_not_queued(self):
        attributor = PressAttributor()

        assert attributor.record_keystroke(1.0, "\t") is False
        assert attributor.pending == 0

    def test_an_assigned_key_is_queued(self):
        attributor = PressAttributor()

        assert attributor.record_keystroke(1.0, "f") is True
        assert attributor.pending == 1

    def test_nothing_resolves_until_the_lookahead_has_passed(self):
        attributor = PressAttributor()
        frames = press(flat(), LEFT_INDEX, 6)
        attributor.record_keystroke(moment(6), "f")

        for snapshot in build(frames)[:7]:
            attributor.record_snapshot(snapshot)

        assert attributor.pending == 1
        assert attributor.take() == []

    def test_the_keystroke_resolves_once_later_frames_arrive(self):
        attributor = PressAttributor()
        frames = press(flat(), LEFT_INDEX, 6)
        attributor.record_keystroke(moment(6), "f")

        for snapshot in build(frames):
            attributor.record_snapshot(snapshot)

        resolved = attributor.take()

        assert attributor.pending == 0
        assert [item.finger for item in resolved] == [LEFT_INDEX]

    def test_taking_twice_does_not_repeat_a_result(self):
        attributor = PressAttributor()
        attributor.record_keystroke(moment(6), "f")
        for snapshot in build(press(flat(), LEFT_INDEX, 6)):
            attributor.record_snapshot(snapshot)

        assert len(attributor.take()) == 1
        assert attributor.take() == []

    def test_flushing_resolves_what_the_lookahead_never_covered(self):
        attributor = PressAttributor()
        attributor.record_keystroke(moment(11), "f")
        for snapshot in build(press(flat(), LEFT_INDEX, 11)):
            attributor.record_snapshot(snapshot)

        assert attributor.pending == 1
        attributor.flush()

        assert attributor.pending == 0
        assert [item.finger for item in attributor.take()] == [LEFT_INDEX]

    def test_resetting_drops_frames_keystrokes_and_results(self):
        attributor = PressAttributor()
        attributor.record_keystroke(moment(6), "f")
        for snapshot in build(press(flat(), LEFT_INDEX, 6)):
            attributor.record_snapshot(snapshot)

        attributor.reset()

        assert attributor.pending == 0
        assert attributor.buffered == 0
        assert attributor.take() == []

    def test_the_frame_buffer_stays_small_while_nothing_is_pending(self):
        attributor = PressAttributor()

        for index in range(500):
            attributor.record_snapshot(LandmarkSnapshot(index * FRAME, ()))

        assert attributor.buffered <= 5

    def test_the_oldest_frame_a_pending_keystroke_needs_is_kept(self):
        attributor = PressAttributor()
        frames = flat(count=16)
        for index, extensions in enumerate(frames):
            if index >= 10:
                extensions[LEFT_INDEX] = BASE + 0.5
            elif index == 9:
                extensions[LEFT_INDEX] = BASE + 0.49
        snapshots = build(frames)

        for index, snapshot in enumerate(snapshots):
            if index == 10:
                attributor.record_keystroke(snapshot.timestamp, "f")
            attributor.record_snapshot(snapshot)

        assert [item.finger for item in attributor.take()] == [LEFT_INDEX]

    def test_keystrokes_do_not_pile_up_without_a_camera(self):
        attributor = PressAttributor()

        for index in range(PENDING_LIMIT * 2):
            attributor.record_keystroke(index * 0.1, "f")

        assert attributor.pending == PENDING_LIMIT

    def test_frames_do_not_pile_up_behind_a_stuck_keystroke(self):
        attributor = PressAttributor()
        attributor.record_keystroke(0.0, "f")

        for index in range(SNAPSHOT_LIMIT * 2):
            attributor.record_snapshot(LandmarkSnapshot(index * FRAME, ()))

        assert attributor.buffered <= SNAPSHOT_LIMIT

    def test_a_whole_typed_word_is_attributed_in_order(self):
        attributor = PressAttributor()
        typed = [("f", LEFT_INDEX), ("j", RIGHT_INDEX), ("d", LEFT_MIDDLE)]
        step = FRAME
        frames = flat(count=40)
        for offset, (_, finger) in enumerate(typed):
            press(frames, finger, 8 + offset * 8)
        snapshots = build(frames, step=step)

        for index, snapshot in enumerate(snapshots):
            for offset, (character, _) in enumerate(typed):
                if index == 8 + offset * 8:
                    attributor.record_keystroke(snapshot.timestamp, character)
            attributor.record_snapshot(snapshot)

        attributor.flush()
        resolved = attributor.take()

        assert [item.keystroke.character for item in resolved] == ["f", "j", "d"]
        assert [item.finger for item in resolved] == [finger for _, finger in typed]
        assert all(item.correct for item in resolved)


class TestTargetFinger:
    def test_a_single_expectation_is_the_target(self):
        assert target_finger(expected_fingers("f"), RIGHT_INDEX) == LEFT_INDEX

    def test_a_correct_press_targets_the_finger_used(self):
        assert target_finger(expected_fingers(" "), RIGHT_THUMB) == RIGHT_THUMB

    def test_a_wrong_press_targets_the_expectation_on_the_same_hand(self):
        assert target_finger(expected_fingers(" "), RIGHT_INDEX) == RIGHT_THUMB

    def test_an_unseen_press_falls_back_to_the_first_expectation(self):
        assert target_finger(expected_fingers(" "), None) == LEFT_THUMB


class TestSummarising:
    def test_an_empty_session_reports_nothing(self):
        report = summarise([])

        assert report == FingerReport(0, 0, 0, ())
        assert report.accuracy == 0.0

    def test_presses_are_counted_against_the_expected_finger(self):
        stroke = keystroke("f")
        report = summarise(
            [
                Attribution(stroke, LEFT_INDEX, True, 1.0),
                Attribution(stroke, LEFT_MIDDLE, False, 1.0),
            ]
        )

        assert report.fingers == (FingerCount(LEFT_INDEX, 2, 1),)
        assert report.attributed == 2
        assert report.correct == 1
        assert report.accuracy == pytest.approx(50.0)

    def test_unseen_presses_are_counted_separately(self):
        report = summarise([Attribution(keystroke("f"), None, False, 0.0)])

        assert report.unattributed == 1
        assert report.attributed == 0
        assert report.fingers == ()

    def test_fingers_are_listed_left_to_right(self):
        report = summarise(
            [
                Attribution(keystroke(";"), RIGHT_PINKY, True, 1.0),
                Attribution(keystroke("a"), LEFT_PINKY, True, 1.0),
                Attribution(keystroke("f"), LEFT_INDEX, True, 1.0),
            ]
        )

        assert [count.finger for count in report.fingers] == [
            LEFT_PINKY,
            LEFT_INDEX,
            RIGHT_PINKY,
        ]

    def test_a_finger_with_no_presses_is_left_out(self):
        report = summarise([Attribution(keystroke("f"), LEFT_INDEX, True, 1.0)])

        assert len(report.fingers) == 1


class TestFingerCounts:
    def test_accuracy_of_an_unused_finger_is_zero(self):
        assert FingerCount(LEFT_INDEX, 0, 0).accuracy == 0.0

    def test_accuracy_is_correct_over_presses(self):
        assert FingerCount(LEFT_INDEX, 4, 3).accuracy == pytest.approx(75.0)

    def test_weakest_ignores_fingers_with_too_few_presses(self):
        report = FingerReport(
            10,
            9,
            0,
            (FingerCount(LEFT_RING, MIN_PRESSES_FOR_ADVICE - 1, 0),),
        )

        assert report.weakest() == ()

    def test_weakest_ignores_perfect_fingers(self):
        report = FingerReport(10, 10, 0, (FingerCount(LEFT_RING, 10, 10),))

        assert report.weakest() == ()

    def test_weakest_is_ordered_by_accuracy_then_volume(self):
        low = FingerCount(LEFT_RING, 10, 1)
        mid_small = FingerCount(LEFT_PINKY, 4, 2)
        mid_large = FingerCount(RIGHT_PINKY, 20, 10)
        report = FingerReport(34, 13, 0, (mid_small, low, mid_large))

        assert report.weakest() == (low, mid_large, mid_small)

    def test_weakest_respects_the_limit(self):
        counts = tuple(
            FingerCount(finger, 10, index) for index, finger in enumerate(FINGERS)
        )
        report = FingerReport(100, 45, 0, counts)

        assert len(report.weakest(limit=2)) == 2


class TestMessages:
    def test_space_is_named_rather_than_quoted(self):
        assert describe_key(" ") == "space"

    def test_other_keys_are_quoted(self):
        assert describe_key("f") == "'f'"

    def test_a_correct_press_names_the_finger(self):
        message = feedback_message(Attribution(keystroke("f"), LEFT_INDEX, True, 1.0))

        assert message == "'f': left index"

    def test_a_wrong_press_names_both_fingers(self):
        message = feedback_message(Attribution(keystroke("y"), LEFT_INDEX, False, 1.0))

        assert message == "'y': used left index, expected right index"

    def test_a_wrong_press_lists_every_expectation(self):
        message = feedback_message(Attribution(keystroke(" "), LEFT_INDEX, False, 1.0))

        assert message == "space: used left index, expected left thumb or right thumb"

    def test_an_unseen_press_says_so(self):
        message = feedback_message(Attribution(keystroke("f"), None, False, 0.0))

        assert message == "'f': no finger seen pressing"


def reference_descent(points, timestamp):
    best = 0.0
    for later in range(len(points)):
        if points[later][0] < timestamp - 0.05:
            continue
        for earlier in range(later + 1):
            best = max(best, points[later][1] - points[earlier][1])
    return best


class TestAgainstABruteForceReference:
    @pytest.mark.parametrize("seed", range(25))
    def test_the_winner_has_the_largest_reference_descent(self, seed):
        rng = random.Random(seed)
        fingers = [LEFT_INDEX, LEFT_MIDDLE, LEFT_RING, LEFT_PINKY, LEFT_THUMB]
        frames = [
            {finger: BASE + rng.uniform(0, 1) for finger in fingers} for _ in range(8)
        ]
        snapshots = build(frames)
        stroke = keystroke("f", at=5)

        result = attribute(snapshots, stroke)
        if result.finger is None:
            return

        series = {
            finger: [
                (snapshot.timestamp, frames[index][finger])
                for index, snapshot in enumerate(snapshots)
                if stroke.timestamp - 0.12 <= snapshot.timestamp <= stroke.timestamp + 0.08
            ]
            for finger in fingers
        }
        scores = {
            finger: reference_descent(points, stroke.timestamp)
            for finger, points in series.items()
            if len(points) >= MIN_SAMPLES
        }

        assert scores[result.finger] == pytest.approx(max(scores.values()))


class TestLookaheadIsConfigurable:
    def test_a_zero_lookahead_resolves_on_the_next_frame(self):
        attributor = PressAttributor(lookahead=0.0)
        snapshots = build(press(flat(), LEFT_INDEX, 6))
        attributor.record_keystroke(moment(6), "f")

        for snapshot in snapshots[:7]:
            attributor.record_snapshot(snapshot)

        assert attributor.pending == 0

    def test_the_default_lookahead_is_used_when_unset(self):
        attributor = PressAttributor()
        attributor.record_keystroke(0.0, "f")

        attributor.record_snapshot(LandmarkSnapshot(LOOKAHEAD_SECONDS / 2, ()))
        assert attributor.pending == 1

        attributor.record_snapshot(LandmarkSnapshot(LOOKAHEAD_SECONDS, ()))
        assert attributor.pending == 0


class TestFramesThatStopBeforeTheKeystroke:
    def test_a_window_that_ends_before_the_press_attributes_to_nobody(self):
        step = 0.02
        stroke_at = START + 0.2
        frames = flat(count=4)
        for index, extensions in enumerate(frames):
            extensions[LEFT_INDEX] = BASE + index * 0.3
        snapshots = build(frames, start=stroke_at - 0.12, step=step)

        assert snapshots[-1].timestamp < stroke_at - 0.05
        assert attribute(snapshots, Keystroke(stroke_at, "f", expected_fingers("f"))).finger is None
