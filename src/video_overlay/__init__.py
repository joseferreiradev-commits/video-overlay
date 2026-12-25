"""video_overlay: one B-roll overlay + one watermark, plus a thumbnail picker."""
from .core import overlay_broll, build_command
from .normalize import normalize_broll, decide_fit
from .qc import qc_video
from .thumbnail_picker import pick_thumbnails

__all__ = ["overlay_broll", "build_command", "pick_thumbnails",
           "normalize_broll", "decide_fit", "qc_video"]
__version__ = "0.4.0"
