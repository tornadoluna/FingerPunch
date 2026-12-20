# FingerPunch

[![CI](https://github.com/tornadoluna/FingerPunch/actions/workflows/ci.yml/badge.svg)](https://github.com/tornadoluna/FingerPunch/actions/workflows/ci.yml)

*A camera-integrated typing practice application that will help users learn optimal finger placement for efficient typing.*

## Vision

FingerPunch will fill a niche in typing practice by combining traditional typing practice with computer vision technology to provide real-time feedback on finger placement. Unlike standard typing tutors that focus only on speed and accuracy, FingerPunch will teach users to use the optimal fingers for each key, leading to more efficient, ergonomic, and faster typing.

### Personal Motivation

As someone who developed the inefficient habit of "fingerpunching" - typing with only two fingers - I created FingerPunch to help unlearn this bad habit. Traditional typing practice focuses on speed and accuracy but doesn't address finger placement. FingerPunch will provide the targeted feedback needed to develop proper typing technique and break inefficient habits.

## Key Goals

### 1. Optimal Finger Training
- Camera Integration: Real-time finger tracking to monitor which fingers press which keys
- Finger Mapping: Learn the standard QWERTY finger placement (e.g., left pinky for A/S/Z/X)
- Correction Feedback: Visual and audio cues when using incorrect fingers
- Progress Tracking: Monitor improvement in finger accuracy over time

### 2. Comprehensive Typing Practice
- Real-time Metrics: WPM, accuracy, and efficiency calculations
- Color-coded Feedback: Visual indication of correct/incorrect typing
- Customizable Difficulty: Adjustable text length and complexity
- Session Statistics: Detailed performance analysis

### 3. Ergonomic Awareness
- Posture Guidance: Tips for proper typing posture
- Customizable Layouts: Support for different keyboard layouts
## Current Features

### Implemented
- Text Generation: Intelligent sentence generation using parts-of-speech
- Real-time Typing Interface: Color-coded feedback (green/red for correct/incorrect), including wrong keys typed in place of a space
- Live Statistics: Speed, accuracy and time above the text while you type
- Performance Metrics: WPM, accuracy, and progress tracking
- Results Display: Comprehensive statistics dialog
- Reset Functionality: "Try Again" and "New Text" options
- Text Customization: Adjustable word count (10-500 words)
- Professional UI: Modern, responsive design with dynamic resizing
- Automated Testing: 1012 pytest tests with 99% coverage, enforced in CI (see Testing & Quality below)
- Data Persistence: SQLite database for session history and progress tracking
- History Viewer: View past sessions with detailed statistics and trends
- Performance Charts: Speed and accuracy over time on separate axes, with a readout for the session under the pointer
- Advanced Analytics: MonkeyType-style statistics including personal bests, improvement metrics, and performance by text length
- Streak Tracking: Monitor daily practice streaks and build typing habits
- Session Management: Delete a session from the history when a result is not worth keeping
- Paste Protection: The typing area refuses pasted and dropped text, so a result reflects real typing
- Versioned Storage: Schema migrations tracked with `PRAGMA user_version`, so the database upgrades in place
- Error Handling: Storage failures are reported in the interface rather than crashing, and a failed save still shows your results
- Logging: Rotating log file beside the database, with unhandled exceptions recorded
- Incremental Rendering: Only the characters that changed are repainted, so keystroke cost stays flat as sample length grows
- Finger Guide: A keyboard and hands under the sample text light up the next key and the finger for it, with or without a camera
- Wrong Finger Feedback: With tracking on, a wrong finger is called out beside the guide, marked in the sample text and listed key by key in the results
- Press Attribution: After a 12-key calibration, each letter key is matched to the finger nearest to it in the camera picture and compared against the finger that should have pressed it, live during the session and summarised at the end

### In Development
- Camera Integration: OpenCV camera feed capture with MediaPipe finger processing
  - Finger Mapping: standard QWERTY touch-typing assignment, key to expected finger (done)
  - Camera capture: opt-in live preview, read on a worker thread, with device selection (done)
  - Hand landmarks: MediaPipe hand tracking with a live skeleton overlay (done)
  - Press attribution: key positions learned by calibration, with live feedback (done)
  - Per-finger history stored across sessions (not yet started)

### Future Enhancements
- Improve text generation with markov chains or GPT-3 for more natural sentences
- Adaptive Difficulty: Dynamic text complexity based on user performance
- Keyboard Layout Support: QWERTY, Dvorak, Colemak, etc.
- Accessibility Features: Screen reader support, high contrast modes
## Technology Stack
- Frontend: PySide6 (Qt6) - Modern, cross-platform GUI
- Backend: Python 3.12+ - Core application logic
- Testing: pytest + pytest-cov - Comprehensive test suite
- Data Visualization: matplotlib - Performance charts and progress tracking
- Computer Vision: OpenCV - Camera feed capture; MediaPipe - hand landmark detection
- Data Storage: SQLite - Session persistence
- Build System: Standard Python packaging
## Quick Start

### Prerequisites
```bash
Python 3.12+
```

### Installation
```bash
# Clone the repository
git clone https://github.com/tornadoluna/FingerPunch.git
cd FingerPunch

# Create and activate a virtual environment.
# Most Linux distributions refuse to install into the system interpreter (PEP 668),
# so this step is required rather than optional.
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# Install the app and its dependencies (provides the `fingerpunch` command)
pip install -e .

# ...or, to also run the tests and linter:
# pip install -e . -r requirements-dev.txt

# Run the application
fingerpunch
```

`fingerpunch` is available only while the virtual environment is active. Without
activating it, run the app with the interpreter inside the environment:

```bash
.venv/bin/fingerpunch
# or
.venv/bin/python -m fingerpunch
```

Note that `python -m fingerpunch` is the correct module form. Running
`python fingerpunch` executes the directory and will fail if the environment is
not the one the dependencies were installed into.

### Running Tests
```bash
# Run all tests
pytest

# Run with coverage report
pytest --cov=fingerpunch --cov-report=html

# Run specific test file
pytest tests/test_stats_worker.py
```
## Where Your Data Lives

Sessions are stored in a SQLite database under your platform's user data
directory, not in the working directory you launch from:

| Platform | Location |
| --- | --- |
| Linux | `~/.local/share/FingerPunch/typingStats.db` |
| macOS | `~/Library/Application Support/FingerPunch/typingStats.db` |
| Windows | `%LOCALAPPDATA%\FingerPunch\typingStats.db` |

To print the exact path on your machine:

```bash
python -c "from fingerpunch.paths import default_database_path; print(default_database_path())"
```

A rotating log file, `fingerpunch.log`, sits beside the database in the same
directory. It records startup, finished sessions, storage failures and any
unhandled exception, and rotates at 512 KB keeping three previous files.

The schema is versioned with `PRAGMA user_version` and migrated in place on
startup, so upgrading the app keeps existing history. Databases created before
versioning was introduced are detected and brought up to date automatically.

If you used the app before the database moved, copy your old `typingStats.db`
to the path above to keep your history.

## How to Use

### Basic Typing Practice
1. Launch the application
2. Pick a length beside the sample text (10-500 words)
3. Click "Start" or begin typing to start the timer
4. Type the displayed text as accurately as possible, with your speed, accuracy and time shown at the top
5. View results in the completion dialog
6. Choose "Try Again" or "New Text" to continue

### Understanding Metrics
- WPM (Words Per Minute): Typing speed
- Accuracy: Percentage of correct characters
- Efficiency: Correct keystrokes / total keystrokes
- Progress: The bar under the sample text

### Viewing Progress History
1. Click the "View History" button in the main interface
2. The tiles at the top show your totals, bests and averages
3. Switch between three tabs:
   - **Sessions**: Every session in a table, with the option to delete one
   - **Analytics**: Speed and accuracy for **All Time** or the **Last 30 Days**, and averages **By Text Length**. Point at a session to read its figures
   - **Progress**: Personal bests, your first sessions compared with your latest, streaks, and the last 14 days of practice

### Choosing a Camera
The camera is off by default and only runs while finger tracking is on. If the
wrong input is used, press **Detect** to list the cameras attached to the machine and
pick one from the dropdown. On Linux each entry is named after the hardware, so
a plugged-in webcam appears as "C505 HD Webcam" rather than an index, and the
saved camera keeps its name across restarts without needing to detect again. Elsewhere entries fall back to "Camera 0 (1280x720)". The choice is saved
and reused next time, so plugging in a webcam only needs sorting out once.

**Start Finger Tracking** turns on the camera and draws a live skeleton of your
hands over the preview. The first time, a 7.8 MB hand landmark model is
downloaded from Google's model store and cached beside the database; the
download runs in the background with progress shown, and after that it is used
offline. Tracking runs on the camera thread, not the interface thread.

**Check Positioning** samples a few seconds of tracking and says what is wrong
in words: which hand is missing, which edge your fingers are leaving, whether
detection is unsteady or the light is poor. It checks that the camera can see
your fingertips and knuckles; wrists may be outside the picture.

Detection runs only when you press the button, so no camera is opened without
you asking for it, and a device is listed only if it actually delivers a frame
rather than merely opening.

Capture resolution is selectable between 640x480, 1280x720 and 1920x1080, and
defaults to 720p. The camera is asked for MJPG rather than raw YUYV, because
USB webcams are bandwidth limited in raw mode and commonly cap at 640x480
there while offering far more in MJPG. Whatever the driver actually grants is
logged, since asking is not the same as receiving.

Some devices advertise MJPG but produce a stream libjpeg cannot decode cleanly.
The camera checks the first few frames when it opens, and falls back to the
driver's own format if they come back damaged. That fallback is limited to
640x480, because raw video at 720p can drop to 7 frames per second, which is too
slow to follow typing.

### Finger Guide
The keyboard and hands under the sample text show the next key and the finger
that should press it, and name it in words, for example **Left index finger**.
Each finger has its own colour, shared by its keys. Capitals also light up the
Shift key on the other hand. The guide needs no camera.

### Finger Feedback While You Type
1. Press **Start Finger Tracking**. The camera comes on and calibration opens by
   itself.
2. Press the 12 keys it shows, using the index finger it names for each one. It
   shows the camera picture and says when a hand is out of view.
3. Start typing. When a press used the wrong finger:
   - the finger guide says what to do instead, for example
     `Y: use your right index, not your left index`, and outlines the key and the
     finger you used in amber. The message stays for three seconds, so the next
     press does not wipe it;
   - the letter turns amber and underlined in the sample text, until you delete it
     and type it again.

A letter that is wrong altogether stays red, whichever finger typed it. It also
counts as a miss in the finger score, judged against the key the text wanted:
typing T with your left index when the text says Y tells you to use your right
index for Y. As with typing accuracy, going back and fixing a mistake does not
remove it from the score.

Calibration teaches the app where the keys sit in the camera picture. Two or
three slips are set aside, and a run that does not line up is refused rather
than used. When a key goes down, the app works out where each fingertip was at
that moment and names the one nearest to the key. When the key was right but
the finger that should have been used is almost as close as the nearest one, or
no finger is close to the key, it says it could not tell. Those presses are
reported as "Presses Not Seen" rather than scored as mistakes.

If you cancel, tracking stays on and **Calibrate Keys** opens it again. Use the
same button whenever the camera, keyboard or laptop moves. The calibration
is forgotten when the app closes, and when the camera or resolution changes.

Only letters and `;` `,` `.` `/` are judged. The space bar is not, because
thumbs rest on it whether or not they pressed it. The method has been checked
against recordings of one person typing at one desk, so treat the feedback as a
guide.

The end-of-session dialog adds a **Correct Finger** percentage, names the
fingers worth practising, ranked by the share of their keys that another finger
pressed, and lists the keys you most often pressed with the wrong finger. Nothing from the camera is written to disk: the database records typing
results only, never frames or landmarks.

### Practice Drills (Future)
- Targeted exercises for the fingers you get wrong most often
## Project Structure
```
FingerPunch/
├── fingerpunch/                  # Application package
│   ├── __main__.py               # Entry point
│   ├── stats.py                  # Statistics and keystroke tracking
│   ├── text_generator.py         # Sentence generation
│   ├── paths.py                  # User data directory resolution
│   ├── text_diff.py              # Changed-range calculation shared by stats and UI
│   ├── finger_map.py             # QWERTY key to expected touch-typing finger
│   ├── camera/                   # Camera capture, off the UI thread
│   │   ├── source.py             # FrameSource protocol and the OpenCV camera
│   │   ├── devices.py            # Device detection and the remembered choice
│   │   ├── model.py              # Hand landmark model download and caching
│   │   ├── landmarks.py          # Landmark types and result conversion
│   │   ├── detector.py           # MediaPipe adapter behind a Protocol
│   │   ├── overlay.py            # Hand skeleton drawing
│   │   ├── positioning.py        # Camera positioning assessment
│   │   ├── keyboard.py           # Key positions learned from calibration
│   │   ├── attribution.py        # Keystroke to finger matching
│   │   ├── worker.py             # Frame grabbing thread and its lifecycle
│   │   └── image.py              # Frame to QImage conversion
│   ├── logging_config.py         # Log file setup and exception hook
│   ├── data_manager.py           # SQLite session persistence and migrations
│   └── ui/                       # Qt presentation layer
│       ├── main_window.py        # Main practice window
│       ├── results_dialog.py     # End-of-session results
│       ├── history_dialog.py     # History, analytics, progress
│       ├── camera_panel.py       # Camera toggle, preview and status
│       ├── charts.py             # Chart drawing shared by the dialogs
│       ├── activity_strip.py     # Sessions per day over two weeks
│       ├── finger_guide.py       # Next key, its finger and press feedback
│       ├── calibration_dialog.py # Prompted key presses for calibration
│       ├── widgets.py            # Typing input, cards, tiles and shared dialogs
│       └── styles.py             # Shared dark-theme design system
├── tests/                        # Test suite
│   ├── conftest.py               # Shared Qt and window fixtures
│   ├── test_stats_worker.py      # Keystroke, accuracy and sampling
│   ├── test_data_manager.py      # SQLite persistence and migrations
│   ├── test_paths.py             # Data directory resolution
│   ├── test_text_diff.py         # Changed-range calculation
│   ├── test_finger_map.py        # Key to finger assignment
│   ├── test_camera_source.py     # Camera opening, reading and release
│   ├── test_camera_devices.py    # Device detection and persistence
│   ├── test_camera_worker.py     # Grab loop and thread lifecycle
│   ├── test_camera_panel.py      # Preview, toggle and failure reporting
│   ├── test_camera_model.py      # Model download, checksum and failures
│   ├── test_landmarks.py         # Landmark conversion and fingertips
│   ├── test_detector.py          # MediaPipe adapter behaviour
│   ├── test_overlay.py           # Skeleton topology and drawing
│   ├── test_positioning.py       # Positioning assessment
│   ├── test_keyboard.py          # Key positions and calibration fitting
│   ├── test_attribution.py       # Press attribution and per-finger tallies
│   ├── test_finger_guide.py     # Guide drawing, prompts and press feedback
│   ├── test_calibration_dialog.py # Calibration prompts and outcomes
│   ├── hands.py                  # Synthetic hands shared by the camera tests
│   ├── test_stats_incremental.py # Incremental counting vs brute force
│   ├── test_logging_config.py    # Logging setup and exception hook
│   ├── test_error_handling.py    # Storage failure boundaries
│   ├── test_main_entry.py        # Startup and startup failure
│   ├── test_main_window.py       # Session lifecycle and rendering
│   ├── test_results_dialog.py    # End-of-session results
│   ├── test_history_dialog.py    # History table, charts, deletion
│   ├── test_charts.py            # Chart contents, ranges and hover
│   ├── test_activity_strip.py    # Sessions per day
│   ├── test_typing_input.py      # Paste protection
│   ├── test_widgets.py           # Message and confirmation dialogs
│   ├── test_text_generator.py    # Text generation
│   └── README.md                 # Test documentation
├── .github/workflows/ci.yml      # Lint, test and coverage gate
├── pyproject.toml                # Packaging, entry point, lint config
├── requirements.txt              # Runtime dependencies
├── requirements-dev.txt          # Dev dependencies (test/lint tooling)
├── pytest.ini                    # Test configuration
└── README.md                     # This file
```

## Testing & Quality

### Test Coverage
- fingerpunch/camera/attribution.py: 100%
- fingerpunch/camera/devices.py: 100%
- fingerpunch/camera/image.py: 100%
- fingerpunch/camera/keyboard.py: 100%
- fingerpunch/camera/landmarks.py: 100%
- fingerpunch/camera/overlay.py: 100%
- fingerpunch/camera/positioning.py: 100%
- fingerpunch/camera/worker.py: 100%
- fingerpunch/finger_map.py: 100%
- fingerpunch/logging_config.py: 100%
- fingerpunch/paths.py: 100%
- fingerpunch/text_diff.py: 100%
- fingerpunch/ui/activity_strip.py: 100%
- fingerpunch/ui/calibration_dialog.py: 100%
- fingerpunch/ui/finger_guide.py: 100%
- fingerpunch/ui/history_dialog.py: 100%
- fingerpunch/ui/main_window.py: 100%
- fingerpunch/ui/results_dialog.py: 100%
- fingerpunch/ui/widgets.py: 100%
- fingerpunch/camera/source.py: 99%
- fingerpunch/data_manager.py: 99%
- fingerpunch/stats.py: 99%
- fingerpunch/ui/camera_panel.py: 99%
- fingerpunch/ui/charts.py: 99%
- fingerpunch/camera/detector.py: 97%
- fingerpunch/__main__.py: 96%
- fingerpunch/ui/styles.py: 96%
- fingerpunch/text_generator.py: 95%
- fingerpunch/camera/model.py: 88%
- Overall: 99% across 1012 automated tests

CI fails if overall coverage drops below 90%. Qt tests run against a real
widget on the offscreen platform rather than against mocks, so they exercise
the same signal wiring the running application uses.

### Running Tests
```bash
# All tests
pytest

# With coverage
pytest --cov=fingerpunch --cov-report=html

# Specific module
pytest tests/test_stats_worker.py -v

# Lint
ruff check .
```

## Development Roadmap

### Phase 1: Core Functionality
- [x] Basic typing interface
- [x] Real-time metrics
- [x] Text generation
- [x] Results display
- [x] Comprehensive testing

### Phase 2: Data Persistence
- [x] SQLite database integration
- [x] Session history storage
- [x] Progress visualization
- [ ] User profiles

### Phase 3: Camera Integration
- [x] OpenCV setup
- [x] MediaPipe finger tracking
- [x] Real-time finger to keystroke mapping
- [x] Finger placement feedback
- [ ] Per-finger accuracy stored across sessions

### Phase 4: Advanced Features
- [ ] Adaptive difficulty
- [ ] Multi-language support
- [ ] Performance analytics

## Performance Metrics

### Current Benchmarks
- Startup Time: < 2 seconds
- Real-time Updates: On every key press
- Memory Usage: ~50MB
- Test Execution: about 30 seconds for the full suite

### Accuracy Metrics
- Keystroke Counting: 100% accurate (including backspace)
- WPM Calculation: Standard 5-character word formula
- Accuracy Tracking: Character-level precision

## Privacy & Security

- No Data Collection: All practice data stored locally
- Camera Usage: Optional, off by default, and only for finger tracking
- No Video Retained: Frames and hand landmarks stay in memory for the fraction
  of a second they are needed; nothing from the camera is written to disk
- Local Storage: SQLite database for session history
- No External Dependencies: Self-contained application

## License

This project is licensed under the GNU Lesser General Public License v3.0 (LGPLv3) - see the LICENSE file for details.

## Acknowledgments

- PySide6: Modern Qt6 bindings for Python
- pytest: Comprehensive testing framework
- OpenCV: Computer vision library for camera feed capture
- MediaPipe: Computer vision library for finger processing
- Qt Framework: Professional GUI toolkit

## Support

- Issues: GitHub Issues (https://github.com/tornadoluna/FingerPunch/issues)
- Discussions: GitHub Discussions (https://github.com/tornadoluna/FingerPunch/discussions)
- Documentation: See tests/README.md for testing details

## Mission Statement

To help typists of all levels improve their typing technique by providing real-time feedback on finger placement.

---

Ready to improve your typing technique? Start practicing with FingerPunch today!
