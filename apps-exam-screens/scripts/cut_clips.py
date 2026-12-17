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

Cut clips from stretches without personal data. The one exception is a field
that stays put for the whole clip — a list row with an address, a header with
an email: list it in clips/redact.tsv and every cut of that clip, --rebuild
included, pixelates it. One clip per row, zones as in screens' redact.tsv
(x,y,w,h in percent of the frame, several separated by ;):

    4<TAB>38.8,74,27,3;2.8,73.2,11,5.6

Anything that moves — a scrolling list, a sheet sliding in over the value —
cannot be redacted this way: move the window, or flag the clip PII and use
redacted stills. Check the result with check_pii.py --clips.
"""
import argparse
import math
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


def frame_size(video, width):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height", "-of", "csv=p=0", str(video)],
                         capture_output=True, text=True, check=True)
    w, h = (int(x) for x in out.stdout.strip().split(",")[:2])
    return width, int(round(h * width / w / 2)) * 2


def even(v):
    return int(v) // 2 * 2


def video_filter(video, width, zones):
    """Scale to the lab's width; pixelate the clip's zones, if any, with the
    same block rule as redact_screens.py: a fine mosaic over text stays readable."""
    scale = "scale={w}:{h}:flags=lanczos:in_range=pc:out_range=tv,format=yuv420p"
    if not zones:
        return ["-vf", f"fps=30,{scale.format(w=width, h=-2)}"]
    W, H = frame_size(video, width)
    parts = [f"[0:v]fps=30,{scale.format(w=W, h=H)},split={len(zones) + 1}[base]"
             + "".join(f"[z{i}]" for i in range(len(zones)))]
    last = "base"
    for i, (x, y, w, h) in enumerate(zones):
        X, Y = even(x / 100 * W), even(y / 100 * H)
        ZW, ZH = max(2, even(min(w / 100 * W, W - X))), max(2, even(min(h / 100 * H, H - Y)))
        k = max(10, min(ZW, ZH) // 4)
        parts.append(f"[z{i}]crop={ZW}:{ZH}:{X}:{Y},scale={math.ceil(ZW / k)}:{math.ceil(ZH / k)}:flags=bilinear,"
                     f"scale={ZW}:{ZH}:flags=neighbor[p{i}]")
        parts.append(f"[{last}][p{i}]overlay={X}:{Y}[o{i}]")
        last = f"o{i}"
    parts.append(f"[{last}]format=yuv420p[out]")
    return ["-filter_complex", ";".join(parts), "-map", "[out]"]


def read_zones(path):
    """clips/redact.tsv: clip number, zones x,y,w,h;… in percent."""
    zones = {}
    if not path.exists():
        return zones
    for line in path.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        n, spec = line.split("\t")[:2]
        zones[int(n)] = [tuple(float(v) for v in part.split(",")[:4]) for part in spec.split(";") if part.strip()]
    return zones


def cut(video, t0, t1, mp4, jpg, width, crf, zones=None):
    """Real speed, frame-accurate (the seek is before -i but the clip is re-encoded).
    Screen recordings come as full-range YUV; the web expects limited range."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t0:.3f}", "-to", f"{t1:.3f}", "-i", str(video),
                    "-an", *video_filter(video, width, zones), "-c:v", "libx264", "-profile:v", "high", "-preset", "slow",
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
    zones = read_zones(clips / "redact.tsv")

    if a.rebuild:
        todo = existing if a.rebuild == "all" else [r for r in existing if r["n"] == int(a.rebuild)]
        if not todo:
            sys.exit(f"clip {a.rebuild} is not in {index}")
        for r in todo:
            video = pick_video(videos, r["source"])
            mp4 = clips / r["file"]
            cut(video, r["from"], r["to"], mp4, mp4.with_suffix(".jpg"), a.width, a.crf, zones.get(r["n"]))
            print(f"{r['file']}  {mp4.stat().st_size // 1024} KB"
                  + (f"  {len(zones[r['n']])} zones redacted" if r["n"] in zones else ""))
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
        cut(video, t0, t1, mp4, mp4.with_suffix(".jpg"), a.width, a.crf, zones.get(n))
        with index.open("a") as f:
            f.write(f"| {n} | {name} | {pascal(scenario)} | {pascal(state) if state else '—'} | {flag or '—'} "
                    f"| {video.name} | {t0:g} | {t1:g} | {screens or '—'} |\n")
        print(f"{name}  {t1 - t0:.1f} s  {mp4.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
