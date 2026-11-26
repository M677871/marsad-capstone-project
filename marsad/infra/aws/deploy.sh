#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
cd "$repo_root"
env_file=marsad/infra/.env.production
compose=(docker compose -p mrsad-prod -f marsad/infra/docker-compose.prod.yml --env-file "$env_file")

if [ ! -f "$env_file" ]; then
  echo "Missing $env_file. Create it with: bash marsad/infra/make-env.sh <mrsad-hostname> <sis-hostname>" >&2
  exit 1
fi

registry=$(grep -E '^IMAGE_REGISTRY=' "$env_file" | cut -d= -f2-)
if [ "${registry:-mrsad-prod}" = "mrsad-prod" ]; then
  "${compose[@]}" build
else
  "${compose[@]}" pull
fi
"${compose[@]}" up -d --remove-orphans
"${compose[@]}" ps
