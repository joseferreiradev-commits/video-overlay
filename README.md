# video-overlay

One B-roll overlay + one watermark. Nothing else.

Not an editor. No timeline, no multi-track. A small Python library (plus a
CLI) that wraps one tested FFmpeg render, so a person or an agent calls a
function instead of re-writing a custom FFmpeg command every time.

## Install

```bash
git clone <this-repo-url> video-overlay
cd video-overlay
pip install .

# or, without cloning:
pip install "git+<this-repo-url>"

# thumbnail picker extra (OpenCV, numpy):
pip install ".[thumbnail]"
```

## For AI agents

If you are an agent using this library on someone's behalf:

- Call these functions. Do not re-write the FFmpeg commands they wrap;
  that is the entire point of the library.
- Chain them in this order: `normalize_broll` (if the B-roll aspect does
  not match the base), then `overlay_broll`, then `qc_video`.
- Read `qc_video`'s `summary` first. Only inspect `checks` entries whose
  status is `"fail"`. A `"skip"` is not a failure.
- `pick_thumbnails` returns a report dictionary. Read `report["funnel"]`
  and the contact sheet path; do not open the sampled frames individually.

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

```bash
normalize-broll --broll wide.mp4 --output wide_vertical.mp4 \
  --width 1080 --height 1920 --duration 3.0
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

## End to end

```python
from video_overlay import normalize_broll, overlay_broll, qc_video

clip = normalize_broll("wide.mp4", "broll_vertical.mp4",
                       target_width=1080, target_height=1920, duration=3.0)
out = overlay_broll("base.mp4", clip, start=12.5, duration=3.0,
                    output_path="final.mp4", watermark_path="mark.png")
report = qc_video(out, expected_duration=62.0, expected_width=1080,
                  expected_height=1920, watermark_path="mark.png")
print(report["summary"])  # PASS
```

A runnable version of this chain, using synthetic clips so it works with
no footage of your own, is in `examples/run_example.py`.

Example QC result:

```python
{"passed": True, "summary": "PASS",
 "checks": {
   "duration":     {"status": "pass", "expected": 62.0, "actual": 61.9, "tolerance": 0.5},
   "resolution":   {"status": "pass", "expected": "1080x1920", "actual": "1080x1920"},
   "black_frames": {"status": "pass", "segments": [], "min_duration_flagged": 0.5},
   "loudness":     {"status": "pass", "actual_lufs": -14.2, "range_lufs": [-20.0, -10.0]},
   "watermark":    {"status": "pass", "scores": [0.93, 0.95, 0.94], "threshold": 0.7}}}
```

Example thumbnail funnel, from the report dictionary:

```python
{"sampled": 300, "passed_filter": 118, "after_dedup": 41, "on_sheet": 20, "finalists": 5}
```

## Parameters and defaults

`overlay_broll(video_path, broll_path, start, duration, output_path, watermark_path=None, watermark_width_frac=0.20, watermark_margin=24)`
Watermark is scaled to 20% of the frame width and placed 24 px from the
top-right corner, above every other layer.

`normalize_broll(broll_path, output_path, target_width=1080, target_height=1920, duration=None, fps=30, mode="auto", blur_sigma=40)`
`mode="auto"` cover-crops unless the source aspect is more than 2x off
the target aspect in either direction, in which case it blur-fills.
`duration=None` keeps the source duration (images default to 3 s).
Output has no audio.

`qc_video(video_path, expected_duration=None, expected_width=None, expected_height=None, watermark_path=None, duration_tolerance=0.5, black_min_duration=0.5, loudness_min_lufs=-20.0, loudness_max_lufs=-10.0, watermark_threshold=0.70)`
Checks with no expected value given are reported as `"skip"`, never as
failures.

`pick_thumbnails(video_path, output_dir, sample_interval=2.0, sheet_count=20, final_count=5, min_face_frac=0.03, min_sharpness=30.0)`
Writes `contact_sheet.jpg`, `finalists/`, and `report.json` into
`output_dir`, and returns the report dictionary.

## Edge cases

- B-roll shorter than its slot: it loops, so the slot is always filled.
- B-roll longer than its slot: only the slot length is ever visible;
  with `normalize_broll`, pass `duration` to trim the artifact itself.
- Static image as B-roll: supported everywhere a video clip is, treated
  as a still that lasts the full slot.
- Slot running past the end of the base video: output is capped at the
  base video's length. The base always sets the total duration.
- Base video with no audio: overlay copies nothing, QC reports loudness
  as `"skip"`.
- Audio is never re-timed or re-leveled by overlay or normalize.
  Loudness is a QC measurement, not an adjustment.

## Tests

```bash
pip install pytest
python -m pytest tests/
```

The render tests generate synthetic clips and check output pixels, sizes
and QC verdicts in code. The thumbnail picker's face-scoring path needs
real footage with faces; its funnel and dedup logic are unit-tested.

## Design rules

- Fixed layer stack only: base, B-roll, watermark. No free positioning,
  no extra layers. That limit is the feature.
- B-roll is scaled/cropped to the base video's exact size, so no sliver
  of the base peeks out at the edges.
- Audio is copied through untouched.
