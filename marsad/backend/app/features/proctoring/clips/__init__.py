"""Evidence clips: a short video of each flagged moment, for a human to judge.

When a proctoring event fires, the clip runs from about five seconds before the condition began
to about five seconds after it cleared (capped), cropped to the student's seat by default. The
instructor watches it inside the platform and then confirms or dismisses the event. The model
never decides; the clip is evidence for a person.

The pieces, and the one direction they depend in:

    ports.py      ClipStorage, FrameBuffer, ClipEncoder: three small interfaces
    window.py     pure rules: the clip window, merging, the cap, resampling, crops, retention
    buffer.py     RingFrameBuffer: the last few seconds of JPEGs per camera, in memory only
    recorder.py   ClipRecorder: turns events and frames into encode jobs, in memory only
    encoder.py    FfmpegClipEncoder: H.264 MP4 through the ffmpeg binary imageio-ffmpeg ships
    storage.py    LocalClipStorage: a git-ignored folder, non-guessable keys
    service.py    the database side: clip rows, access rules, retention, the access log
    worker.py     encodes off the frame path, one clip at a time; the scheduled purge
    runtime.py    the composition: which implementations are injected where
    routes.py     metadata, a Range-capable authenticated stream, "Flag incident", the policy

Business logic depends on the three ports only, so storage can move to S3 or MinIO by writing a
second `ClipStorage` and changing one line in `runtime.py`.

**Never pushed.** A clip, or a link to one, is never emailed or sent over WhatsApp. Evidence
stays in the platform, behind the same access rules as the events it belongs to.
"""
