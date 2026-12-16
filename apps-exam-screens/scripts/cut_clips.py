#!/usr/bin/env python3
"""Cut short clips out of the recordings, for findings a still cannot show.

A screenshot shows a state. Some findings are about what happens between
states: a number that changes after the screen opens, a warning that slides
in before the button, a wait that runs longer than it promised. A clip of a
few seconds, at real speed, shows that directly.

Input is a mapping file (TSV), one clip per row, in numbering order:

    12-27-49<TAB>11.0<TAB>22.2<TAB>Buy<TAB>EurcPriceImpact<TAB><TAB>246, 247
    14-44-43<TAB>40.5<TAB>60.0<TAB>Cash<TAB>InterestRetry

Columns: recording (any unique part of its file name), from and to in seconds,
Scenario, State, an optional flag (PII, as in screens/index.md) and the
screens the clip covers (optional, for cross-reference).

Writes clips/cNN-AppName-Scenario-State.mp4 (H.264, no sound, 720 px wide,
30 fps, real speed) and a .jpg poster from its last frame — the state the
clip leads to, which is what a reader sees before it plays, in a thumbnail,
or with reduced motion on — and appends a row
per clip to clips/index.md. Numbering is continuous per app and never resets.

  --rebuild N|all   re-cut clips already in clips/index.md from their
                    recordings, e.g. after changing --width or --crf.

There is no redaction for clips: cut them from stretches without personal
data. If a clip cannot avoid it, flag it PII and do not publish it; use
redacted stills instead.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

VIDEO_EXT = (".mp4", ".mov", ".m4v", ".webm")
HEADER = "| # | File | Scenario | State | Flag | Source | From, s | To, s | Screens |\n|---|---|---|---|---|---|---|---|---|\n"
MAX_SECONDS = 30.0
LONG_SECONDS = 20.0


def pascal(s):
    parts = re.split(r"[^0-9A-Za-z]+", s.strip())
    return "".join(p[:1].upper() + p[1:] if p else "" for p in parts)


def pick_video(videos, sub):
    match = [v for v in videos if sub in v.name]
    if len(match) != 1:
        sys.exit(f"'{sub}' must match exactly one recording, matched: {[v.name for v in match]}")
    return match[0]


def duration(video):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(video)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def cut(video, t0, t1, mp4, jpg, width, crf):
    """Real speed, frame-accurate (the seek is before -i but the clip is re-encoded).
    Screen recordings come as full-range YUV; the web expects limited range."""
    vf = f"fps=30,scale={width}:-2:flags=lanczos:in_range=pc:out_range=tv,format=yuv420p"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t0:.3f}", "-to", f"{t1:.3f}", "-i", str(video),
                    "-an", "-vf", vf, "-c:v", "libx264", "-profile:v", "high", "-preset", "slow",
                    "-crf", str(crf), "-colorspace", "bt709", "-color_primaries", "bt709",
                    "-color_trc", "bt709", "-color_range", "tv", "-movflags", "+faststart", str(mp4)],
                   check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.1", "-i", str(mp4), "-frames:v", "1",
                    "-q:v", "3", str(jpg)], check=True)


def read_index(path):
    rows = []
    if not path.exists():
        return rows
    for line in path.read_text().splitlines():
        if not re.match(r"^\|\s*\d+\s*\|", line):
            continue
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        rows.append({"n": int(c[0]), "file": c[1], "scenario": c[2], "state": c[3], "flag": c[4],
                     "source": c[5], "from": float(c[6]), "to": float(c[7]), "screens": c[8] if len(c) > 8 else ""})
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("exam", type=Path, help="exam folder (must contain assets/)")
    p.add_argument("--app", help="AppName used in file names, e.g. Tuyo (required with --map)")
    p.add_argument("--map", type=Path, help="TSV: recording, from, to, scenario, state, flag, screens")
    p.add_argument("--rebuild", help="re-cut clip N, or all, from clips/index.md")
    p.add_argument("--width", type=int, default=720, help="output width in px (720, like the lab's screens)")
    p.add_argument("--crf", type=int, default=26, help="x264 quality: lower is better and larger")
    a = p.parse_args()

    assets = a.exam / "assets"
    videos = sorted(f for f in assets.iterdir() if f.suffix.lower() in VIDEO_EXT)
    clips = a.exam / "clips"
    clips.mkdir(exist_ok=True)
    index = clips / "index.md"
    existing = read_index(index)

    if a.rebuild:
        todo = existing if a.rebuild == "all" else [r for r in existing if r["n"] == int(a.rebuild)]
        if not todo:
            sys.exit(f"clip {a.rebuild} is not in {index}")
        for r in todo:
            video = pick_video(videos, r["source"])
            mp4 = clips / r["file"]
            cut(video, r["from"], r["to"], mp4, mp4.with_suffix(".jpg"), a.width, a.crf)
            print(f"{r['file']}  {mp4.stat().st_size // 1024} KB")
        return

    if not a.map or not a.app:
        sys.exit("give --app and --map to cut new clips, or --rebuild N|all")

    n = max((r["n"] for r in existing), default=0)
    if not index.exists():
        index.write_text(f"# Clips - {a.app}\n\n{HEADER}")

    for line in a.map.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        c = [x.strip() for x in line.split("\t")] + [""] * 7
        sub, t0, t1, scenario, state, flag, screens = c[0], float(c[1]), float(c[2]), c[3], c[4], c[5], c[6]
        video = pick_video(videos, sub)
        if t1 <= t0:
            sys.exit(f"{sub} {t0}–{t1}: the end comes before the start")
        if t1 - t0 > MAX_SECONDS:
            sys.exit(f"{sub} {t0}–{t1}: {t1 - t0:.1f} s is not a clip; keep it under {MAX_SECONDS:.0f} s")
        if t1 > duration(video):
            sys.exit(f"{sub}: {t1} s is past the end of the recording")
        if t1 - t0 > LONG_SECONDS:
            print(f"note: {t1 - t0:.1f} s — long for a loop; keep it only if the length is the point")
        n += 1
        name = f"c{n:02d}-{pascal(a.app)}-{pascal(scenario)}" + (f"-{pascal(state)}" if state else "") + ".mp4"
        mp4 = clips / name
        cut(video, t0, t1, mp4, mp4.with_suffix(".jpg"), a.width, a.crf)
        with index.open("a") as f:
            f.write(f"| {n} | {name} | {pascal(scenario)} | {pascal(state) if state else '—'} | {flag or '—'} "
                    f"| {video.name} | {t0:g} | {t1:g} | {screens or '—'} |\n")
        print(f"{name}  {t1 - t0:.1f} s  {mp4.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
