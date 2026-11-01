"""Evidence clips and who watched them.

`proctoring_clips` holds one row per *event*: the clip as that event sees it. Overlapping events
for the same student on the same camera share one recording, so their rows share a
`recording_id` and, once encoded, one `storage_key` — one file, not two copies. A row keeps its
own `marker_seconds` (where its moment sits in the shared video) and its own `purge_after`,
because retention follows each event's review: a dismissed flag's evidence goes sooner than a
confirmed one's, and the file itself is deleted only when no row still needs it.

The database stores the storage key, never the video.
"""

from app.features.proctoring.clips.models.clip_access import ProctoringClipAccess
from app.features.proctoring.clips.models.proctoring_clip import STORAGE_KEY_LENGTH, ProctoringClip

__all__ = ["STORAGE_KEY_LENGTH", "ProctoringClip", "ProctoringClipAccess"]
