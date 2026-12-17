---
name: apps-exam-screens
description: Turns screen recordings of a mobile app into individual screenshots, removes duplicates, groups them by scenario, redacts personal data and lays them out in screens/ named XX-AppName-ScenarioName-State. Use when asked to break down screen recordings, pull screens out of a video, cut screenshots for an app teardown, when new recordings are dropped into an assets/ folder, or when asked how long a screen, a loader or an operation took in a recording, or to cut a short clip of a transition for a finding a still cannot show, or to check screens and clips for personal data that redaction missed.
---

# Screen recordings into screens

Version 1.4.0 — see `CHANGELOG.md` for what changed.

## Input and output

An exam folder is any folder with an `assets/` directory of recordings inside it.

```
<exam>/
├── assets/        ← screen recordings, provided by the user, never modify
├── .work/         ← scratch: frames/, thumbs/, grid/, preview/, originals/,
│                    timeline/, manifest.json, map.tsv, redact.tsv
│                    (keep out of git)
├── screens/       ← result: XX-AppName-ScenarioName-State.png + index.md
└── clips/         ← optional: cNN-AppName-ScenarioName-State.mp4 + .jpg + index.md
```

Requires `ffmpeg` in PATH and Python 3.8+ with Pillow. The scripts say what is missing.

## Procedure

Two shell variables used throughout — set them once:

```bash
S=~/.claude/skills/apps-exam-screens/scripts    # where this skill lives
E=path/to/exams/NN-appname                      # the exam folder
```

### 1. Extract frames

```bash
python3 $S/extract_frames.py $E
```

The script samples each recording, catches "settled" frames (the screen holds
still for ≥0.5 s, so the animation has finished), drops duplicates within and
across recordings, extracts them at full resolution into `.work/frames/`, writes
small previews into `.work/thumbs/` and a `.work/manifest.json`.

Knobs, when the result is off:

| Flag | Default | When to turn it |
|---|---|---|
| `--min-stable` | 0.5 | too many mid-animation frames → raise to 0.8–1.0 |
| `--eps-dup` | 0.012 | similar screens got lost → lower to 0.006; too many duplicates → raise to 0.02 |
| `--eps-stable` | 0.004 | scrolling is cut into many fragments → raise |
| `--fps` | 4 | fast taps are missed → raise to 6–8 (slower) |
| `--dry-run` | — | estimate the screen count without extracting frames |

Ten minutes of video takes roughly 1.5–2 minutes.

What this step cannot catch: a state that held still for less than
`--min-stable` (a toast, a spinner, a disabled button while a quote loads) and
a screen that differs from one already kept only in a small area (the same
balance screen with the numbers hidden). If the teardown needs either, or needs
to know how long something took, see *Measuring time on screen* below.

### 2. Review and select

Look at **`.work/thumbs/*.jpg`**, not the full-resolution frames — context is
cheaper. Read them in batches of 10–15, in id order (which is chronological).

Discard:
- duplicates the script missed: the only difference is the clock, a progress bar
  or a slight scroll offset;
- scrolling through a long document (terms, privacy notice) — one frame of the
  beginning is enough, the other 5–10 frames of the same text are noise;
- blurred frames caught mid-transition or mid-sheet;
- OS screens that are beside the point: home screen, Control Centre, the mail
  app, blank white frames between apps;
- a second splash screen on a later launch when one is already kept;
- a frame with the keyboard up when the same screen without it exists and
  nothing new is visible.

Keep:
- states of one screen: empty / typing / filled / loading / error / success —
  these are different screens and the whole point of the exercise;
- system prompts the app itself triggers (camera, notifications, Face ID, ATT) —
  part of onboarding and a subject of the teardown;
- web views with legal documents and third-party SDKs (Sumsub, Zendesk) — they
  show where the app falls out of its own design;
- transactional emails and support chats if they ended up in the recording.

**Personal data.** Recordings almost always contain an ID document, a selfie, a
phone number, an address, a full name, an email. Do not discard those frames —
they are needed for the teardown — but flag them with `PII` in the fourth column
of the map so they never reach a publication unredacted.

### 3. Mapping file

Write a TSV to `.work/map.tsv`; row order is numbering order. Group by scenario:
the whole onboarding step by step, then the whole KYC flow, and so on — in the
order of the user journey, not the order of recording.

```
f0003	Onboarding	Welcome
f0005	Onboarding	PhoneInput
f0008	Onboarding	OtpSent
f0011	Kyc	DocumentReview	PII
f0014	Kyc
```

Columns: `frame id`, `Scenario`, `State` (optional), `Flag` (optional, currently
only `PII` is used).

Naming rules:
- `XX` — a running number per app that **never resets** between recordings or
  runs. The script continues from the highest number already in `screens/`.
- `AppName` — PascalCase, spelled the way the brand spells it: `Mercuryo`,
  `Revolut`, `AtlanticMoney`.
- `ScenarioName` — PascalCase, 1–3 words, a user journey rather than a UI
  element: `Onboarding`, `KycVerification`, `BuyCrypto`, `Withdraw`, `Settings`.
  One journey, one name — do not breed synonyms (`SignUp` next to `Registration`).
- `State` — optional tail: a state or a step id. `Empty`, `Filled`, `Error`,
  `Loading`, `Success`, `Step2`, `PhoneInput`.

### 4. Lay out

```bash
python3 $S/rename_screens.py $E --app Mercuryo --map $E/.work/map.tsv
```

Copies the frames into `screens/` under their final names and appends to
`screens/index.md` — a table of number, file, scenario, state, source recording
and timecode, so you can always go back to the video. `--reset` wipes `screens/`
and starts from 01.

### 5. Redact personal data

Every frame flagged `PII` goes through redaction — `screens/` must hold clean
files, because those are the ones that reach git and publications.

**The governing principle: redact the value, not the interface.** The screen is
teardown material, so field labels (`Email`, `City`, `Date of birth`), the
document header and type (`TEMPORARY RESIDENCE AND WORK PERMIT`, `DRIVING
LICENCE`), the coat of arms, item numbers, currencies, amounts and list
structure all stay visible. Blanking a whole document is a failure: such a frame
no longer shows what the app was asking for.

Redact:
- photos and faces, full name, date and place of birth, signature;
- document number, personal id number, the MRZ (it repeats everything else);
- **issue and expiry dates** — a date plus an issuing authority identifies the
  holder as well as a number does;
- **name, address and tax numbers of an employer** or any legal entity tied to
  the holder — on residence and work permits that points straight at a person;
- phone number, address, card number, email, other people's names and the
  subject lines of their emails.

When in doubt, redact. A document on the frame must read as *a type of
document*, not as *somebody's document*.

The loop is four steps and the third is not optional:

```bash
# 1. grid across the whole screen
python3 $S/redact_screens.py $E --grid 12 25 48
# 2. for small fields: the same grid enlarged inside a region
#    (percentages still refer to the whole screen)
python3 $S/redact_screens.py $E --grid 25 --zoom 22,30,54,21
# 3. zone outlines over the frame: verify the aim BEFORE redacting
python3 $S/redact_screens.py $E --map $E/.work/redact.tsv --preview --zoom 22,30,54,21
# 4. redact
python3 $S/redact_screens.py $E --map $E/.work/redact.tsv
```

Step 3 is mandatory. Coordinates read off the grid by eye miss by 2–4% on a
regular basis — especially horizontally on documents, where text starts further
left than it looks. On a redacted frame that miss is invisible: everything looks
covered while half a surname sticks out. Two or three `--preview` rounds are
normal and cheap.

Format of `.work/redact.tsv`:

```
12	2,18.3,45,2.4;19,34,76,8.5,blur
25	27,36.3,14,12.3;45,38.3,18,2.4;52.5,43.6,11.5,2.3
```

A zone is `x,y,w,h` in percent of the frame, several separated by `;`. Modes:
`pixelate` (default — a coarse mosaic that destroys the information), `blur`
(tidier over large areas), `fill` — a flat patch in the region's average colour.
A mode can be set for a whole row in the third column or per zone as a fifth
value. One screen, one row.

Originals are kept in `.work/originals/` and redaction always starts from the
clean frame, so fixing coordinates and running again never stacks mosaic on
mosaic. `--restore 25` or `--restore all` brings the originals back.

When fields are many and tightly packed — a driving licence, which has no field
labels at all — covering the whole block with one zone is more honest than
chasing every line: the header, the coat of arms and the item numbers stay
visible, and that is the structure of the document.

### 5a. Check what redaction missed

Eyes on a grid miss small text: an email under a screen title, a first name
in a support chat, a truncated wallet address in a list row ("Received from
0x3b2E…9c41"), half a phone number running off the edge, an issuing office in
the corner of a document. Before anything is published, read every screen
back with OCR:

```bash
python3 $S/check_pii.py $E --clips --name "Jane" --name "Doe" --name jdoe
```

It reports emails, crypto addresses and hashes (full and truncated), phone
numbers, card numbers, IBANs, MRZ lines and the names you pass, each with a
suggested zone in `redact.tsv` format around the matched words only. It checks
every screen, the ones already redacted too — a redacted screen with a hit is
a zone that missed. Exit status 1 when anything is found.

- **Names are not guessable.** Pass the account holder's first and last name,
  handle and email local part with `--name`, or keep them one per line in
  `~/.config/apps-exam-screens/names.txt`, outside any repository. Never write
  them into the exam folder.
- **Known public values** — a provider's support address, a public contract,
  a demo account in someone's marketing art — go into `.work/pii-allow.txt`,
  one regular expression per line, with a comment saying why.
- **A hit is fixed like any miss:** add the suggested zone to the screen's row
  in `.work/redact.tsv` (one screen, one row — keep the zones already there),
  `--preview`, redact, run the check again until it is clean.
- **OCR does not judge documents.** It catches the MRZ, not an issuing office,
  an occupation or a date: on documents the grid and your eyes stay the check.
- On macOS it uses Vision through a small Swift helper, compiled once with
  `swiftc` (Xcode Command Line Tools); elsewhere the `tesseract` CLI.

### 6. Report

How many screens, which scenarios they fall into, what was discarded and why,
how many megabytes `screens/` weighs, how many frames carried personal data and
what was redacted on them, and what `check_pii.py` found after redaction. If anything was measured, list each measurement
with its recording and timecode, so it can be checked against the video.

### 7. Hand off to the project

New screens usually mean something else in the project is now out of date — a
checklist of what has been captured, a coverage table, a status page. Look for
a `CLAUDE.md` in the folders above the exam folder. If one describes what to do
when screens change, do it now, in the same run, and say in the report what was
updated. If none does, skip this step.

## Measuring time on screen

Optional, for teardowns that look at waiting, feedback and status: how long the
app made the user wait and what it said meanwhile. `timeline.py` keeps what
step 1 throws away — every stretch of the recording, still or moving, with its
start and duration.

```bash
# 1. split every recording into still and moving segments (cached per recording)
python3 $S/timeline.py $E --scan
# 2. a contact sheet of one window, one tile per segment, labelled start · duration
python3 $S/timeline.py $E --sheet "12-05-59" 20 40 bank-verify
# 3. a state worth keeping as a screen: add that frame to the manifest
python3 $S/timeline.py $E --grab "12-05-59" 26.1 f9001
```

A recording is named by any unique part of its file name. Scanning runs at
about 25× real time: an 80-second recording takes 3 seconds. Results go to
`.work/timeline/`: `<recording>.json` with segments
`{kind: still|motion, start, end, dur, band}`, and `<NAME>.jpg` sheets.

Reading a sheet:

- Black label — the screen held still; red — something moved: a transition,
  scrolling, an animated loader. `band` on a still tile means something moved
  in the top 12% of the screen while the rest held still — a toast or a banner.
- **Pick the window from `screens/index.md`**: the timecodes of the screens on
  either side of the operation, with a few seconds of margin.
- **A wait** runs from the first frame after the tap to the first still frame
  of the result. Read both boundaries off the sheet, and look at the tiles, not
  only at the JSON: an animated spinner is "motion", a static "Please wait" is
  "still", and both are waiting.
- **Precision** is one sample, 0.25 s at the default `--fps 4`. Quote waits to a
  quarter of a second, no finer. When a sub-second difference matters, delete
  that recording's JSON and rescan with `--fps 8`.
- `--min-still 0` shows every still segment, the shortest included;
  `--min-motion` hides short motion (default 1.0 s).
- A process that spans recordings or days — a bank account under review, a
  withdrawal that settles tomorrow — is not measured here. Take it from the
  dates on screen and in the app's own history, and say which.

Grabbed frames:

- Use ids from `f9001` up; they can never clash with the ones `extract_frames.py`
  hands out. The next free id is one above the highest `f9…` in the manifest.
- They then go through steps 3–5 like any other frame: a row in a mapping file,
  `rename_screens.py`, redaction if flagged `PII`. Numbering continues.
- `extract_frames.py` wipes `.work/frames/` and rewrites the manifest. Grab after
  extracting; if you extract again, grab again.

## Clips

Optional, for findings about what happens *between* screens, where a pair of
stills makes the reader take the change on trust: a number that moves after
the confirmation opens, a warning sheet that slides in before the button, a
wait that runs longer than the "a few seconds" it promised, a failure and the
retry. A clip shows it at real speed.

```bash
# 1. find the window on a timing sheet (see Measuring time on screen)
python3 $S/timeline.py $E --sheet "12-27-49" 8 32 eurc
# 2. one row per clip: recording, from, to, Scenario, State, flag, screens
printf '12-27-49\t11.0\t22.2\tBuy\tEurcPriceImpact\t\t246, 247\n' > $E/.work/clips.tsv
python3 $S/cut_clips.py $E --app Tuyo --map $E/.work/clips.tsv
# 3. check every second of it before anyone else sees it
ffmpeg -i $E/clips/c01-….mp4 -vf "fps=1,scale=150:-2,tile=10x2" -frames:v 1 $E/.work/check.jpg
python3 $S/check_pii.py $E --clips --name …
```

Output: `clips/cNN-AppName-Scenario-State.mp4` — H.264, no sound, 720 px wide,
30 fps, real speed, a few hundred KB — a `.jpg` poster from its last frame,
and a row in `clips/index.md` with the recording and the window, so the clip
can always be traced back and re-cut (`--rebuild N|all`). Numbering is its own
(`c01`, `c02`…), continuous per app, never reset.

Choosing a clip:

- **Only where motion is the evidence.** If two stills side by side say it, use
  the stills: they can be read, zoomed and quoted. A comparison across networks,
  apps or days is stills.
- **Start just before the action, end on the result.** 5–15 seconds; up to 20
  when the length of a wait is the point. The script refuses anything over 30.
- **Never speed up or slow down.** A clip that shows a wait is a measurement.
- **No personal data in any frame.** Pick a window that avoids names, handles,
  card digits, addresses, documents, the keyboard on a personal field — and end
  the clip before the screen that shows them. Check the contact sheet frame by
  frame, not only the poster, and run `check_pii.py --clips`.
- **A value that stays put can be redacted.** A list row with an address or a
  header with an email that does not move for the whole clip: list the clip in
  `clips/redact.tsv` (`4<TAB>38.8,74,27,3;2.8,73.2,11,5.6`, zones as in
  `redact.tsv`) and re-cut it with `--rebuild 4`. Every later cut and rebuild
  pixelates it too, so the file lives next to the clips and goes into git. Flag
  the row `PII, redacted`. Anything that moves cannot be redacted this way:
  move the window, or flag the row `PII` and use redacted stills instead.
- **Newest capture only**, like screens: a clip of a scenario that a later
  recording shot again is history.

## Never

- Never overwrite or delete anything in `assets/` — those are the source files.
- Never commit `.work/` or `assets/`. Recordings run to gigabytes and must not
  enter git; only `screens/` and `clips/` belong in the repository. If the project does not
  ignore them yet, add `**/.work/` and the path to `assets/` to `.gitignore`.
- Never invent scenario names when the frames show what the app calls the step —
  use the app's own wording.
- Never renumber files already in `screens/` when new recordings are added. The
  numbering is continuous and stable; teardown write-ups refer to it.
