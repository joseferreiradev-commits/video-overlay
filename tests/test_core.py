import subprocess
from pathlib import Path

import pytest

from video_overlay import overlay_broll


def _make_base(path: Path):
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error",
         "-f", "lavfi", "-i", "color=c=blue:s=360x640:d=4:r=30",
         "-f", "lavfi", "-i", "sine=frequency=440:d=4",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
         "-shortest", str(path)],
        check=True)


def _make_broll(path: Path):
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error",
         "-f", "lavfi", "-i", "color=c=red:s=720x1280:d=2:r=30",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)],
        check=True)


def _pixel(video: Path, t: float) -> tuple[int, int, int]:
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(video),
         "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, check=True).stdout
    mid = (640 // 2 * 360 + 360 // 2) * 3
    return tuple(out[mid:mid + 3])


def test_overlay_replaces_only_the_slot(tmp_path):
    base, broll, out = tmp_path / "base.mp4", tmp_path / "broll.mp4", tmp_path / "out.mp4"
    _make_base(base)
    _make_broll(broll)
    overlay_broll(base, broll, start=1.0, duration=1.0, output_path=out)
    assert out.is_file()
    r, g, b = _pixel(out, 0.5)
    assert b > 150 and r < 80          # blue base before the slot
    r, g, b = _pixel(out, 1.5)
    assert r > 150 and b < 80          # red B-roll inside the slot
    r, g, b = _pixel(out, 3.0)
    assert b > 150 and r < 80          # blue base again after the slot


def test_bad_inputs_raise(tmp_path):
    with pytest.raises(FileNotFoundError):
        overlay_broll(tmp_path / "nope.mp4", tmp_path / "x.mp4", 0, 1, tmp_path / "o.mp4")
