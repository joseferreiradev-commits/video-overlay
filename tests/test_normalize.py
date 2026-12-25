import subprocess
from pathlib import Path

import pytest

from video_overlay import normalize_broll, overlay_broll
from video_overlay.normalize import decide_fit


def test_decide_fit():
    assert decide_fit(1920, 1080, 1080, 1920) == "blur"   # horizontal into vertical
    assert decide_fit(1080, 1920, 1080, 1920) == "cover"  # already vertical
    assert decide_fit(1000, 1000, 1080, 1920) == "cover"  # square is close enough
    assert decide_fit(1920, 1080, 1080, 1920, mode="cover") == "cover"
    with pytest.raises(ValueError):
        decide_fit(1, 1, 1, 1, mode="weird")


def _pixel(video: Path, t: float, x: int, y: int, w: int = 360, h: int = 640):
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(video),
         "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, check=True).stdout
    i = (y * w + x) * 3
    return tuple(out[i:i + 3])


def _size(video: Path) -> tuple[int, int]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "csv=p=0", str(video)],
        capture_output=True, text=True, check=True).stdout.strip()
    w, h = out.split(",")
    return int(w), int(h)


def test_normalize_horizontal_blur_fill_then_reuse_overlay(tmp_path):
    # Horizontal source: blue field, red box dead centre.
    src = tmp_path / "wide.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
         "-i", "color=c=blue:s=640x360:d=3:r=30",
         "-vf", "drawbox=x=220:y=130:w=200:h=100:color=red:t=fill",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src)], check=True)

    clip = normalize_broll(src, tmp_path / "vertical.mp4",
                           target_width=360, target_height=640, duration=2.0)
    assert _size(clip) == (360, 640)
    r, g, b = _pixel(clip, 0.5, 180, 320)
    assert r > 150 and b < 80        # centre: untouched foreground, red box
    r, g, b = _pixel(clip, 0.5, 180, 20)
    assert b > 100 and r < 120       # top: blurred fill, blue dominant

    # Reuse the existing overlay function with the normalized path. No new
    # overlay function exists for this, on purpose.
    base = tmp_path / "base.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
         "-i", "color=c=green:s=360x640:d=4:r=30",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(base)], check=True)
    out = overlay_broll(base, clip, start=1.0, duration=1.0,
                        output_path=tmp_path / "out.mp4")
    r, g, b = _pixel(out, 1.5, 180, 320)
    assert r > 150 and b < 80        # inside the slot: normalized clip centre
    r, g, b = _pixel(out, 0.5, 180, 320)
    assert g > 120 and r < 80        # before the slot: green base
