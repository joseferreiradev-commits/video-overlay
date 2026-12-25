import subprocess
from pathlib import Path

from video_overlay.thumbnail_picker import (
    Candidate, ahash_from_gray_small, dedup, hamming)


def _cand(t, ahash, score):
    return Candidate(timestamp=t, frame_path="x.jpg", face_frac=0.2,
                     sharpness=100.0, eyes=2, smile=False, brightness=120.0,
                     ahash=ahash, score=score)


def test_hamming():
    assert hamming(0b1010, 0b1000) == 1
    assert hamming(0, 0) == 0


def test_ahash_identical_frames_match():
    img = [[100] * 8 for _ in range(8)]
    img[0][0] = 255
    assert hamming(ahash_from_gray_small(img), ahash_from_gray_small(img)) == 0


def test_dedup_keeps_best_per_cluster():
    a = _cand(1.0, 0b0, 0.5)
    b = _cand(3.0, 0b1, 0.9)    # 1 bit away from a: same cluster, better
    c = _cand(5.0, (1 << 64) - 1, 0.4)  # far away: its own cluster
    kept = dedup([a, b, c], max_distance=5)
    assert len(kept) == 2
    assert any(k.timestamp == 3.0 for k in kept)


def test_picker_on_faceless_video_returns_empty_funnel(tmp_path):
    cv2 = __import__("pytest").importorskip("cv2")
    base = tmp_path / "base.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
         "-i", "color=c=blue:s=360x640:d=6:r=30",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(base)], check=True)
    from video_overlay import pick_thumbnails
    r = pick_thumbnails(base, tmp_path / "out", sample_interval=2.0)
    assert r["funnel"]["sampled"] == 3
    assert r["funnel"]["passed_filter"] == 0
    assert r["contact_sheet"] is None
