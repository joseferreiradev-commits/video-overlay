import subprocess
from pathlib import Path

from video_overlay import overlay_broll, qc_video

LOUD = {"loudness_min_lufs": -40.0, "loudness_max_lufs": 0.0}


def _base(path: Path, colour: str = "blue", d: int = 4):
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error",
         "-f", "lavfi", "-i", f"color=c={colour}:s=360x640:d={d}:r=30",
         "-f", "lavfi", "-i", f"sine=frequency=440:d={d}",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
         "-shortest", str(path)], check=True)


def _watermark(path: Path):
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
         "-i", "color=c=white@0.9:s=120x60", "-frames:v", "1", str(path)],
        check=True)


def test_qc_pass_with_watermark(tmp_path):
    base, wm = tmp_path / "base.mp4", tmp_path / "wm.png"
    _base(base)
    _watermark(wm)
    out = overlay_broll(base, base, start=10.0, duration=0.1,
                        output_path=tmp_path / "out.mp4", watermark_path=wm)
    r = qc_video(out, expected_duration=4.0, expected_width=360,
                 expected_height=640, watermark_path=wm, **LOUD)
    assert r["passed"], r
    assert r["summary"] == "PASS"
    for name in ("duration", "resolution", "black_frames", "loudness", "watermark"):
        assert r["checks"][name]["status"] == "pass", (name, r["checks"][name])


def test_qc_fails_missing_watermark_and_wrong_duration(tmp_path):
    base, wm = tmp_path / "base.mp4", tmp_path / "wm.png"
    _base(base)
    _watermark(wm)
    r = qc_video(base, expected_duration=10.0, watermark_path=wm, **LOUD)
    assert not r["passed"]
    assert r["checks"]["duration"]["status"] == "fail"
    assert r["checks"]["watermark"]["status"] == "fail"
    assert "duration" in r["summary"] and "watermark" in r["summary"]


def test_qc_fails_black_segment(tmp_path):
    # 2s blue, 1s black, 2s blue, with audio throughout.
    out = tmp_path / "black.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error",
         "-f", "lavfi", "-i", "color=c=blue:s=360x640:d=2:r=30",
         "-f", "lavfi", "-i", "color=c=black:s=360x640:d=1:r=30",
         "-f", "lavfi", "-i", "color=c=blue:s=360x640:d=2:r=30",
         "-f", "lavfi", "-i", "sine=frequency=440:d=5",
         "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]",
         "-map", "[v]", "-map", "3:a", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out)], check=True)
    r = qc_video(out, expected_duration=5.0, **LOUD)
    assert r["checks"]["black_frames"]["status"] == "fail"
    assert r["checks"]["black_frames"]["segments"]
    assert not r["passed"]
