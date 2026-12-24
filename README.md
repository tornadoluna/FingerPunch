# FingerPunch

[![CI](https://github.com/tornadoluna/FingerPunch/actions/workflows/ci.yml/badge.svg)](https://github.com/tornadoluna/FingerPunch/actions/workflows/ci.yml)

A desktop typing tutor that watches your hands through a webcam and tells you when you pressed a key with the wrong finger.

I type with two fingers. Typing tutors measure speed and accuracy, but none of them notice *which* finger hit the key, which is exactly the habit I need to break. FingerPunch shows the finger each key needs and uses computer vision to check that you used it.

## Features

- **Finger guide**: a keyboard and two hands under the text highlight the next key and name the finger for it ("Left index finger"), including Shift for capitals. No camera needed.
- **Wrong finger feedback**: with tracking on, each letter is matched to the fingertip that pressed it. A wrong finger gets a message ("Y: use your right index, not your left index"), an amber mark in the text, and a per-key breakdown in the results.
- **Colors for everyone**: finger colors are tested for contrast and stay distinct for the common kinds of colorblindness. A colorblind mode in Settings raises contrast and puts a finger letter (P, R, M, I, T) on every key.
- **One-click tracking**: one button turns on the camera and runs a short 12-key calibration that learns where the keyboard sits in the picture.
- **Live stats and history**: speed, accuracy and time while you type. Past sessions show trends, personal bests, results by text length and a practice streak.

## How it works

- **Capture** runs on a worker thread (OpenCV) so the UI never waits on the camera. MediaPipe finds 21 landmarks per hand in each frame.
- **Calibration** fits an affine transform from the key presses to their positions in the camera picture, sets aside a few slips, and refuses a fit that doesn't line up.
- **Attribution** takes the fingertip positions at the moment of each keystroke and picks the one nearest the key. When the correct finger is almost as close as the nearest one, or no finger is near the key, the press is reported as "not seen" rather than guessed.
- **Practice text** comes from a small grammar. Words are tagged so that verbs only take subjects and objects that fit (people read letters, dogs chase buses), verbs agree with their subjects, and sentences vary in shape. Every passage hits the chosen word count exactly and uses only keys the finger guide can name. One or two spaces after each period is a toggle, and switching it re-spaces the passage you have.
- **Scoring** judges each press against the key the text asked for, so fixing a typo doesn't erase the mistake from either accuracy or the finger score.
- **Storage** is SQLite with versioned schema migrations, so history survives upgrades.

## Project layout

```
fingerpunch/
├── practice/   sentence grammar and vocabulary, live speed and accuracy
├── fingers/    which finger each key needs, calibration, and which finger pressed it
├── camera/     webcam capture and hand tracking on a worker thread
├── storage/    session history in SQLite, with migrations
└── ui/         windows, dialogs and widgets; start at main_window.py
tests/          the same folders as the package
```

## Tech stack

Python 3.12 · PySide6 (Qt 6) · OpenCV · MediaPipe · matplotlib · SQLite · pytest · ruff · GitHub Actions

## Getting started

```bash
git clone https://github.com/tornadoluna/FingerPunch.git
cd FingerPunch
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e .
fingerpunch                        # or: python -m fingerpunch
```

The first time tracking is turned on, the app downloads the MediaPipe hand model (7.8 MB), verifies its SHA-256 checksum and caches it for offline use.

## Testing

```bash
pip install -r requirements-dev.txt
pytest --cov=fingerpunch
ruff check .
```

The suite has 1012 tests at 99% line coverage. CI runs it on every pull request and fails if coverage drops below 90%. Qt tests drive real widgets on the offscreen platform, and camera tests use synthetic hands, so they never open a device or touch the network.

## Privacy

The camera is off by default and runs only while finger tracking is on. Frames and hand landmarks stay in memory and are never written to disk. Typing results are kept in a local SQLite database in your user data folder (`~/.local/share/FingerPunch/` on Linux).

## Roadmap

- Per-finger accuracy tracked across sessions
- Drills aimed at the fingers you get wrong most
- Other keyboard layouts (Dvorak, Colemak)

## License

[LGPL-3.0](LICENSE)
