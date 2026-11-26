"""Evidence clips: a short video of each flagged moment, for a human to judge.

When a proctoring event fires, the clip runs from about five seconds before the condition began
to about five seconds after it cleared (capped), cropped to the student's seat by default. The
instructor watches it inside the platform and then confirms or dismisses the event. The model
never decides; the clip is evidence for a person.

The pieces, by layer (ARCHITECTURE_STANDARD.md §3), and the one direction they depend in:

    services/ports.py            ClipStorage, FrameBuffer, ClipEncoder: three small interfaces
    services/clip_window.py      pure rules: window, merging, cap, resampling, crops, retention
    services/frame_buffer.py     RingFrameBuffer: the last seconds of JPEGs per camera, in memory
    services/clip_recorder.py    ClipRecorder: turns events and frames into encode jobs, in memory
    services/ffmpeg_encoder.py   FfmpegClipEncoder: H.264 MP4 through imageio-ffmpeg's ffmpeg
    services/clip_service.py     the clip rows, who may watch, retention, the access log
    services/flag_service.py     an instructor's "Flag incident", and the cameras it can target
    services/clip_hooks.py       where the live loop hands frames and events to the clips
    repositories/                the clip rows (clip_repository), the files (clip_file_storage)
    validators/range_header.py   the Range header of a stream request
    jobs/clip_worker.py          encodes off the frame path, one clip at a time; the purge
    dependencies/clip_runtime.py the composition: which implementations are injected where
    controllers/clip_controller.py  metadata, a Range-capable stream, flags, the policy
    routes/clip_routes.py        the route table that maps each path to its handler

Business logic depends on the three ports only, so storage can move to S3 or MinIO by writing a
second `ClipStorage` and changing one line in `dependencies/clip_runtime.py`.

**Never pushed.** A clip, or a link to one, is never emailed or sent over WhatsApp. Evidence
stays in the platform, behind the same access rules as the events it belongs to.
"""
