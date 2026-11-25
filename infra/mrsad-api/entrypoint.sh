#!/bin/sh
# Mrsad API container entrypoint.
#
# Railway mounts volumes owned by root. Started as root, this creates the clip directory on the
# volume, gives it to the unprivileged `mrsad` user, and then runs the command as that user.
# Started as any other user (docker run --user, or a platform that never grants root), it just
# runs the command.
set -eu

if [ "$(id -u)" = "0" ]; then
    clip_dir="${CLIP_STORAGE_DIR:-/data/clips}"
    mkdir -p "$clip_dir"
    chown mrsad:mrsad "$clip_dir"
    parent="$(dirname "$clip_dir")"
    [ "$parent" != "/" ] && chown mrsad:mrsad "$parent" 2>/dev/null || true
    exec setpriv --reuid=10001 --regid=10001 --init-groups -- "$@"
fi
exec "$@"
