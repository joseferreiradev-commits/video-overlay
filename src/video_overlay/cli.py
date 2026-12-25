"""CLI wrapper around overlay_broll. Same inputs, same result, no UI."""
from __future__ import annotations

import argparse

from .core import overlay_broll


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="broll-overlay",
        description="Overlay one B-roll clip/image full-frame on a video, "
                    "with an optional full-length top-right watermark.",
    )
    p.add_argument("--video", required=True, help="base video path")
    p.add_argument("--broll", required=True, help="B-roll video or image path")
    p.add_argument("--start", required=True, type=float, help="start time, seconds")
    p.add_argument("--duration", required=True, type=float, help="duration, seconds")
    p.add_argument("--output", required=True, help="output video path")
    p.add_argument("--watermark", default=None, help="watermark image path (optional)")
    args = p.parse_args(argv)

    out = overlay_broll(
        video_path=args.video,
        broll_path=args.broll,
        start=args.start,
        duration=args.duration,
        output_path=args.output,
        watermark_path=args.watermark,
    )
    print(f"OK {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
