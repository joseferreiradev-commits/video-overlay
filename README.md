# video-overlay

One B-roll overlay + one watermark. Nothing else.

Not an editor. No timeline, no multi-track. A small Python library (plus a
CLI) that wraps one tested FFmpeg render, so a person or an agent calls a
function instead of re-writing a custom FFmpeg command every time.

## The job

1. Base video stays whole. Timeline and audio never move.
2. One B-roll clip or static image is overlaid full-frame, at a start time
   you pick, for a duration you pick. Full-frame = it visually replaces
   the base for those seconds.
3. Optional watermark is overlaid top-right for the full length, applied
   last, so nothing ever covers it.

Requires: Python 3.10+ and FFmpeg / ffprobe on PATH.

## Python

```python
from video_overlay import overlay_broll

overlay_broll(
    video_path="base.mp4",
    broll_path="broll.mp4",      # a video clip, or a static image (.png/.jpg)
    start=12.5,                  # seconds
    duration=3.0,                # seconds
    output_path="out.mp4",
    watermark_path="mark.png",   # optional
)
```

## CLI

```bash
pip install .
broll-overlay --video base.mp4 --broll broll.mp4 \
  --start 12.5 --duration 3.0 --output out.mp4 \
  --watermark mark.png
```

## Normalize B-roll first (separate step)

`normalize_broll()` is its own function with its own job: turn any
B-roll into a loose, standalone clip at exactly the target size.

- Aspect close to target: scale and crop to fill.
- Aspect far from target (horizontal into vertical): blur-fill. One copy
  fills the frame, blurred; the other sits untouched in the middle.
  No cropping most of the picture away.

```python
from video_overlay import normalize_broll, overlay_broll

clip = normalize_broll("wide.mp4", "wide_vertical.mp4",
                       target_width=1080, target_height=1920, duration=3.0)
# Then reuse the SAME overlay function with the normalized path.
# There is no second overlay function, on purpose.
overlay_broll("base.mp4", clip, start=12.5, duration=3.0, output_path="out.mp4")
```

## Automated QC

`qc_video()` checks a finished render and returns a dictionary of
per-check results plus one global line. Checks: duration vs expected,
resolution vs expected, black frames (every frame scanned with
blackdetect, not sampled), loudness in LUFS (skipped if no audio),
and watermark presence in the top-right corner at 10/50/90%.

```python
from video_overlay import qc_video
r = qc_video("out.mp4", expected_duration=62.0, expected_width=1080,
             expected_height=1920, watermark_path="mark.png")
print(r["summary"])   # "PASS" or "FAIL: watermark"
print(r["checks"]["watermark"])  # only read the checks that failed
```

```bash
video-qc --video out.mp4 --expected-duration 62 --width 1080 \
  --height 1920 --watermark mark.png   # exit 0 = PASS, 1 = FAIL
```

## Thumbnail picker

Deterministic funnel, taste only at the end. Code samples one frame every
2 seconds, tosses blur / blink / no-face frames with local OpenCV checks,
dedups near-identical frames by perceptual hash, ranks the survivors on
face size, sharpness, eyes and smile, and outputs ONE contact sheet of
the top 20 plus full-res finalists of the top 5. A caller reads a one-line
report, not hundreds of frames.

```bash
pip install ".[thumbnail]"
thumbnail-picker --video clip.mp4 --output-dir thumbs/
```

```python
from video_overlay import pick_thumbnails
report = pick_thumbnails("clip.mp4", "thumbs/", sample_interval=2.0)
print(report["funnel"])  # {'sampled': 300, 'passed_filter': ..., ...}
```

Thumbnail only. This is not a B-roll hunter; B-roll selection is a
different job and stays out of this tool.

## Design rules

- Fixed layer stack only: base, B-roll, watermark. No free positioning,
  no extra layers. That limit is the feature.
- B-roll is scaled/cropped to the base video's exact size, so no sliver
  of the base peeks out at the edges.
- Audio is copied through untouched.
