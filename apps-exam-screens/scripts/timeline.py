#!/usr/bin/env python3
"""Timeline of screen states in a recording, with durations.

extract_frames.py keeps one frame per screen that held still for --min-stable
seconds. That is the right cut for a set of screenshots and the wrong one for
measuring time: a spinner, a 0.3 s toast, a button that is disabled while a
quote loads, and the wall-clock length of a "Verifying…" state all fall out of
it. This script keeps them.

  --scan    Sample every recording in assets/ at --fps in grayscale, compare
            each sample with the previous one on the same 32x64 grid
            extract_frames.py uses (status bar and home indicator excluded),
            and split the video into segments: "still" (nothing moves) and
            "motion" (a transition, scrolling, an animated loader). Writes
            .work/timeline/<video stem>.json. A recording already scanned is
            skipped; delete its JSON to rescan.

  --sheet   For a window [FROM, TO] seconds of one recording, grab one frame
            per segment and lay them out on a contact sheet, each tile
            labelled with its start time and duration. Still segments shorter
            than --min-still and motion segments shorter than --min-motion are
            left out. Writes .work/timeline/<NAME>.jpg.

  --grab    Extract the frame at time T of one recording at full resolution
            into .work/frames/ under the given id (use f9001 and up, so it can
            never clash with ids extract_frames.py hands out) and add it to
            .work/manifest.json. rename_screens.py then lays it out like any
            other frame. Can be repeated.

Recordings are matched by any unique substring of their file name.
Dependencies: ffmpeg/ffprobe and Pillow.
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

for _tool in ("ffmpeg", "ffprobe"):
    if shutil.which(_tool) is None:
        sys.exit(f"{_tool} is required in PATH: brew install ffmpeg "
                 "(Linux: apt install ffmpeg, Windows: winget install ffmpeg)")

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    Image = None

SIG_W, SIG_H = 32, 64          # same grid as extract_frames.py
PROBE_W = 160
VIDEO_EXT = (".mp4", ".mov", ".m4v", ".webm")


def probe(video):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                          "-show_entries", "stream=width,height",
                          "-show_entries", "format=duration", "-of", "json", str(video)],
                         capture_output=True, text=True, check=True).stdout
    d = json.loads(out)
    return int(d["streams"][0]["width"]), int(d["streams"][0]["height"]), float(d["format"]["duration"])


def scan(video, out_dir, fps, eps):
    w, h, dur = probe(video)
    pw = PROBE_W
    ph = max(2, int(round(h * pw / w / 2)) * 2)
    top, bot = int(ph * 0.05), int(ph * 0.97)
    rows = [top + (bot - top) * i // SIG_H for i in range(SIG_H)]
    cols = [pw * j // SIG_W for j in range(SIG_W)]
    offs = [r * pw + c for r in rows for c in cols]
    # The top 12% of the screen, tracked on its own: a banner or toast that
    # slides in there moves too little of the whole frame to break a still
    # segment, but shows up as "band" on the segment.
    band = [o for o in offs if o // pw < top + (bot - top) * 0.12]
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(video), "-vf",
                             f"fps={fps},scale={pw}:{ph},format=gray", "-f", "rawvideo", "-"],
                            stdout=subprocess.PIPE)
    size = pw * ph
    prev, i, diffs = None, 0, []
    try:
        while True:
            buf = proc.stdout.read(size)
            if len(buf) < size:
                break
            sig = bytes(buf[o] for o in offs)
            bsig = bytes(buf[o] for o in band)
            if prev is not None:
                d = sum(abs(a - b) for a, b in zip(sig, prev[0])) / (255 * len(sig))
                bd = sum(abs(a - b) for a, b in zip(bsig, prev[1])) / (255 * len(bsig))
                diffs.append((i / fps, d, bd))
            prev, i = (sig, bsig), i + 1
    finally:
        proc.stdout.close()
        proc.wait()

    segs, cur = [], None
    for t, d, bd in diffs:
        kind = "still" if d < eps else "motion"
        if cur and cur["kind"] == kind:
            cur["end"] = t
            cur["band"] = max(cur["band"], bd)
        else:
            if cur:
                segs.append(cur)
            cur = {"kind": kind, "start": t - 1 / fps, "end": t, "band": bd}
    if cur:
        segs.append(cur)
    for s in segs:
        s["start"], s["end"] = round(max(0.0, s["start"]), 2), round(s["end"], 2)
        s["dur"] = round(s["end"] - s["start"], 2)
        s["band"] = round(s["band"], 4)
    out = {"video": video.name, "duration": round(dur, 2), "fps": fps, "eps": eps, "segments": segs}
    (out_dir / f"{video.stem}.json").write_text(json.dumps(out, indent=0))
    still = sum(1 for s in segs if s["kind"] == "still")
    print(f"{video.name}: {len(segs)} segments ({still} still), {dur:.0f} s", flush=True)


def sheet(video, out_dir, t0, t1, min_still, min_motion, name, cols, tile_w=230):
    if Image is None:
        sys.exit("Pillow is required for --sheet: python3 -m pip install Pillow")
    path = out_dir / f"{video.stem}.json"
    if not path.exists():
        sys.exit(f"{video.name} is not scanned yet: run --scan first")
    data = json.loads(path.read_text())
    picks = [s for s in data["segments"]
             if s["end"] >= t0 and s["start"] <= t1
             and ((s["kind"] == "still" and s["dur"] >= min_still)
                  or (s["kind"] == "motion" and s["dur"] >= min_motion))]
    if not picks:
        print("nothing in this window")
        return
    tmp = out_dir / ".tile.jpg"
    tiles = []
    for s in picks:
        t = s["start"] + s["dur"] / 2
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(video),
                        "-frames:v", "1", "-vf", f"scale={tile_w}:-2", "-q:v", "3", str(tmp)],
                       check=True)
        with Image.open(tmp) as im:
            tiles.append((s, im.convert("RGB").copy()))
    tmp.unlink(missing_ok=True)

    th, label = tiles[0][1].height, 34
    nrows = (len(tiles) + cols - 1) // cols
    img = Image.new("RGB", (cols * (tile_w + 8) + 8, nrows * (th + label + 8) + 8), "white")
    dr = ImageDraw.Draw(img)
    font = None
    for f in ("/System/Library/Fonts/Supplemental/Arial.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              "C:/Windows/Fonts/arial.ttf"):
        try:
            font = ImageFont.truetype(f, 15)
            break
        except OSError:
            continue
    font = font or ImageFont.load_default()
    for k, (s, im) in enumerate(tiles):
        x, y = 8 + (k % cols) * (tile_w + 8), 8 + (k // cols) * (th + label + 8)
        img.paste(im, (x, y))
        color = "black" if s["kind"] == "still" else "red"
        dr.text((x, y + th + 2), f"{s['start']:.2f}s  {s['dur']:.2f}s", fill=color, font=font)
        band = "  band" if s["kind"] == "still" and s["band"] > 0.01 else ""
        dr.text((x, y + th + 18), s["kind"] + band, fill=color, font=font)
    p = out_dir / f"{name}.jpg"
    img.save(p, quality=80)
    print(f"{p}  ({len(tiles)} tiles)")


def grab(exam, video, t, fid, fmt):
    work = exam / ".work"
    frames = work / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    mpath = work / "manifest.json"
    manifest = json.loads(mpath.read_text()) if mpath.exists() else []
    if any(m["id"] == fid for m in manifest):
        sys.exit(f"{fid} is already in the manifest: pick another id")
    out = frames / f"{fid}.{fmt}"
    q = ["-q:v", "2"] if fmt == "jpg" else []
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(video),
                    "-frames:v", "1", *q, str(out)], check=True)
    thumbs = work / "thumbs"
    thumbs.mkdir(exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(out), "-vf", "scale=300:-1",
                    "-q:v", "4", str(thumbs / f"{fid}.jpg")], check=True)
    manifest.append({"id": fid, "video": video.name, "t": round(t, 3),
                     "stable_sec": None, "file": f"frames/{fid}.{fmt}"})
    mpath.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    print(f"{fid}  {video.name}  t={t}s  -> {out}")


def pick_video(videos, sub):
    match = [v for v in videos if sub in v.name]
    if len(match) != 1:
        sys.exit(f"'{sub}' must match exactly one recording, matched: {[v.name for v in match]}")
    return match[0]


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("exam", type=Path, help="exam folder (must contain assets/)")
    p.add_argument("--scan", action="store_true", help="scan every recording into segments")
    p.add_argument("--fps", type=float, default=4.0, help="sampling rate for --scan")
    p.add_argument("--eps", type=float, default=0.004,
                   help="threshold for 'nothing moved', as --eps-stable in extract_frames.py")
    p.add_argument("--sheet", nargs=4, metavar=("VIDEO", "FROM", "TO", "NAME"),
                   help="contact sheet of the segments of VIDEO between FROM and TO seconds")
    p.add_argument("--min-still", type=float, default=0.5)
    p.add_argument("--min-motion", type=float, default=1.0)
    p.add_argument("--cols", type=int, default=8)
    p.add_argument("--grab", nargs=3, action="append", metavar=("VIDEO", "T", "ID"),
                   help="add the frame of VIDEO at T seconds to the manifest as ID (f9001…)")
    p.add_argument("--format", default="png", choices=["png", "jpg"], help="format for --grab")
    a = p.parse_args()

    assets = a.exam / "assets"
    if not assets.is_dir():
        sys.exit(f"no assets/ in {a.exam}")
    videos = sorted(f for f in assets.iterdir() if f.suffix.lower() in VIDEO_EXT)
    if not videos:
        sys.exit(f"no video files in {assets}")
    out_dir = a.exam / ".work" / "timeline"
    out_dir.mkdir(parents=True, exist_ok=True)

    if not (a.scan or a.sheet or a.grab):
        p.error("nothing to do: pass --scan, --sheet or --grab")
    if a.scan:
        for v in videos:
            if (out_dir / f"{v.stem}.json").exists():
                continue
            scan(v, out_dir, a.fps, a.eps)
    if a.sheet:
        sub, t0, t1, name = a.sheet
        sheet(pick_video(videos, sub), out_dir, float(t0), float(t1),
              a.min_still, a.min_motion, name, a.cols)
    for sub, t, fid in a.grab or []:
        grab(a.exam, pick_video(videos, sub), float(t), fid, a.format)


if __name__ == "__main__":
    main()
