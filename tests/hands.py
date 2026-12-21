from fingerpunch.camera.landmarks import (
    FINGERTIP_LANDMARKS,
    LANDMARKS_PER_HAND,
    DetectedHand,
    LandmarkSnapshot,
    Point,
)
from fingerpunch.fingers.finger_map import HOME_KEYS, Digit, Finger, Hand
from fingerpunch.fingers.keyboard import KeyboardMap, KeyPosition, key_position

FRAME = 0.066
KEYBOARD = KeyboardMap((-20.0, 2.0, 15.0), (1.0, 12.0, -7.0))

LEFT_PINKY = Finger(Hand.LEFT, Digit.PINKY)
LEFT_RING = Finger(Hand.LEFT, Digit.RING)
LEFT_MIDDLE = Finger(Hand.LEFT, Digit.MIDDLE)
LEFT_INDEX = Finger(Hand.LEFT, Digit.INDEX)
LEFT_THUMB = Finger(Hand.LEFT, Digit.THUMB)
RIGHT_INDEX = Finger(Hand.RIGHT, Digit.INDEX)
RIGHT_MIDDLE = Finger(Hand.RIGHT, Digit.MIDDLE)
RIGHT_PINKY = Finger(Hand.RIGHT, Digit.PINKY)
RIGHT_THUMB = Finger(Hand.RIGHT, Digit.THUMB)

RESTING = {finger: key_position(key) for key, finger in HOME_KEYS.items()} | {
    LEFT_THUMB: KeyPosition(4.0, 3.2),
    RIGHT_THUMB: KeyPosition(6.0, 3.2),
}


def image_point(position, keyboard=KEYBOARD):
    (a, b, c), (d, e, f) = keyboard
    column, row = position.column - c, position.row - f
    scale = a * e - b * d
    return Point((column * e - b * row) / scale, (a * row - column * d) / scale, 0.0)


def a_hand(side, positions, confidence=0.9):
    points = [Point(0.5, 0.0, 0.0)] * LANDMARKS_PER_HAND
    for digit, index in FINGERTIP_LANDMARKS.items():
        points[index] = image_point(positions[Finger(side, digit)])
    return DetectedHand(side, tuple(points), confidence)


def snapshot(timestamp, moved=None, sides=tuple(Hand)):
    positions = RESTING | (moved or {})
    return LandmarkSnapshot(timestamp, tuple(a_hand(side, positions) for side in sides))


def pressing(finger, key, timestamp, count=4):
    moved = {} if finger is None else {finger: key_position(key)}
    first = timestamp - (count / 2 - 0.5) * FRAME
    return [snapshot(first + index * FRAME, moved) for index in range(count)]
