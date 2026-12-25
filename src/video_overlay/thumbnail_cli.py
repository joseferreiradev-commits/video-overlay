"""CLI for the thumbnail picker. Prints only the one-line funnel summary."""
from __future__ import annotations

import argparse

from .thumbnail_picker import pick_thumbnails


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="thumbnail-picker",
        description="Sample, filter, dedup and rank thumbnail candidates "
                    "in code, then output one contact sheet + finalists.")
    p.add_argument("--video", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--sample-interval", type=float, default=2.0)
    p.add_argument("--sheet-count", type=int, default=20)
    p.add_argument("--final-count", type=int, default=5)
    args = p.parse_args(argv)

    r = pick_thumbnails(args.video, args.output_dir,
                        sample_interval=args.sample_interval,
                        sheet_count=args.sheet_count,
                        final_count=args.final_count)
    f = r["funnel"]
    print(f"OK sampled={f['sampled']} passed={f['passed_filter']} "
          f"deduped={f['after_dedup']} sheet={f['on_sheet']} "
          f"finalists={f['finalists']} sheet_path={r['contact_sheet']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
