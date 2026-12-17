# apps-exam-screens

A Claude Code skill that turns screen recordings of a mobile app into a clean,
named set of screenshots: it cuts the video into distinct screens, removes
duplicates, groups them by user journey, redacts personal data and lays
everything out with an index that points back to the source timecode.

Built for UX teardowns, where the raw material is a ten-minute screen recording
and what you actually need is forty labelled screens. It can also measure
time on screen: how long a loader ran, what flashed by for a quarter of a
second, how long the user waited before anything happened.

**Version 1.4.0** · [Changelog](CHANGELOG.md) ·
[Releases](https://github.com/pavel-module/module-claude-skills/releases?q=apps-exam-screens)

## Install

Clone the repository and symlink this skill into your Claude Code skills folder:

```bash
git clone https://github.com/pavel-module/module-claude-skills.git
ln -s "$PWD/module-claude-skills/apps-exam-screens" ~/.claude/skills/apps-exam-screens
```

`~/.claude/skills/` makes it available in every project; `<project>/.claude/skills/`
scopes it to one. Claude Code picks the skill up on the next session.

A symlink keeps one copy on the machine, so `git pull` updates every project at
once. To stay on a specific version, check out its tag in the clone:

```bash
git checkout apps-exam-screens-v1.0.0
```

Copying the folder instead of symlinking works too, but copies drift.

## Requirements

| What | Why | Install |
|---|---|---|
| ffmpeg + ffprobe | frame extraction | `brew install ffmpeg` · `apt install ffmpeg` · `winget install ffmpeg` |
| Python 3.8+ | the scripts | usually already there |
| Pillow | grid, previews, redaction | `python3 -m pip install Pillow` |
| OCR: Xcode Command Line Tools (macOS) or tesseract | `check_pii.py` only | `xcode-select --install` · `brew install tesseract` · `apt install tesseract-ocr` |

Nothing else — no numpy, no OpenCV, no ImageMagick. The scripts check their
dependencies on start and name what is missing.

Works on macOS, Linux and Windows. The font used for grid labels is looked up in
the system font paths of all three, falling back to Pillow's built-in font.

## Use

Create a folder for the teardown, drop the recordings into `assets/`, and ask
Claude to break them down:

```
exams/01-appname/
└── assets/
    ├── ScreenRecording_1.mp4
    └── ScreenRecording_2.mp4
```

Claude then follows the procedure in `SKILL.md`: extracts the frames, reviews
them, groups them by scenario, redacts personal data and lays the result out in
`screens/` next to an `index.md` giving the source file and timecode of every
screen.

```
exams/01-appname/screens/
├── 01-AppName-AppStore-Listing.png
├── 02-AppName-Launch-Splash.png
├── 03-AppName-SignIn-Empty.png
├── ...
└── index.md
```

The scripts also run standalone, without Claude — each has `--help`.

## How the extraction works

Not "a frame every N seconds" and not scene detection: both produce piles of
frames caught mid-animation. The script samples the video in grayscale and looks
for *settled runs* — stretches where the picture stops changing for longer than
half a second, meaning the transition has finished. One frame is taken from each
run, then duplicates are dropped within and across recordings. The status bar
and home indicator are excluded from the comparison, otherwise every passing
minute on the clock would count as a new screen.

On a 1260×2736 recording this yields ~90 candidate screens from 11 minutes of
video in about 25 seconds of analysis.

## How timing works

Extraction keeps screens that held still, which is exactly what loses a toast,
a spinner or a button disabled while a quote loads. `timeline.py` keeps
everything: it splits each recording into still and moving segments with start
and duration, lays a chosen window out as a contact sheet labelled with timings,
and can pull any frame from it into the screen set. Precision is one sample,
0.25 s by default.

## How redaction works

There is deliberately no face or text auto-detection. A detector that finds the
face but misses the MRZ on the back of an ID is worse than useless, because it
feels like it worked. Instead the skill gives the agent a coordinate grid to
read zones off, a zoom to mark up individual fields inside a document, and an
outline preview to verify the aim before anything is painted over.

The rule it follows: redact the value, keep the interface. Field labels, the
document type, the header and the layout stay readable, because that is what
makes the screenshot worth keeping.

Originals are stashed in `.work/originals/`, so redaction is idempotent and
reversible with `--restore`.

What the grid does not protect against is the eye that skips a line. So after
redaction `check_pii.py` reads every screen and clip back with OCR — Vision on
macOS, tesseract elsewhere — and reports what should not be there: emails,
crypto addresses and hashes, full or truncated, phone and card numbers, IBANs,
MRZ lines, and the names it is given. It redacts nothing; it suggests a zone
around the matched words for the agent to preview. It checks screens already
marked as redacted too, because that is where a missed zone hides.

Clips are cut from stretches without personal data. A value that stays put for
the whole clip — a list row with an address — can be pixelated with a zone in
`clips/redact.tsv`, which every re-cut applies again.

## Files

| File | What it does |
|---|---|
| `SKILL.md` | the procedure and the rules: what to discard, how to name, what to redact |
| `scripts/extract_frames.py` | video → unique screen frames |
| `scripts/rename_screens.py` | selected frames → `screens/` + `index.md` |
| `scripts/redact_screens.py` | coordinate grid, zone preview, redaction |
| `scripts/timeline.py` | still and moving segments with durations, timing sheets, extra frames |
| `scripts/cut_clips.py` | short real-speed clips of transitions → `clips/` + `index.md`; static zones from `clips/redact.tsv` |
| `scripts/check_pii.py` | OCR over screens and clips: personal data that redaction missed |
| `scripts/ocr_vision.swift` | the macOS Vision helper `check_pii.py` compiles once |
