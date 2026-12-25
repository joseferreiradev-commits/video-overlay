"""normalize_broll: turn any B-roll into an exact-size vertical clip.

Its own function, its own job, separate from overlay_broll:
  1. Probe the source: size, aspect, duration.
  2. Decide (mode="auto"): source aspect close to the target, scale and
     crop to fill. Source far from the target (e.g. horizontal into
     vertical), blur-fill instead of cropping most of the picture away.
  3. Compose and save a NEW standalone clip at exactly target_width x
     target_height, trimmed to `duration` if given, no audio.

The output is a loose artifact. overlay_broll then consumes it blind:
it is already the right size, so overlay is a plain 0,0 stack with no
aspect math and no peek risk. Reuse overlay_broll for that step; there
is deliberately no second overlay function for normalized clips.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from .core import IMAGE_EXTS, _probe


def decide_fit(source_w: int, source_h: int, target_w: int, target_h: int,
               mode: str = "auto") -> str:
    """Return "cover" or "blur". Pure function, unit-testable."""
    if mode != "auto":
        if mode not in ("cover", "blur"):
            raise ValueError('mode must be "auto", "cover" or "blur"')
        return mode
    src = source_w / source_h
    tgt = target_w / target_h
    ratio = src / tgt
    # Far from target in either direction, cropping would gut the picture.
    # Square into vertical (ratio ~1.8) still cover-crops fine; a 16:9
    # into vertical (ratio ~3.2) does not.
    return "blur" if (ratio > 2.0 or ratio < 0.5) else "cover"


def normalize_broll(
    broll_path: str | Path,
    output_path: str | Path,
    target_width: int = 1080,
    target_height: int = 1920,
    duration: float | None = None,
    fps: int = 30,
    mode: str = "auto",
    blur_sigma: float = 40.0,
) -> Path:
    """Create a standalone target-size clip from any B-roll source.
    Images become a still clip (duration required, default 3s)."""
    src, output = Path(broll_path), Path(output_path)
    if not src.is_file():
        raise FileNotFoundError(f"broll not found: {src}")
    is_image = src.suffix.lower() in IMAGE_EXTS
    if is_image:
        src_w, src_h = _image_size(src)
        out_duration = duration if duration is not None else 3.0
    else:
        info = _probe(src)
        v = next(s for s in info["streams"] if s.get("codec_type") == "video")
        src_w, src_h = int(v["width"]), int(v["height"])
        src_duration = float(info.get("format", {}).get("duration") or 0)
        out_duration = duration if duration is not None else src_duration
    if out_duration <= 0:
        raise ValueError("duration must be > 0")

    fit = decide_fit(src_w, src_h, target_width, target_height, mode)
    W, H = target_width, target_height
    if fit == "cover":
        filt = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,"
                f"crop={W}:{H},setsar=1,fps={fps}[vout]")
    else:
        filt = (
            f"[0:v]split=2[bg][fg];"
            f"[bg]scale={W}:{H}:force_original_aspect_ratio=increase,"
            f"crop={W}:{H},gblur=sigma={blur_sigma},eq=brightness=-0.08[bgb];"
            f"[fg]scale={W}:-2[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,setsar=1,fps={fps}[vout]")

    cmd: list[str] = ["ffmpeg", "-y"]
    cmd += ["-loop", "1"] if is_image else ["-stream_loop", "-1"]
    cmd += ["-i", str(src), "-filter_complex", filt, "-map", "[vout]",
            "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
            "-preset", "medium", "-movflags", "+faststart",
            "-t", str(out_duration), str(output)]
    output.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed:\n{proc.stderr[-2000:]}")
    return output


def _image_size(path: Path) -> tuple[int, int]:
    from PIL import Image
    with Image.open(path) as im:
        return im.width, im.height
