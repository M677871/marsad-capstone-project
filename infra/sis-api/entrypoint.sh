#!/bin/sh
# Mock SIS API container entrypoint.
#
# The SIS reads its RS256 key pair from files (JWT_PRIVATE_KEY_PATH / JWT_PUBLIC_KEY_PATH,
# SIS/backend_sis/src/utils/jwt.js). In production the pair is held only in two Railway variables,
# base64-encoded PEM, and written here to a private temporary directory (mode 0700, files 0600)
# that lives only as long as the container. The variables are then removed from the environment
# of the Node process. Nothing is printed.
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
exec "$@"
