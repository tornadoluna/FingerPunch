from __future__ import annotations

import logging
from typing import NamedTuple

from fingerpunch.fingers.finger_map import Digit
from fingerpunch.storage.data_manager import DataManager, StorageError

logger = logging.getLogger(__name__)

PALETTE_SETTING = "palette"

FINGER_LETTERS: dict[Digit, str] = {
    Digit.PINKY: "P",
    Digit.RING: "R",
    Digit.MIDDLE: "M",
    Digit.INDEX: "I",
    Digit.THUMB: "T",
}


class Palette(NamedTuple):
    key: str
    name: str
    description: str
    fingers: dict[Digit, str]
    correct: str
    incorrect: str
    incorrect_background: str
    markers: bool
    dim_strength: float


STANDARD = Palette(
    key="standard",
    name="Standard",
    description=(
        "Finger colors chosen to stay distinct for red-green and blue-yellow colorblindness."
    ),
    fingers={
        Digit.PINKY: "#c772f1",
        Digit.RING: "#e8aa34",
        Digit.MIDDLE: "#94cbfc",
        Digit.INDEX: "#2d9b9c",
        Digit.THUMB: "#a1a1aa",
    },
    correct="#b0fd80",
    incorrect="#f25063",
    incorrect_background="#381519",
    markers=False,
    dim_strength=0.45,
)

COLORBLIND = Palette(
    key="colorblind",
    name="Colorblind",
    description=(
        "Higher contrast colors, cyan for correct letters and orange for mistakes, and a finger"
        " letter (P, R, M, I, T) on every key so nothing depends on color alone."
    ),
    fingers={
        Digit.PINKY: "#c1a3ef",
        Digit.RING: "#69bea9",
        Digit.MIDDLE: "#fddab6",
        Digit.INDEX: "#9fea4a",
        Digit.THUMB: "#d4d4d8",
    },
    correct="#69fefe",
    incorrect="#f3945e",
    incorrect_background="#4a2a14",
    markers=True,
    dim_strength=0.4,
)

PALETTES: tuple[Palette, ...] = (STANDARD, COLORBLIND)


def palette_named(key: object) -> Palette:
    return next((palette for palette in PALETTES if palette.key == key), STANDARD)


def saved_palette(settings: DataManager) -> Palette:
    try:
        return palette_named(settings.get_setting(PALETTE_SETTING, STANDARD.key))
    except StorageError:
        logger.exception("Could not read the color palette")
        return STANDARD


def remember_palette(settings: DataManager, palette: Palette) -> None:
    try:
        settings.save_setting(PALETTE_SETTING, palette.key)
    except StorageError:
        logger.exception("Could not save the color palette")
