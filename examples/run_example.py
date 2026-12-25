"""End-to-end example with synthetic clips. No footage of your own needed.

Generates a blue vertical base video with audio, a horizontal B-roll clip,
and a white watermark, then runs the whole chain:
  normalize_broll -> overlay_broll -> qc_video
and, if the [thumbnail] extra is installed, the thumbnail picker funnel
(it will find no faces in synthetic clips, which is the correct result).

Usage:
    pip install ".[thumbnail]"
    python examples/run_example.py [output_dir]
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from video_overlay import normalize_broll, overlay_broll, qc_video


def make(path: Path, *args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args, str(path)], check=True)


def main() -> int:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "example_out")
    out.mkdir(parents=True, exist_ok=True)

    base = out / "base.mp4"
    make(base, "-f", "lavfi", "-i", "color=c=blue:s=360x640:d=4:r=30",
         "-f", "lavfi", "-i", "sine=frequency=440:d=4,volume=9dB",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest")

    wide = out / "wide_broll.mp4"
    make(wide, "-f", "lavfi", "-i", "color=c=green:s=640x360:d=3:r=30",
         "-vf", "drawbox=x=220:y=130:w=200:h=100:color=yellow:t=fill",
         "-c:v", "libx264", "-pix_fmt", "yuv420p")

    watermark = out / "watermark.png"
    make(watermark, "-f", "lavfi", "-i", "color=c=white@0.9:s=120x60",
         "-frames:v", "1")

    clip = normalize_broll(wide, out / "broll_vertical.mp4",
                           target_width=360, target_height=640, duration=2.0)
    print(f"normalized (blur-fill, horizontal -> vertical): {clip}")

    final = overlay_broll(base, clip, start=1.0, duration=2.0,
                          output_path=out / "final.mp4",
                          watermark_path=watermark)
    print(f"overlaid at 1.0s for 2.0s, watermark on top: {final}")

    report = qc_video(final, expected_duration=4.0, expected_width=360,
                      expected_height=640, watermark_path=watermark)
    print(f"QC: {report['summary']}")
    for name, check in report["checks"].items():
        print(f"  {name}: {check['status']}")

    try:
        from video_overlay import pick_thumbnails
        thumbs = pick_thumbnails(final, out / "thumbs", sample_interval=2.0)
        print(f"thumbnail funnel: {thumbs['funnel']} "
              "(0 faces is correct for synthetic clips)")
    except RuntimeError as e:
        print(f"thumbnail picker skipped: {e}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
