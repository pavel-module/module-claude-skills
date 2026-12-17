#!/usr/bin/env python3
"""Check finished screens and clips for personal data that redaction missed.

Redaction is done by eye on a grid, and eyes miss small text: an email in a
header, a first name in a support chat, a truncated wallet address in a list
row, half a phone number cut off at the edge of the screen. This script reads
the text on every screen with OCR and looks for what should not be there.
It is a safety net, not a redactor: it reports, suggests zones, and changes
nothing.

    python3 check_pii.py EXAM                    every screen in screens/
    python3 check_pii.py EXAM --clips            also clips/*.mp4, 2 frames a second
    python3 check_pii.py EXAM --name "Jane Doe" --name jdoe

What it looks for:
  email          name@domain.tld
  evm            0x… addresses and hashes, full or truncated (0x3b2E…9c41)
  truncated      any short-long-short value cut with … or ... (wallets, IDs)
  btc, tron, b58 Bitcoin, TRON and other base58 addresses (Solana and the like)
  hash           64 hex characters
  phone          + and at least 8 digits
  card           13–19 digits that pass the Luhn check
  iban           an IBAN that passes the mod-97 check
  mrz            a line with << (the machine-readable zone of an ID)
  name           the terms passed with --name, or listed in the names file

Names cannot be guessed from patterns, so pass the account holder's first and
last name, handle and email local part with --name, or keep them one per line
in ~/.config/apps-exam-screens/names.txt (outside any repository). Without
them a "Hi JANE" in a support chat goes through.

Every screen is checked, the ones flagged as redacted too: a redacted screen
with a hit is a zone that missed.

Known public values (a provider's support address, a public contract) go into
.work/pii-allow.txt, one regular expression per line; --allow adds one for a
single run. Allowed hits are counted but not listed.

Output: hits grouped by file, each with a suggested zone in redact.tsv format
(x,y,w,h in percent, around the matched words only); the same in
.work/pii-check.tsv. Check every zone with redact_screens.py --preview before
redacting: OCR boxes are close, not exact. Exit status 1 when anything is
found, so the check can gate a publication.

OCR: macOS Vision through a small Swift helper (ocr_vision.swift, compiled
once with swiftc and cached in ~/.cache/apps-exam-screens/), otherwise the
tesseract command-line tool.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = Path.home() / ".cache" / "apps-exam-screens"
NAMES_FILE = Path.home() / ".config" / "apps-exam-screens" / "names.txt"
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")
CLIP_FPS = 2

# Most specific first: a span taken by an earlier pattern is not reported again.
B58 = "1-9A-HJ-NP-Za-km-z"
PATTERNS = [
    ("email", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("evm", re.compile(r"0x[0-9a-fA-F]{3,}(?:\s?(?:\.{2,3}|…)\s?[0-9a-fA-F]{3,})?")),
    ("hash", re.compile(r"\b[0-9a-fA-F]{64}\b")),
    ("btc", re.compile(rf"\b(?:bc1[ac-hj-np-z02-9]{{11,71}}|[13][{B58}]{{25,34}})\b")),
    ("tron", re.compile(rf"\bT[{B58}]{{33}}\b")),
    ("b58", re.compile(rf"\b[{B58}]{{32,44}}\b")),
    ("truncated", re.compile(r"\b[0-9A-Za-z]{3,8}\s?(?:\.{2,3}|…)\s?[0-9A-Za-z]{3,8}\b")),
    ("iban", re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){2,7}(?:\s?[A-Z0-9]{1,4})?\b")),
    ("card", re.compile(r"(?<![\d.,])(?:\d[ -]?){12,18}\d(?![\d.,])")),
    ("phone", re.compile(r"\+\d[\d \-()]{6,}\d")),
    ("mrz", re.compile(r"\S*<<\S*")),
]


def luhn(digits):
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def iban_ok(value):
    s = value.replace(" ", "")
    if not 15 <= len(s) <= 34:
        return False
    moved = s[4:] + s[:4]
    try:
        return int("".join(str(int(c, 36)) for c in moved)) % 97 == 1
    except ValueError:
        return False


def plausible(kind, value):
    """Drop what the patterns catch but is not personal data."""
    digits = re.sub(r"\D", "", value)
    if kind == "card":
        return len(set(digits)) > 1 and luhn(digits)
    if kind == "iban":
        return iban_ok(value)
    if kind == "phone":
        # "+382 00 000 000" is a placeholder, "+1 000 000" a number of something
        return len(digits) >= 8 and len(set(digits[3:])) > 1
    if kind == "b58":
        # long words in mixed case are rare; long words in one case are text
        return any(c.isdigit() for c in value) and value.lower() != value and value.upper() != value
    if kind == "truncated":
        # 0x… is reported as evm; "2...5" ranges and "Loading..." are not values
        left, right = re.split(r"\s?(?:\.{2,3}|…)\s?", value, maxsplit=1)
        return (any(c.isdigit() for c in value) and any(c.isalpha() for c in value)
                and not left.isalpha() and len(left) + len(right) >= 7)
    return True


# ------------------------------------------------------------------ OCR

def vision_helper():
    """Compile ocr_vision.swift once; the binary is keyed by the source hash."""
    if sys.platform != "darwin" or not shutil.which("swiftc"):
        return None
    src = HERE / "ocr_vision.swift"
    key = hashlib.sha1(src.read_bytes()).hexdigest()[:10]
    binary = CACHE / f"ocr-vision-{key}"
    if not binary.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        print("Compiling the OCR helper (once)…", file=sys.stderr)
        r = subprocess.run(["swiftc", "-O", str(src), "-o", str(binary)], capture_output=True, text=True)
        if r.returncode != 0:
            print(r.stderr[-800:], file=sys.stderr)
            return None
    return binary


def ocr_vision(binary, files, jobs):
    chunks = [files[i::jobs] for i in range(jobs)]

    def run(chunk):
        if not chunk:
            return []
        out = subprocess.run([str(binary), *map(str, chunk)], capture_output=True, text=True, check=True)
        return [json.loads(line) for line in out.stdout.splitlines() if line.strip()]

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        return {Path(r["file"]): r["lines"] for part in pool.map(run, chunks) for r in part}


def ocr_tesseract(files, jobs):
    def run(path):
        out = subprocess.run(["tesseract", str(path), "stdout", "tsv"], capture_output=True, text=True)
        page_w = page_h = 1
        lines = {}
        for row in out.stdout.splitlines()[1:]:
            cols = row.split("\t")
            if len(cols) < 12:
                continue
            level, left, top, w, h, text = int(cols[0]), *map(int, cols[6:10]), cols[11]
            if level == 1:
                page_w, page_h = w or 1, h or 1
            if level != 5 or not text.strip():
                continue
            key = tuple(cols[2:5])
            lines.setdefault(key, []).append((text, [left / page_w, top / page_h, w / page_w, h / page_h]))
        result = []
        for words in lines.values():
            xs = [b[0] for _, b in words] + [b[0] + b[2] for _, b in words]
            ys = [b[1] for _, b in words] + [b[1] + b[3] for _, b in words]
            result.append({
                "text": " ".join(t for t, _ in words),
                "box": [min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)],
                "words": [{"t": t, "box": b} for t, b in words],
            })
        return path, result

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        return dict(pool.map(run, files))


def recognise(files, jobs):
    binary = vision_helper()
    if binary:
        return ocr_vision(binary, files, jobs)
    if shutil.which("tesseract"):
        return ocr_tesseract(files, jobs)
    sys.exit("No OCR engine. On macOS install the Xcode Command Line Tools (xcode-select --install); "
             "elsewhere install tesseract (brew install tesseract · apt install tesseract-ocr).")


# ------------------------------------------------------------------ matching

def word_spans(text, words):
    """Character span of each OCR word inside its line."""
    spans, pos = [], 0
    for w in words:
        i = text.find(w["t"], pos)
        if i < 0:
            continue
        spans.append((i, i + len(w["t"]), w["box"]))
        pos = i + len(w["t"])
    return spans


def zone(line, start, end, pad_x=0.006, pad_y=0.003):
    boxes = [b for s, e, b in word_spans(line["text"], line.get("words", [])) if s < end and e > start]
    if not boxes:
        boxes = [line["box"]]
    x0 = max(0.0, min(b[0] for b in boxes) - pad_x)
    y0 = max(0.0, min(b[1] for b in boxes) - pad_y)
    x1 = min(1.0, max(b[0] + b[2] for b in boxes) + pad_x)
    y1 = min(1.0, max(b[1] + b[3] for b in boxes) + pad_y)
    return f"{x0 * 100:.1f},{y0 * 100:.1f},{(x1 - x0) * 100:.1f},{(y1 - y0) * 100:.1f}"


def find(lines, names, allow):
    hits, allowed = [], 0
    for line in lines:
        text, taken = line["text"], []
        patterns = PATTERNS + [("name", n) for n in names]
        for kind, pat in patterns:
            for m in pat.finditer(text):
                s, e = m.span()
                if any(s < te and e > ts for ts, te in taken):
                    continue
                value = m.group(0).strip()
                if not plausible(kind, value):
                    continue
                taken.append((s, e))
                if any(a.search(value) for a in allow):
                    allowed += 1
                    continue
                hits.append({"kind": kind, "value": value, "line": text, "zone": zone(line, s, e)})
    return hits, allowed


def name_patterns(terms):
    out = []
    for t in terms:
        t = t.strip()
        if t and not t.startswith("#"):
            out.append(re.compile(rf"(?<![0-9A-Za-z]){re.escape(t)}(?![0-9A-Za-z])", re.I))
    return out


# ------------------------------------------------------------------ clips

def clip_frames(clip, workdir):
    out = workdir / clip.stem
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(clip), "-vf", f"fps={CLIP_FPS}", str(out / "%04d.png")],
                   check=True)
    return sorted(out.glob("*.png"))


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("exam", type=Path)
    p.add_argument("--clips", action="store_true", help="also check clips/*.mp4, 2 frames a second")
    p.add_argument("--name", action="append", default=[], metavar="TERM",
                   help="a name, handle or email part to look for; repeatable")
    p.add_argument("--allow", action="append", default=[], metavar="REGEX",
                   help="a known public value to skip for this run; repeatable")
    p.add_argument("--only", nargs="+", metavar="SCREEN", help="check these screen numbers only")
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    a = p.parse_args()

    screens_dir, work = a.exam / "screens", a.exam / ".work"
    if not screens_dir.is_dir():
        sys.exit(f"No screens/ in {a.exam}")
    work.mkdir(exist_ok=True)

    terms = list(a.name)
    if NAMES_FILE.exists():
        terms += NAMES_FILE.read_text(encoding="utf-8").splitlines()
    names = name_patterns(terms)
    allow_file = work / "pii-allow.txt"
    allow_src = list(a.allow)
    if allow_file.exists():
        allow_src += [l for l in allow_file.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    allow = [re.compile(x) for x in allow_src]

    screens = sorted(f for f in screens_dir.iterdir() if f.suffix.lower() in IMAGE_EXT)
    if a.only:
        wanted = {int(n) for n in a.only}
        screens = [f for f in screens if (m := re.match(r"(\d+)", f.name)) and int(m.group(1)) in wanted]

    frames, clip_of = [], {}
    if a.clips and (a.exam / "clips").is_dir():
        if not shutil.which("ffmpeg"):
            sys.exit("--clips needs ffmpeg in PATH")
        tmp = Path(tempfile.mkdtemp(prefix="pii-", dir=work))
        for clip in sorted((a.exam / "clips").glob("*.mp4")):
            for i, f in enumerate(clip_frames(clip, tmp)):
                frames.append(f)
                clip_of[f] = (clip.name, i / CLIP_FPS)

    text = recognise(screens + frames, a.jobs)
    if not names:
        print("No names given (--name or ~/.config/apps-exam-screens/names.txt): "
              "first names and handles are not checked.\n", file=sys.stderr)

    report, total_allowed = [], 0
    by_screen = {}
    for f in screens:
        hits, allowed = find(text.get(f, []), names, allow)
        total_allowed += allowed
        if hits:
            by_screen[f.name] = hits
    by_clip = {}
    for f in frames:
        hits, allowed = find(text.get(f, []), names, allow)
        total_allowed += allowed
        name, t = clip_of[f]
        for h in hits:
            key = (h["kind"], h["value"], h["zone"])
            span = by_clip.setdefault(name, {}).setdefault(key, [t, t])
            span[0], span[1] = min(span[0], t), max(span[1], t)

    for fname, hits in by_screen.items():
        print(fname)
        for h in hits:
            print(f"  {h['kind']:<9} {h['value'][:60]:<60} zone {h['zone']}")
            report.append((fname, h["kind"], h["value"], h["zone"], h["line"]))
    for cname, keys in by_clip.items():
        print(cname)
        for (kind, value, z), (t0, t1) in sorted(keys.items(), key=lambda kv: kv[1][0]):
            print(f"  {kind:<9} {value[:60]:<60} zone {z}  {t0:.1f}–{t1 + 1 / CLIP_FPS:.1f} s")
            report.append((cname, kind, value, z, f"{t0:.1f}-{t1 + 1 / CLIP_FPS:.1f} s"))

    with open(work / "pii-check.tsv", "w", encoding="utf-8") as out:
        out.write("file\tkind\tvalue\tzone\tcontext\n")
        for row in report:
            out.write("\t".join(str(c).replace("\t", " ") for c in row) + "\n")
    if frames:
        shutil.rmtree(Path(frames[0]).parent.parent, ignore_errors=True)

    n_clips = len({c for c, _ in clip_of.values()})
    print(f"\n{len(screens)} screens checked, {len(by_screen)} with hits"
          + (f"; {n_clips} clips checked, {len(by_clip)} with hits" if a.clips else "")
          + (f"; {total_allowed} allowed values skipped" if total_allowed else "")
          + f". Report: {work / 'pii-check.tsv'}")
    if report:
        print("Zones are suggestions: check them with redact_screens.py --preview before redacting. "
              "A clip: a zone that stays put goes into clips/redact.tsv, then cut_clips.py --rebuild N; "
              "otherwise move the window or use stills.")
    sys.exit(1 if report else 0)


if __name__ == "__main__":
    main()
