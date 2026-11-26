#!/bin/sh
set -eu

run_as_app() {
    if [ "$(id -u)" = "0" ]; then
        setpriv --reuid=10001 --regid=10001 --init-groups -- "$@"
    else
        "$@"
    fi
}

if [ "$(id -u)" = "0" ]; then
    clip_dir="${CLIP_STORAGE_DIR:-/data/clips}"
    mkdir -p "$clip_dir"
    chown mrsad:mrsad "$clip_dir"
    parent="$(dirname "$clip_dir")"
    [ "$parent" != "/" ] && chown mrsad:mrsad "$parent" 2>/dev/null || true
fi

if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
    run_as_app alembic upgrade head
fi

if [ "$(id -u)" = "0" ]; then
    exec setpriv --reuid=10001 --regid=10001 --init-groups -- "$@"
fi
exec "$@"
