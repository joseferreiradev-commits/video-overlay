"""Thumbnail picker: deterministic funnel, human/AI taste only at the end.

Pipeline (exactly the funnel agreed for this tool):
  1. Sample one frame every `sample_interval` seconds. Never every frame.
  2. Filter, in code, no vision model: face present and big enough, eyes
     detected (blink / looking-away proxy), sharpness above a floor,
     brightness inside a sane range. Failures are tossed immediately.
  3. Dedup: perceptual-hash near-identical frames, keep the best-scoring
     frame per cluster. This is the step that stops hundreds of good
     frames from reaching a viewer.
  4. Rank the survivors by measurable proxies: face size, sharpness,
     eye score, smile detection bonus, brightness near ideal.
  5. Contact sheet of the top `sheet_count` only, each tile labelled
     with rank, timestamp and score.
  6. Full-resolution stills of the top `final_count` for the final look.

Code judges what is measurable. The final pick from the sheet is a
human / AI taste call. Requires the `thumbnail` extra:
    pip install "video-overlay[thumbnail]"   # opencv-python-headless, numpy, Pillow
"""
from __future__ import annotations

import json
import math
import subprocess
from dataclasses import dataclass, asdict
from pathlib import Path


@dataclass
class Candidate:
    timestamp: float
    frame_path: str
    face_frac: float
    sharpness: float
    eyes: int
    smile: bool
    brightness: float
    ahash: int
    score: float = 0.0


# ---------- pure helpers (no OpenCV, unit-testable) ----------

def ahash_from_gray_small(gray_small) -> int:
    """Average hash of an 8x8 grayscale array-like of ints. Returns a 64-bit int."""
    flat = [float(v) for row in gray_small for v in row]
    mean = sum(flat) / len(flat)
    h = 0
    for i, v in enumerate(flat):
        if v > mean:
            h |= 1 << i
    return h


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def dedup(candidates: list[Candidate], max_distance: int = 5) -> list[Candidate]:
    """Keep the best-scoring frame per near-identical cluster."""
    kept: list[Candidate] = []
    for cand in sorted(candidates, key=lambda c: c.timestamp):
        replaced = False
        for i, other in enumerate(kept):
            if hamming(cand.ahash, other.ahash) <= max_distance:
                if cand.score > other.score:
                    kept[i] = cand
                replaced = True
                break
        if not replaced:
            kept.append(cand)
    return kept


def _score(cands: list[Candidate]) -> None:
    """Weighted rank on measurable proxies, normalised inside this set."""
    if not cands:
        return
    max_log_sharp = max(math.log1p(c.sharpness) for c in cands) or 1.0
    max_face = max(c.face_frac for c in cands) or 1.0
    for c in cands:
        sharp_n = math.log1p(c.sharpness) / max_log_sharp
        face_n = c.face_frac / max_face
        eye_n = min(c.eyes, 2) / 2.0
        bright_n = max(0.0, 1.0 - abs(c.brightness - 125.0) / 125.0)
        smile_n = 1.0 if c.smile else 0.0
        c.score = round(
            0.30 * sharp_n + 0.30 * face_n + 0.20 * eye_n
            + 0.10 * bright_n + 0.10 * smile_n, 4)


def build_contact_sheet(cands: list[Candidate], out_path: Path,
                        cols: int = 5, tile_w: int = 240) -> Path:
    """One labelled sheet from the ranked candidates. Needs Pillow."""
    from PIL import Image, ImageDraw

    rows = math.ceil(len(cands) / cols)
    thumbs = []
    for c in cands:
        im = Image.open(c.frame_path).convert("RGB")
        tile_h = int(im.height * tile_w / im.width)
        thumbs.append(im.resize((tile_w, tile_h)))
    tile_h = thumbs[0].height if thumbs else 135
    label_h = 22
    sheet = Image.new("RGB", (cols * tile_w, rows * (tile_h + label_h)), "black")
    draw = ImageDraw.Draw(sheet)
    for i, (c, im) in enumerate(zip(cands, thumbs)):
        x, y = (i % cols) * tile_w, (i // cols) * (tile_h + label_h)
        sheet.paste(im, (x, y))
        draw.text((x + 6, y + tile_h + 5),
                  f"#{i + 1}  t={c.timestamp:.1f}s  score={c.score}", fill="white")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    return out_path


# ---------- main entry ----------

def pick_thumbnails(
    video_path: str | Path,
    output_dir: str | Path,
    sample_interval: float = 2.0,
    sheet_count: int = 20,
    final_count: int = 5,
    min_face_frac: float = 0.03,
    min_sharpness: float = 30.0,
    dedup_distance: int = 5,
) -> dict:
    """Run the funnel on `video_path`. Returns a small report dict and
    writes contact_sheet.jpg, finalists/*.png and report.json into
    `output_dir`. The report is the only thing a caller needs to read."""
    try:
        import cv2
        import numpy as np
    except ImportError as e:
        raise RuntimeError(
            'thumbnail picker needs the "thumbnail" extra: '
            'pip install "video-overlay[thumbnail]"') from e

    video, out_dir = Path(video_path), Path(output_dir)
    if not video.is_file():
        raise FileNotFoundError(f"video not found: {video}")
    frames_dir = out_dir / "sampled"
    frames_dir.mkdir(parents=True, exist_ok=True)

    data = cv2.data.haarcascades
    face_c = cv2.CascadeClassifier(data + "haarcascade_frontalface_default.xml")
    eye_c = cv2.CascadeClassifier(data + "haarcascade_eye.xml")
    smile_c = cv2.CascadeClassifier(data + "haarcascade_smile.xml")

    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    step = max(1, int(round(fps * sample_interval)))
    idx, sampled, cands = 0, 0, []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % step == 0:
            sampled += 1
            t = idx / fps
            small = cv2.resize(frame, (640, int(frame.shape[0] * 640 / frame.shape[1])))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            brightness = float(gray.mean())
            sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            if 30.0 <= brightness <= 225.0 and sharpness >= min_sharpness:
                faces = face_c.detectMultiScale(gray, 1.2, 6, minSize=(48, 48))
                if len(faces):
                    x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
                    face_frac = (w * h) / (gray.shape[0] * gray.shape[1])
                    if face_frac >= min_face_frac:
                        roi = gray[y:y + h, x:x + w]
                        eyes = eye_c.detectMultiScale(roi[: int(h * 0.6)], 1.1, 8)
                        if len(eyes) >= 1:  # 0 eyes = blink / turned away, toss
                            smiles = smile_c.detectMultiScale(
                                roi[int(h * 0.5):], 1.7, 18)
                            p = frames_dir / f"frame_{t:08.2f}.jpg"
                            cv2.imwrite(str(p), frame)
                            small8 = cv2.resize(gray, (8, 8))
                            cands.append(Candidate(
                                timestamp=round(t, 2), frame_path=str(p),
                                face_frac=round(float(face_frac), 4),
                                sharpness=round(sharpness, 1),
                                eyes=int(len(eyes)), smile=bool(len(smiles)),
                                brightness=round(brightness, 1),
                                ahash=ahash_from_gray_small(small8.tolist())))
        idx += 1
    cap.release()

    passed_filter = len(cands)
    _score(cands)
    survivors = dedup(cands, max_distance=dedup_distance)
    _score(survivors)
    ranked = sorted(survivors, key=lambda c: c.score, reverse=True)
    top_sheet = ranked[:sheet_count]
    top_final = ranked[:final_count]

    sheet_path = None
    if top_sheet:
        sheet_path = str(build_contact_sheet(
            top_sheet, out_dir / "contact_sheet.jpg"))

    finalists = []
    for i, c in enumerate(top_final):
        dest = out_dir / "finalists" / f"finalist_{i + 1}_t{c.timestamp:.1f}s.png"
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-ss", str(c.timestamp),
             "-i", str(video), "-frames:v", "1", str(dest)], check=True)
        finalists.append(str(dest))

    report = {
        "video": str(video),
        "funnel": {"sampled": sampled, "passed_filter": passed_filter,
                   "after_dedup": len(survivors), "on_sheet": len(top_sheet),
                   "finalists": len(finalists)},
        "contact_sheet": sheet_path,
        "finalists": finalists,
        "candidates": [asdict(c) for c in top_sheet],
    }
    (out_dir / "report.json").write_text(json.dumps(report, indent=2))
    return report
