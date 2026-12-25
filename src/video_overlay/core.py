"""Core render: full-frame B-roll overlay + optional full-length watermark.

One function, one job. No timeline, no editor.
Stack order is fixed:
  1. base video (bottom)
  2. B-roll overlay, full-frame, only between start and start + duration
  3. watermark overlay, full length, top-right, always on top (last)
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def _probe(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format",
         "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    )
    return json.loads(out.stdout)


def _base_info(video: Path) -> tuple[int, int, bool, float]:
    info = _probe(video)
    streams = info.get("streams", [])
    v = next(s for s in streams if s.get("codec_type") == "video")
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    duration = float(info.get("format", {}).get("duration") or v.get("duration") or 0)
    return int(v["width"]), int(v["height"]), has_audio, duration


def build_command(
    video_path: str | Path,
    broll_path: str | Path,
    start: float,
    duration: float,
    output_path: str | Path,
    watermark_path: str | Path | None = None,
    watermark_width_frac: float = 0.20,
    watermark_margin: int = 24,
) -> list[str]:
    """Build the FFmpeg command. Exposed so callers can inspect before running."""
    video, broll, output = Path(video_path), Path(broll_path), Path(output_path)
    width, height, has_audio, base_duration = _base_info(video)
    end = start + duration

    cmd: list[str] = ["ffmpeg", "-y", "-i", str(video)]

    # B-roll input: loop images and short clips so they always fill the slot.
    if broll.suffix.lower() in IMAGE_EXTS:
        cmd += ["-loop", "1", "-i", str(broll)]
    else:
        cmd += ["-stream_loop", "-1", "-i", str(broll)]

    if watermark_path is not None:
        cmd += ["-i", str(watermark_path)]

    filters = [
        f"[1:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},setsar=1[broll]",
        f"[0:v][broll]overlay=0:0:enable='between(t,{start},{end})'[v1]",
    ]
    last = "v1"
    if watermark_path is not None:
        wm_w = max(16, int(width * watermark_width_frac))
        filters.append(f"[2:v]scale={wm_w}:-1[wm]")
        filters.append(
            f"[{last}][wm]overlay=W-w-{watermark_margin}:{watermark_margin}[vout]"
        )
        last = "vout"

    cmd += ["-filter_complex", ";".join(filters), "-map", f"[{last}]"]
    if has_audio:
        cmd += ["-map", "0:a", "-c:a", "copy"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
            "-preset", "medium", "-movflags", "+faststart"]
    if base_duration > 0:
        # The looped B-roll input never ends on its own; cap the output
        # at the base video's length or the render never finishes.
        cmd += ["-t", str(base_duration)]
    cmd += [str(output)]
    return cmd


def overlay_broll(
    video_path: str | Path,
    broll_path: str | Path,
    start: float,
    duration: float,
    output_path: str | Path,
    watermark_path: str | Path | None = None,
    watermark_width_frac: float = 0.20,
    watermark_margin: int = 24,
) -> Path:
    """Overlay `broll_path` full-frame on `video_path` from `start` for `duration` seconds.

    Optionally burn `watermark_path` top-right for the full length, on top
    of both the base video and the B-roll. Returns the output path.
    """
    video, broll, output = Path(video_path), Path(broll_path), Path(output_path)
    if not video.is_file():
        raise FileNotFoundError(f"video not found: {video}")
    if not broll.is_file():
        raise FileNotFoundError(f"broll not found: {broll}")
    if watermark_path is not None and not Path(watermark_path).is_file():
        raise FileNotFoundError(f"watermark not found: {watermark_path}")
    if start < 0:
        raise ValueError("start must be >= 0")
    if duration <= 0:
        raise ValueError("duration must be > 0")

    output.parent.mkdir(parents=True, exist_ok=True)
    cmd = build_command(video, broll, start, duration, output,
                        watermark_path, watermark_width_frac, watermark_margin)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed:\n{proc.stderr[-2000:]}")
    return output
