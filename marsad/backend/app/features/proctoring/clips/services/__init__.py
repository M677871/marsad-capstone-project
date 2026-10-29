"""The evidence-clip rules: ports, window, buffering, recording, encoding, clips, flags, hooks.

Loaded on first use (core/surface.py). These modules sit at different heights of the clips import
graph: the encode worker imports `clip_service`, and `clip_hooks` imports the worker. Importing
them all here would close that loop.
"""

from typing import TYPE_CHECKING

from app.core.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.proctoring.clips.services import clip_hooks as clip_hooks
    from app.features.proctoring.clips.services import clip_recorder as clip_recorder
    from app.features.proctoring.clips.services import clip_service as clip_service
    from app.features.proctoring.clips.services import clip_window as clip_window
    from app.features.proctoring.clips.services import ffmpeg_encoder as ffmpeg_encoder
    from app.features.proctoring.clips.services import flag_service as flag_service
    from app.features.proctoring.clips.services import frame_buffer as frame_buffer
    from app.features.proctoring.clips.services import ports as ports

__all__ = [
    "clip_hooks",
    "clip_recorder",
    "clip_service",
    "clip_window",
    "ffmpeg_encoder",
    "flag_service",
    "frame_buffer",
    "ports",
]

__getattr__ = lazy_exports(globals(), {name: f"{__name__}.{name}" for name in __all__})
