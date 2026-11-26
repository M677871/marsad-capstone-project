#!/bin/sh
set -eu

if [ -n "${JWT_PRIVATE_KEY_PEM_B64:-}" ] || [ -n "${JWT_PUBLIC_KEY_PEM_B64:-}" ]; then
    if [ -z "${JWT_PRIVATE_KEY_PEM_B64:-}" ] || [ -z "${JWT_PUBLIC_KEY_PEM_B64:-}" ]; then
        echo "sis-entrypoint: set both JWT_PRIVATE_KEY_PEM_B64 and JWT_PUBLIC_KEY_PEM_B64" >&2
        exit 1
    fi
    umask 077
    key_dir="$(mktemp -d /tmp/sis-keys.XXXXXX)"
    printf '%s' "$JWT_PRIVATE_KEY_PEM_B64" | base64 -d > "$key_dir/private.pem"
    printf '%s' "$JWT_PUBLIC_KEY_PEM_B64" | base64 -d > "$key_dir/public.pem"
    if ! grep -q 'BEGIN PRIVATE KEY' "$key_dir/private.pem" || ! grep -q 'BEGIN PUBLIC KEY' "$key_dir/public.pem"; then
        echo "sis-entrypoint: the JWT_*_KEY_PEM_B64 variables are not base64 PEM keys" >&2
        exit 1
    fi
    export JWT_PRIVATE_KEY_PATH="$key_dir/private.pem"
    export JWT_PUBLIC_KEY_PATH="$key_dir/public.pem"
    unset JWT_PRIVATE_KEY_PEM_B64 JWT_PUBLIC_KEY_PEM_B64
elif [ "${NODE_ENV:-}" = "production" ]; then
    echo "sis-entrypoint: JWT_PRIVATE_KEY_PEM_B64 and JWT_PUBLIC_KEY_PEM_B64 are required in production" >&2
    exit 1
fi

if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
    npx prisma migrate deploy
fi

exec "$@"
