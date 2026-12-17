# Changelog

All notable changes to the **apps-exam-screens** skill.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versioning follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html),
read for a skill as:

- **MAJOR** — the procedure or a file layout changes in a way that breaks
  existing exam folders, mapping files or screen names;
- **MINOR** — a new capability, a new flag, a new rule in `SKILL.md`;
- **PATCH** — fixes and wording that change no behaviour.

## [Unreleased]

## [1.4.0] — 2026-12-17

### Added

- `check_pii.py` — reads every screen, and with `--clips` every clip at two
  frames a second, back with OCR and reports personal data that redaction
  missed: emails, crypto addresses and hashes (full and truncated), phone and
  card numbers, IBANs, MRZ lines, and the names passed with `--name` or kept in
  `~/.config/apps-exam-screens/names.txt`. Each hit comes with a suggested zone
  in `redact.tsv` format around the matched words; known public values go into
  `.work/pii-allow.txt`. Changes nothing; exits 1 when anything is found.
  OCR is macOS Vision through `ocr_vision.swift`, compiled once and cached,
  or the `tesseract` CLI.
- `cut_clips.py` pixelates static zones listed in `clips/redact.tsv`, on the
  first cut and on every `--rebuild`, so a re-cut cannot bring a redacted value
  back.
- `SKILL.md`, step *5a. Check what redaction missed*, and the clip rule for
  values that stay put.

## [1.3.0] — 2026-12-16

### Added

- `cut_clips.py` — cuts short clips out of the recordings for findings a still
  cannot show: a number that changes after the screen opens, a sheet that
  slides in before the button, a wait that runs long. Takes a TSV of
  recording, window, scenario and state; writes `clips/cNN-App-Scenario-State.mp4`
  (H.264, no sound, 720 px, 30 fps, real speed), a poster from the last frame,
  and a row in `clips/index.md` with the source and window. `--rebuild N|all`
  re-cuts from the index. Refuses windows over 30 s; no redaction — clips are
  cut from stretches without personal data.
- `SKILL.md`, section *Clips*: when a clip beats a pair of stills, how long,
  why never to change the speed, and how to check every frame for personal data.

## [1.2.0] — 2026-12-14

### Added

- `timeline.py` — measures time on screen. `--scan` splits every recording into
  still and moving segments with start and duration, on the same grid
  `extract_frames.py` uses; `--sheet` lays one window of a recording out as a
  contact sheet labelled with timings; `--grab` adds a frame at a given time to
  the manifest under an `f9…` id, so `rename_screens.py` lays it out like any
  other. Catches what extraction cannot: states shorter than `--min-stable`,
  screens dropped as near-duplicates, and how long a wait actually lasted.
- `SKILL.md`, section *Measuring time on screen*: how to pick a window, where a
  wait starts and ends, what precision to quote, and what not to measure from a
  recording at all. Step 1 now says what extraction misses; the report lists
  measurements with recording and timecode.

## [1.1.0] — 2026-11-25

### Added

- Step 7, *Hand off to the project*: after the screens are laid out, follow
  whatever the project's `CLAUDE.md` says should happen when screens change —
  for example, refreshing a checklist of captured scenarios — in the same run,
  and name what was updated in the report.

## [1.0.0] — 2026-10-14

First public release. Takes a folder of screen recordings and returns a named,
deduplicated, PII-redacted set of screenshots.

### Added

- `extract_frames.py` — splits recordings into distinct screens by finding
  *settled runs* (stretches where the picture stops changing for longer than
  `--min-stable`), rather than sampling at a fixed interval or using scene
  detection, both of which return piles of mid-animation frames. Drops
  duplicates within and across recordings. The status bar and home indicator are
  excluded from frame comparison, so a passing minute on the clock does not
  count as a new screen. Tunable through `--fps`, `--min-stable`, `--eps-stable`
  and `--eps-dup`, with `--dry-run` to estimate the screen count first.
- `rename_screens.py` — lays selected frames out as
  `XX-AppName-ScenarioName-State.png` from a TSV mapping file, with numbering
  that continues across recordings and runs, and writes `index.md` recording the
  source file and timecode of every screen.
- `redact_screens.py` — redaction of personal data in three modes (`pixelate`,
  `blur`, `fill`), set per row or per zone. `--grid` draws a percentage grid over
  a screen to read zone coordinates off; `--zoom` enlarges a region so
  individual fields inside a document can be marked up; `--preview` outlines the
  zones over the frame so the aim can be checked before anything is painted
  over. Originals are stashed in `.work/originals/`, making redaction idempotent
  and reversible through `--restore`.
- `SKILL.md` — the procedure Claude follows, including what to discard and what
  to keep when reviewing frames, scenario naming rules, and the redaction
  principle: redact the value, keep the interface.

### Notes

- Dependencies are deliberately minimal: ffmpeg and Pillow, nothing else.
- Redaction is manual by design. A detector that finds the face but misses the
  MRZ on the back of an ID is worse than no detector, because it feels like it
  worked.

[Unreleased]: https://github.com/pavel-module/module-claude-skills/compare/apps-exam-screens-v1.4.0...HEAD
[1.4.0]: https://github.com/pavel-module/module-claude-skills/compare/apps-exam-screens-v1.3.0...apps-exam-screens-v1.4.0
[1.3.0]: https://github.com/pavel-module/module-claude-skills/compare/apps-exam-screens-v1.2.0...apps-exam-screens-v1.3.0
[1.2.0]: https://github.com/pavel-module/module-claude-skills/compare/apps-exam-screens-v1.1.0...apps-exam-screens-v1.2.0
[1.1.0]: https://github.com/pavel-module/module-claude-skills/compare/apps-exam-screens-v1.0.0...apps-exam-screens-v1.1.0
[1.0.0]: https://github.com/pavel-module/module-claude-skills/releases/tag/apps-exam-screens-v1.0.0
