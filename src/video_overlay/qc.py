"""Automated QC: per-check dictionary + one global pass/fail line.

Checks (only these, by design):
  duration    actual vs expected, within tolerance
  resolution  actual vs expected, if expected was given
  black_frames  FFmpeg blackdetect scans EVERY frame (not a sample);
                any black run >= black_min_duration fails
  loudness    integrated LUFS via loudnorm, inside a range;
                skipped (not failed) when the video has no audio
  watermark   if a watermark image is given, the top-right corner at
              10% / 50% / 90% of the video must match it where the
              watermark is opaque; a majority of points must match

Returns {"passed": bool, "summary": "PASS" | "FAIL: <names>",
         "checks": {name: {"status": "pass"|"fail"|"skip", ...measured}}}
The summary is the one line a caller reads. The dictionary is there
only for whichever check failed.
"""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path

from .core import _probe


def _check(status: str, **kw) -> dict:
    return {"status": status, **kw}


def _black_segments(video: Path, min_duration: float) -> list[dict]:
    proc = subprocess.run(
        ["ffmpeg", "-v", "info", "-i", str(video),
         "-vf", f"blackdetect=d={min_duration}:pix_th=0.10",
         "-f", "null", "-"], capture_output=True, text=True)
    segs = []
    for m in re.finditer(
            r"black_start:([\d.]+) black_end:([\d.]+) black_duration:([\d.]+)",
            proc.stderr):
        segs.append({"start": float(m.group(1)), "end": float(m.group(2)),
                     "duration": float(m.group(3))})
    return segs


def _loudness_lufs(video: Path) -> float | None:
    proc = subprocess.run(
        ["ffmpeg", "-v", "info", "-i", str(video),
         "-af", "loudnorm=print_format=json", "-f", "null", "-"],
        capture_output=True, text=True)
    blocks = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr)
    if not blocks:
        return None
    try:
        return float(json.loads(blocks[-1])["input_i"])
    except (ValueError, KeyError):
        return None


def _watermark_score(frame: Path, watermark: Path, base_width: int,
                     width_frac: float, margin: int) -> float:
    """Similarity 0..1 of the frame's top-right corner to the watermark,
    compared only where the watermark is (mostly) opaque."""
    import numpy as np
    from PIL import Image

    with Image.open(frame).convert("RGB") as im:
        frame_w = im.width
        wm_w = max(16, int(base_width * width_frac))
        with Image.open(watermark).convert("RGBA") as wm0:
            wm = wm0.resize((wm_w, max(1, int(wm0.height * wm_w / wm0.width))))
            if margin + wm.width > im.width or margin + wm.height > im.height:
                return 0.0
            corner = im.crop((im.width - margin - wm.width, margin,
                              im.width - margin, margin + wm.height))
    frame_arr = np.asarray(corner, dtype=float)
    wm_arr = np.asarray(wm, dtype=float)
    alpha = wm_arr[:, :, 3] / 255.0
    mask = alpha > 0.5
    if mask.sum() < 50:
        mask = np.ones(alpha.shape, dtype=bool)
    diff = np.abs(frame_arr[mask] - wm_arr[:, :, :3][mask]).mean()
    return max(0.0, 1.0 - diff / 255.0)


def qc_video(
    video_path: str | Path,
    expected_duration: float | None = None,
    expected_width: int | None = None,
    expected_height: int | None = None,
    watermark_path: str | Path | None = None,
    duration_tolerance: float = 0.5,
    black_min_duration: float = 0.5,
    loudness_min_lufs: float = -20.0,
    loudness_max_lufs: float = -10.0,
    watermark_width_frac: float = 0.20,
    watermark_margin: int = 24,
    watermark_threshold: float = 0.70,
) -> dict:
    video = Path(video_path)
    if not video.is_file():
        raise FileNotFoundError(f"video not found: {video}")
    info = _probe(video)
    streams = info.get("streams", [])
    v = next(s for s in streams if s.get("codec_type") == "video")
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    width, height = int(v["width"]), int(v["height"])
    duration = float(info.get("format", {}).get("duration") or v.get("duration") or 0)

    checks: dict[str, dict] = {}

    if expected_duration is None:
        checks["duration"] = _check("skip", actual=round(duration, 2),
                                    note="no expected duration given")
    else:
        ok = abs(duration - expected_duration) <= duration_tolerance
        checks["duration"] = _check("pass" if ok else "fail",
                                    expected=expected_duration,
                                    actual=round(duration, 2),
                                    tolerance=duration_tolerance)

    if expected_width is None and expected_height is None:
        checks["resolution"] = _check("skip", actual=f"{width}x{height}",
                                       note="no expected resolution given")
    else:
        ok = (expected_width in (None, width)) and (expected_height in (None, height))
        checks["resolution"] = _check(
            "pass" if ok else "fail",
            expected=f"{expected_width}x{expected_height}",
            actual=f"{width}x{height}")

    segs = _black_segments(video, black_min_duration)
    checks["black_frames"] = _check(
        "fail" if segs else "pass", segments=segs,
        min_duration_flagged=black_min_duration)

    if not has_audio:
        checks["loudness"] = _check("skip", note="no audio stream")
    else:
        lufs = _loudness_lufs(video)
        if lufs is None:
            checks["loudness"] = _check("fail", actual=None,
                                         note="loudness could not be measured")
        else:
            ok = loudness_min_lufs <= lufs <= loudness_max_lufs
            checks["loudness"] = _check(
                "pass" if ok else "fail", actual_lufs=round(lufs, 1),
                range_lufs=[loudness_min_lufs, loudness_max_lufs])

    if watermark_path is None:
        checks["watermark"] = _check("skip", note="no watermark image given")
    else:
        wm = Path(watermark_path)
        if not wm.is_file():
            raise FileNotFoundError(f"watermark not found: {wm}")
        scores = []
        with tempfile.TemporaryDirectory() as td:
            for frac in (0.1, 0.5, 0.9):
                frame = Path(td) / f"f{frac}.png"
                subprocess.run(
                    ["ffmpeg", "-y", "-v", "error", "-ss", str(duration * frac),
                     "-i", str(video), "-frames:v", "1", str(frame)],
                    check=True)
                scores.append(round(_watermark_score(
                    frame, wm, width, watermark_width_frac, watermark_margin), 3))
        hits = sum(1 for s in scores if s >= watermark_threshold)
        checks["watermark"] = _check(
            "pass" if hits >= 2 else "fail", scores=scores,
            threshold=watermark_threshold)

    failed = [name for name, c in checks.items() if c["status"] == "fail"]
    passed = not failed
    return {
        "passed": passed,
        "summary": "PASS" if passed else "FAIL: " + ", ".join(failed),
        "checks": checks,
    }
