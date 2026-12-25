"""CLI for normalize_broll. Produces the loose vertical clip artifact."""
from __future__ import annotations

import argparse

from .normalize import normalize_broll


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="normalize-broll",
        description="Make any B-roll into an exact-size vertical clip: "
                    "cover-crop when close, blur-fill when far (e.g. horizontal).")
    p.add_argument("--broll", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--width", type=int, default=1080)
    p.add_argument("--height", type=int, default=1920)
    p.add_argument("--duration", type=float, default=None)
    p.add_argument("--mode", default="auto", choices=["auto", "cover", "blur"])
    args = p.parse_args(argv)
    out = normalize_broll(args.broll, args.output, target_width=args.width,
                          target_height=args.height, duration=args.duration,
                          mode=args.mode)
    print(f"OK {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
