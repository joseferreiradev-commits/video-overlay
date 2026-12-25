"""CLI for qc_video. Prints the one-line summary, then the full dictionary
as JSON for whoever needs the failed check. Exit 0 = PASS, 1 = FAIL."""
from __future__ import annotations

import argparse
import json

from .qc import qc_video


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="video-qc",
        description="Automated QC: duration, resolution, black frames, "
                    "loudness, watermark. One-line verdict + per-check detail.")
    p.add_argument("--video", required=True)
    p.add_argument("--expected-duration", type=float, default=None)
    p.add_argument("--width", type=int, default=None)
    p.add_argument("--height", type=int, default=None)
    p.add_argument("--watermark", default=None)
    args = p.parse_args(argv)

    r = qc_video(args.video, expected_duration=args.expected_duration,
                 expected_width=args.width, expected_height=args.height,
                 watermark_path=args.watermark)
    print(r["summary"])
    print(json.dumps(r["checks"], indent=2))
    return 0 if r["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
